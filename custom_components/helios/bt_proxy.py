"""Bluetooth proxy (SPEC 0.23): the clock as a remote Bluetooth scanner with GATT connections.

The clock scans and connects; Home Assistant sees it as one more adapter, so any
Bluetooth integration works through it unchanged. Everything travels over the
helios/* channel: advertisements and connection events come in as WebSocket
commands, GATT operations go out as `bt.*` commands.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
from functools import partial
import hashlib
import logging
import random
import re
import time
from typing import Any

from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.backends.client import BaseBleakClient
from bleak.backends.descriptor import BleakGATTDescriptor
from bleak.backends.service import BleakGATTService, BleakGATTServiceCollection
from bleak.exc import BleakError
from bleak_retry_connector import Allocations
from habluetooth import BaseHaRemoteScanner, HaBluetoothConnector

from homeassistant.components.bluetooth import BluetoothScanningMode, async_register_scanner
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr

from .const import COMMAND_TIMEOUT_SECONDS, DOMAIN
from .coordinator import HeliosCommandError, HeliosCoordinator

_LOGGER = logging.getLogger(__name__)

CAPABILITY = "bluetooth"
OPTION = "bluetooth_proxy"
SLOTS = 3  # the clock refuses a fourth connection with no_slots
CONNECT_TIMEOUT_MAX = 30.0
RESULT_GRACE = 2.0  # wait a little longer than the clock, so its error wins over our timeout
# trust boundary: everything below arrives from the clock
MAX_BATCH = 200
MAX_ADVERTISEMENT = 62  # legacy advertisement plus scan response
MAX_ORPHANS = 32
MAC = re.compile(r"^(?:[0-9A-F]{2}:){5}[0-9A-F]{2}$")
PROPERTIES = {
    0x01: "broadcast",
    0x02: "read",
    0x04: "write-without-response",
    0x08: "write",
    0x10: "notify",
    0x20: "indicate",
    0x40: "authenticated-signed-writes",
    0x80: "extended-properties",
}


def source_for(installation_id: str) -> str:
    """A stable scanner address: Android does not tell an app its own Bluetooth address."""
    digest = bytearray(hashlib.sha256(installation_id.encode()).digest()[:6])
    digest[0] = (digest[0] | 0x02) & 0xFE  # locally administered, unicast
    return ":".join(f"{byte:02X}" for byte in digest)


def _decode(value: Any, limit: int = 600) -> bytes:
    """Base64 from the clock; ValueError for anything else."""
    if not isinstance(value, str) or len(value) > limit * 2:
        raise ValueError("not base64")
    try:
        return base64.b64decode(value, validate=True)
    except binascii.Error as err:
        raise ValueError("not base64") from err


def build_services(tree: Any, max_write: Any) -> BleakGATTServiceCollection:
    """The clock's service tree as bleak objects; handles are the clock's own numbering."""
    collection = BleakGATTServiceCollection()
    for item in tree:
        service = BleakGATTService(None, int(item["handle"]), str(item["uuid"]).lower())
        collection.add_service(service)
        for char in item.get("characteristics", []):
            bits = int(char["properties"])
            characteristic = BleakGATTCharacteristic(
                None,
                int(char["handle"]),
                str(char["uuid"]).lower(),
                [name for bit, name in PROPERTIES.items() if bits & bit],
                max_write,
                service,
            )
            collection.add_characteristic(characteristic)
            for desc in char.get("descriptors", []):
                collection.add_descriptor(
                    BleakGATTDescriptor(None, int(desc["handle"]), str(desc["uuid"]).lower(), characteristic)
                )
    return collection


class HeliosScanner(BaseHaRemoteScanner):
    """Advertisements seen by one clock."""

    proxy: BluetoothProxy | None = None

    def get_allocations(self) -> Allocations | None:
        """Slots in use on the clock, so Home Assistant's connection scoring and diagnostics see real capacity."""
        if self.proxy is None:
            return None
        used = [client.address for client in self.proxy.clients.values()]
        return Allocations(adapter=self.adapter, slots=SLOTS, free=max(SLOTS - len(used) - self.proxy.connecting, 0), allocated=used)

    @callback
    def on_batch(self, batch: list) -> None:
        now = time.monotonic()
        for item in batch[:MAX_BATCH]:
            try:
                address, rssi, raw, age_ms = item
                data = _decode(raw, MAX_ADVERTISEMENT)
                age = min(max(float(age_ms), 0.0), 10_000.0) / 1000
            except (ValueError, TypeError):
                continue
            if not (isinstance(address, str) and MAC.match(address) and isinstance(rssi, int) and -127 <= rssi <= 20):
                continue
            if not data or len(data) > MAX_ADVERTISEMENT:
                continue
            self._async_on_raw_advertisement(address, rssi, data, self._details, now - age)


class HeliosClient(BaseBleakClient):
    """One GATT connection made by the clock on Home Assistant's behalf."""

    def __init__(self, address_or_ble_device: Any, *, proxy: BluetoothProxy, **kwargs: Any) -> None:
        super().__init__(address_or_ble_device, **kwargs)
        self._proxy = proxy
        self._conn: int | None = None
        self._mtu = 23
        self._notify: dict[int, Any] = {}
        self._attempt = 0  # names the connect in flight, so abandoning it cannot close anybody's newer link

    @property
    def mtu_size(self) -> int:
        return self._mtu

    @property
    def is_connected(self) -> bool:
        return self._conn is not None

    async def _call(self, command: str, args: dict, timeout: float = COMMAND_TIMEOUT_SECONDS) -> dict:
        try:
            return await self._proxy.coordinator.async_command(command, args, timeout=timeout + RESULT_GRACE) or {}
        except HeliosCommandError as err:
            raise BleakError(f"{command} failed: {err.code or err}") from err
        except HomeAssistantError as err:  # the clock is offline or did not answer
            raise BleakError(f"{command} failed: {err}") from err

    def _args(self, **args: Any) -> dict:
        if self._conn is None:
            raise BleakError("Not connected")
        return {"conn": self._conn, **args}

    async def connect(self, pair: bool = False, **kwargs: Any) -> None:
        if pair:
            _LOGGER.warning("%s: the Helios Bluetooth proxy does not pair; connecting without", self.address)
        timeout = min(float(kwargs.get("timeout") or self._timeout or 10.0), CONNECT_TIMEOUT_MAX)
        proxy = self._proxy
        proxy.connecting += 1
        self._attempt = random.getrandbits(31)
        try:
            try:
                data = await proxy.coordinator.async_command(
                    "bt.connect", {"address": self.address, "timeout_ms": int(timeout * 1000), "attempt": self._attempt}, timeout=timeout + RESULT_GRACE
                ) or {}
            except HeliosCommandError as err:  # the clock answered: it holds nothing
                raise BleakError(f"bt.connect failed: {err.code or err}") from err
            except HomeAssistantError as err:  # no answer: the clock may still get through
                self._abandon()
                raise BleakError(f"bt.connect failed: {err}") from err
            except asyncio.CancelledError:  # nobody will own a connection that succeeds after this
                self._abandon()
                raise
            try:
                conn = int(data["conn"])
                services = build_services(data["services"], lambda: self._mtu - 3)
                mtu = int(data.get("mtu", 23))
            except (KeyError, TypeError, ValueError, BleakError) as err:
                self._abandon()
                raise BleakError(f"bt.connect returned an unusable answer: {err!r}") from err
            if conn in proxy.orphans:  # it dropped again before we got here
                proxy.orphans.discard(conn)
                raise BleakError("Disconnected right after connecting")
            self._conn, self._mtu, self.services = conn, max(mtu, 23), services
            proxy.clients[conn] = self
        finally:
            proxy.connecting -= 1

    def _abandon(self) -> None:
        """A connect we gave up on: have the clock drop whatever it has, or still gets, for that attempt."""
        attempt = self._attempt

        async def drop() -> None:
            try:
                await self._proxy.coordinator.async_command("bt.disconnect", {"address": self.address, "attempt": attempt})
            except HomeAssistantError as err:  # offline: the clock closes everything on its own
                _LOGGER.debug("%s: abandoned connect not cleaned up: %s", self.address, err)

        self._proxy.hass.async_create_background_task(drop(), "helios bt abandon")

    async def disconnect(self) -> None:
        conn = self._conn
        if conn is None:
            return
        self._forget()
        try:
            await self._call("bt.disconnect", {"conn": conn})
        except BleakError as err:  # the clock closes it itself when the channel goes
            _LOGGER.debug("%s: disconnect not confirmed: %s", self.address, err)

    def _forget(self) -> None:
        if self._conn is not None:
            self._proxy.clients.pop(self._conn, None)
        self._conn = None
        self._notify.clear()

    @callback
    def dropped(self) -> None:
        """The connection went without us asking (device out of range, channel lost)."""
        if self._conn is None:
            return
        self._forget()
        if self._disconnected_callback is not None:
            self._disconnected_callback()

    @callback
    def notified(self, handle: Any, data: Any) -> None:
        notify = self._notify.get(handle)
        if notify is None:
            return
        try:
            notify(bytearray(_decode(data)))
        except ValueError:
            _LOGGER.debug("%s: dropped an unreadable notification", self.address)

    async def pair(self, *args: Any, **kwargs: Any) -> None:
        raise NotImplementedError("The Helios Bluetooth proxy does not support pairing")

    async def unpair(self) -> None:
        raise NotImplementedError("The Helios Bluetooth proxy does not support pairing")

    async def _read(self, command: str, handle: int) -> bytearray:
        data = await self._call(command, self._args(handle=handle))
        try:
            return bytearray(_decode(data.get("data")))
        except ValueError as err:
            raise BleakError(f"{command} returned unreadable data") from err

    async def read_gatt_char(self, characteristic: BleakGATTCharacteristic, **kwargs: Any) -> bytearray:
        return await self._read("bt.read", characteristic.handle)

    async def read_gatt_descriptor(self, descriptor: BleakGATTDescriptor, **kwargs: Any) -> bytearray:
        return await self._read("bt.read_descriptor", descriptor.handle)

    async def write_gatt_char(self, characteristic: BleakGATTCharacteristic, data: Any, response: bool) -> None:
        payload = base64.b64encode(bytes(data)).decode()
        await self._call("bt.write", self._args(handle=characteristic.handle, data=payload, response=bool(response)))

    async def write_gatt_descriptor(self, descriptor: BleakGATTDescriptor, data: Any) -> None:
        payload = base64.b64encode(bytes(data)).decode()
        await self._call("bt.write_descriptor", self._args(handle=descriptor.handle, data=payload))

    async def start_notify(self, characteristic: BleakGATTCharacteristic, callback: Any, **kwargs: Any) -> None:
        args = self._args(handle=characteristic.handle, enable=True)
        self._notify[characteristic.handle] = callback  # before the command: the first frame can beat the result
        try:
            await self._call("bt.notify", args)
        except BleakError:
            self._notify.pop(characteristic.handle, None)
            raise

    async def stop_notify(self, characteristic: BleakGATTCharacteristic) -> None:
        args = self._args(handle=characteristic.handle, enable=False)
        self._notify.pop(characteristic.handle, None)
        await self._call("bt.notify", args)


class BluetoothProxy:
    """Owns the scanner and the open connections of one clock."""

    def __init__(self, hass: HomeAssistant, coordinator: HeliosCoordinator) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self.source = source_for(coordinator.installation_id)
        self.scanner: HeliosScanner | None = None
        self.clients: dict[int, HeliosClient] = {}
        self.orphans: set[int] = set()  # connections that dropped before their client was registered
        self.connecting = 0
        self._unregister: list = []

    @property
    def enabled(self) -> bool:
        return bool(self.coordinator.entry.options.get(OPTION, True))

    def can_connect(self) -> bool:
        coordinator = self.coordinator
        return (
            self.scanner is not None
            and coordinator.connection is not None
            and CAPABILITY in coordinator.capabilities
            and len(self.clients) + self.connecting < SLOTS
        )

    @callback
    def sync(self) -> None:
        """Register the scanner once a clock that can scan is connected; drop it when the option goes off."""
        if not self.enabled:
            self.unload()
            return
        if self.scanner is not None or CAPABILITY not in self.coordinator.capabilities:
            return
        if "bluetooth" not in self.hass.config.components:
            _LOGGER.debug("Bluetooth is not set up in Home Assistant; the clock stays a clock")
            return
        entry = self.coordinator.entry
        device = dr.async_get(self.hass).async_get_device(identifiers={(DOMAIN, self.coordinator.installation_id)})
        connector = HaBluetoothConnector(client=partial(HeliosClient, proxy=self), source=self.source, can_connect=self.can_connect)
        scanner = HeliosScanner(
            self.source,
            (device.name_by_user or device.name) if device else entry.title,
            connector,
            True,
            requested_mode=BluetoothScanningMode.ACTIVE,
            current_mode=BluetoothScanningMode.ACTIVE,
        )
        self._unregister = [
            async_register_scanner(
                self.hass,
                scanner,
                connection_slots=SLOTS,
                source_domain=DOMAIN,
                source_model="Smart Clock 2",
                source_config_entry_id=entry.entry_id,
                source_device_id=device.id if device else None,
            ),
            scanner.async_setup(),
        ]
        scanner.proxy = self
        self.scanner = scanner

    @callback
    def channel_lost(self) -> None:
        """The clock closes every connection when its subscription ends; tell the integrations using them."""
        for client in list(self.clients.values()):
            client.dropped()
        self.orphans.clear()

    @callback
    def unload(self) -> None:
        self.channel_lost()
        for unregister in self._unregister:
            unregister()
        self._unregister = []
        self.scanner = None

    @callback
    def on_advertisements(self, batch: list) -> None:
        if self.scanner is not None:
            self.scanner.on_batch(batch)

    @callback
    def on_event(self, conn: int, event: str, handle: Any, data: Any) -> None:
        client = self.clients.get(conn)
        if event == "notify":
            if client is not None:
                client.notified(handle, data)
        elif event == "disconnected":
            if client is not None:
                client.dropped()
            elif len(self.orphans) < MAX_ORPHANS:
                self.orphans.add(conn)
