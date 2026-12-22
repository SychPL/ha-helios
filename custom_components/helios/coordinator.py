"""Connection owner and state holder for one Helios clock."""

from __future__ import annotations

import asyncio
import logging
from uuid import uuid4

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from . import appearance as ap
from .const import COMMAND_TIMEOUT_SECONDS, DOMAIN
from .photos import Slideshow

_LOGGER = logging.getLogger(__name__)


class HeliosCommandError(HomeAssistantError):
    """The clock answered a command with something other than ok; `code` is its reason, for callers that turn one into their own message."""

    def __init__(self, message: str, code: str | None) -> None:
        super().__init__(message)
        self.code = code


class HeliosCoordinator(DataUpdateCoordinator[dict]):
    """Push-only coordinator: the clock owns exactly one active subscription; commands travel over it."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=None, config_entry=entry)  # explicit: HA 2026.x refuses the ContextVar fallback
        self.entry = entry
        self.music_access = (entry.options.get("music_token") or "", entry.options.get("music_url") or "")
        self.installation_id: str = entry.data["installation_id"]
        self.connection = None
        self.sub_id: int | None = None
        self.available = False
        self.capabilities: frozenset[str] = frozenset()
        self.bluetooth = None  # BluetoothProxy, set by async_setup_entry (SPEC 0.23)
        self.slideshow = Slideshow(hass)  # SPEC 0.14
        self._pending: dict[str, asyncio.Future] = {}
        self._bluetooth_requests: set[str] = set()

    @callback
    def attach(self, connection, sub_id: int, capabilities=()) -> None:
        """A newly authorized subscription replaces the previous one; the old cleanup must not touch the new owner."""
        old_connection, old_sub = self.connection, self.sub_id
        self.connection, self.sub_id = connection, sub_id
        self.available = False
        self.capabilities = frozenset(capabilities)
        self._fail_pending("replaced")
        if self.bluetooth is not None:
            self.bluetooth.channel_lost()  # the previous subscription's connections are closed by the clock
            self.bluetooth.sync()
        if old_connection is not None and (old_connection is not connection or old_sub != sub_id):
            try:
                old_connection.send_event(old_sub, {"type": "replaced"})
            except Exception:  # noqa: BLE001 - the old socket may already be gone
                pass
            # The old subscription owns a device-registry listener. Detach sees the new owner and leaves it alone.
            if cleanup := old_connection.subscriptions.pop(old_sub, None):
                cleanup()
        self.async_update_listeners()

    def is_owner(self, connection, sub_id: int | None = None) -> bool:
        return self.connection is connection and (sub_id is None or self.sub_id == sub_id)

    @callback
    def detach(self, connection, sub_id: int, reason: str) -> None:
        if not self.is_owner(connection, sub_id):
            return
        self.connection, self.sub_id = None, None
        self.available = False
        self._fail_pending(reason)
        if self.bluetooth is not None:
            self.bluetooth.channel_lost()
        self.async_update_listeners()

    @callback
    def send_appearance(self) -> None:
        """Full appearance snapshot (never a delta) on the active subscription; silently nothing while offline."""
        if self.connection is None:
            return
        try:
            self.connection.send_event(self.sub_id, {"type": "appearance", "appearance": ap.snapshot(self.entry.entry_id, self.entry.options)})
        except Exception:  # noqa: BLE001 - the socket may be closing; the next connected resends it
            pass

    @callback
    def send_connection(self, payload: dict) -> None:
        """The connection event (pipeline, dashboard path, MA section, diagnostics) after connected and after every options save."""
        if self.connection is None:
            return
        try:
            # Never ask a clock to scan if HA cannot receive the advertisements.
            ready = self.bluetooth is not None and self.bluetooth.active
            self.connection.send_event(self.sub_id, {**payload, "bluetooth": ready})
        except Exception:  # noqa: BLE001 - the socket may be closing; the next connected resends it
            pass

    @callback
    def send_removed(self) -> None:
        if self.connection is None:
            return
        connection, sub_id = self.connection, self.sub_id
        try:
            connection.send_event(sub_id, {"type": "removed"})
        except Exception:  # noqa: BLE001
            pass
        self.detach(connection, sub_id, "removed")
        if cleanup := connection.subscriptions.pop(sub_id, None):
            cleanup()

    @callback
    def set_state(self, state: dict) -> None:
        self.available = True
        version = state.get("app_version")
        if version and version != self.entry.data.get("app_version"):
            self.hass.config_entries.async_update_entry(self.entry, data={**self.entry.data, "app_version": version})
            registry = dr.async_get(self.hass)
            device = registry.async_get_device_by_identifier((DOMAIN, self.installation_id), self.entry.entry_id)
            if device is not None:
                registry.async_update_device(device.id, sw_version=version)
        self.async_set_updated_data(state)

    @callback
    def resolve(self, request_id: str, status: str, code: str | None, data: dict | None = None) -> None:
        future = self._pending.pop(request_id, None)
        if future is not None and not future.done():
            future.set_result({"status": status, "code": code, "data": data})

    async def async_command(self, command: str, args: dict, timeout: float = COMMAND_TIMEOUT_SECONDS) -> dict | None:
        """One command on the active subscription; timeout means unknown outcome and nothing is retried. Returns the result's data, if any."""
        if self.connection is None:
            raise HomeAssistantError("Helios is offline")
        request_id = uuid4().hex
        future: asyncio.Future = self.hass.loop.create_future()
        self._pending[request_id] = future
        if command.startswith("bt."):
            self._bluetooth_requests.add(request_id)
        try:
            self.connection.send_event(self.sub_id, {"type": "command", "request_id": request_id, "command": command, "args": args})
            result = await asyncio.wait_for(future, timeout)
        except TimeoutError as err:
            raise HomeAssistantError(f"Helios did not confirm the command within {timeout:g} s") from err
        finally:
            self._pending.pop(request_id, None)
            self._bluetooth_requests.discard(request_id)
        if result["status"] != "ok":
            raise HeliosCommandError(f"Helios refused the command: {result['status']} {result.get('code') or ''}".strip(), result.get("code"))
        return result.get("data")

    @callback
    def fail_bluetooth_commands(self) -> None:
        """Switching off the adapter must not leave requests waiting or interfere with lamp/audio commands."""
        for request_id in self._bluetooth_requests:
            self.resolve(request_id, "error", "bluetooth_unavailable")
        self._bluetooth_requests.clear()

    def _fail_pending(self, reason: str) -> None:
        for future in self._pending.values():
            if not future.done():
                future.set_result({"status": "error", "code": reason})
        self._pending.clear()

    def value(self, key: str):
        return None if self.data is None else self.data.get(key)
