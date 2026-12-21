"""SPEC 0.23: the clock as a Bluetooth proxy - advertisements in, GATT operations out, over the helios/* channel."""

import asyncio
import base64
import sys

import bleak
from bleak.exc import BleakError
import pytest

from homeassistant.components import bluetooth
from homeassistant.setup import async_setup_component

from custom_components.helios import bt_proxy
from custom_components.helios.const import DOMAIN

from test_channel import INSTALLATION, paired

DEVICE = "02:00:00:AB:CD:EF"
# flags, complete list of 16-bit services (0x1810), complete name "BPM"
ADVERTISEMENT = bytes.fromhex("020106" "03031018" "0409" "42504d")
SERVICES = [
    {
        "uuid": "00001810-0000-1000-8000-00805F9B34FB",
        "handle": 1,
        "characteristics": [
            {"uuid": "00002a35-0000-1000-8000-00805f9b34fb", "handle": 2, "properties": 0x20, "descriptors": [{"uuid": "00002902-0000-1000-8000-00805f9b34fb", "handle": 3}]},
            {"uuid": "00002a49-0000-1000-8000-00805f9b34fb", "handle": 4, "properties": 0x02 | 0x08, "descriptors": []},
        ],
    }
]


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


class Clock:
    """The clock's end of the channel: sends what Helios sends, answers commands like Helios does."""

    def __init__(self, ws):
        self.ws = ws
        self.msg_id = 1
        self.events = []

    async def send(self, payload):
        """One WebSocket command; events that arrive before its result are kept for command()."""
        self.msg_id += 1
        await self.ws.send_json({"id": self.msg_id, **payload})
        while True:
            message = await self.ws.receive_json()
            if message["type"] == "result":
                return message
            self.events.append(message["event"])

    async def connect(self, capabilities=("bluetooth",)):
        result = await self.send({"type": "helios/connect", "protocol": 2, "installation_id": INSTALLATION, "app_version": "0.23.0", "version_code": 49, "capabilities": list(capabilities)})
        assert result["success"]
        while len(self.events) < 3:
            self.events.append((await self.ws.receive_json())["event"])
        connection = self.events[2]
        self.events.clear()
        return connection

    async def command(self):
        while not self.events:
            self.events.append((await self.ws.receive_json())["event"])
        event = self.events.pop(0)
        assert event["type"] == "command"
        return event

    async def answer(self, expected, status="ok", code=None, data=None):
        command = await self.command()
        assert command["command"] == expected, command
        payload = {"type": "helios/result", "request_id": command["request_id"], "status": status}
        if code:
            payload["code"] = code
        if data is not None:
            payload["data"] = data
        assert (await self.send(payload))["success"]
        return command["args"]


@pytest.fixture
def no_dbus(monkeypatch):
    """Windows has no D-Bus: the mocked BlueZ adapter then has no history to unpack. Must run before mock_bluetooth."""
    if sys.platform == "win32":
        monkeypatch.setattr("bluetooth_adapters.dbus.unpack_variants", lambda packed: {})


@pytest.fixture
async def clock(hass, hass_ws_client, no_dbus, mock_bluetooth):
    assert await async_setup_component(hass, "bluetooth", {})
    entry, token = await paired(hass)
    clock = Clock(await hass_ws_client(hass, access_token=token))
    clock.entry = entry
    clock.proxy = hass.data[DOMAIN]["entries"][entry.entry_id].bluetooth
    return clock


async def heard(clock, address=DEVICE):
    assert (await clock.send({"type": "helios/bt/adv", "adv": [[address, -60, b64(ADVERTISEMENT), 120]]}))["success"]


async def connected(hass, clock):
    await heard(clock)
    device = bluetooth.async_ble_device_from_address(hass, DEVICE, connectable=True)
    assert device is not None, "the clock's advertisement makes the device connectable"
    client = bleak.BleakClient(device)  # looked up now: Home Assistant swaps in its own wrapper at setup
    task = hass.async_create_task(client.connect())
    args = await clock.answer("bt.connect", data={"conn": 7, "mtu": 185, "services": SERVICES})
    assert args["address"] == DEVICE and 1000 <= args["timeout_ms"] <= 30000 and isinstance(args["attempt"], int)
    await task
    return client


def test_source_is_a_stable_locally_administered_address():
    source = bt_proxy.source_for(INSTALLATION)
    assert bt_proxy.MAC.match(source) and source == bt_proxy.source_for(INSTALLATION)
    assert int(source[:2], 16) & 0x03 == 0x02


async def test_scanner_appears_only_for_a_clock_that_can_scan(hass, clock):
    connection = await clock.connect(capabilities=("lamp",))
    assert connection["bluetooth"] is False
    assert clock.proxy.scanner is None
    await heard(clock)
    assert bluetooth.async_ble_device_from_address(hass, DEVICE, connectable=True) is None


async def test_advertisements_reach_home_assistant_and_bad_items_are_skipped(hass, clock):
    await clock.connect()
    assert clock.proxy.scanner is not None
    bad = [["not-a-mac", -60, b64(ADVERTISEMENT), 0], [DEVICE, -60, "!!", 0], [DEVICE, -60, b64(b"\x00" * 80), 0], "junk", [DEVICE, 999, b64(ADVERTISEMENT), 0]]
    assert (await clock.send({"type": "helios/bt/adv", "adv": bad}))["success"]
    assert bluetooth.async_ble_device_from_address(hass, DEVICE, connectable=True) is None
    await heard(clock)
    info = bluetooth.async_last_service_info(hass, DEVICE, connectable=True)
    assert info.rssi == -60 and info.name == "BPM" and info.source == clock.proxy.source
    assert "00001810-0000-1000-8000-00805f9b34fb" in info.service_uuids


async def test_gatt_round_trip(hass, clock):
    await clock.connect()
    client = await connected(hass, clock)
    assert client.is_connected and client.mtu_size == 185
    measurement = client.services.get_characteristic("00002a35-0000-1000-8000-00805f9b34fb")
    feature = client.services.get_characteristic("00002a49-0000-1000-8000-00805f9b34fb")
    assert measurement.properties == ["indicate"] and feature.properties == ["read", "write"]

    task = hass.async_create_task(client.read_gatt_char(feature))
    assert await clock.answer("bt.read", data={"data": b64(b"\x01\x02")}) == {"conn": 7, "handle": 4}
    assert await task == bytearray(b"\x01\x02")

    task = hass.async_create_task(client.write_gatt_char(feature, b"\xaa", response=True))
    assert await clock.answer("bt.write") == {"conn": 7, "handle": 4, "data": b64(b"\xaa"), "response": True}
    await task

    frames = []
    task = hass.async_create_task(client.start_notify(measurement, lambda _char, data: frames.append(bytes(data))))
    assert await clock.answer("bt.notify") == {"conn": 7, "handle": 2, "enable": True}
    await task
    assert (await clock.send({"type": "helios/bt/event", "conn": 7, "event": "notify", "handle": 2, "data": b64(b"\x1e\x78")}))["success"]
    assert frames == [b"\x1e\x78"]

    task = hass.async_create_task(client.read_gatt_char(feature))
    await clock.answer("bt.read", status="error", code="gatt_133")
    with pytest.raises(BleakError, match="gatt_133"):
        await task

    task = hass.async_create_task(client.disconnect())
    assert await clock.answer("bt.disconnect") == {"conn": 7}
    await task
    assert not client.is_connected and not clock.proxy.clients


async def test_device_drop_and_channel_loss_disconnect_the_client(hass, clock):
    await clock.connect()
    drops = []
    client = await connected(hass, clock)
    client.set_disconnected_callback(lambda _client: drops.append("device"))
    assert (await clock.send({"type": "helios/bt/event", "conn": 7, "event": "disconnected"}))["success"]
    await hass.async_block_till_done()
    assert drops == ["device"] and not client.is_connected

    client = await connected(hass, clock)
    client.set_disconnected_callback(lambda _client: drops.append("channel"))
    await clock.ws.close()
    for _ in range(50):
        if len(drops) == 2:
            break
        await asyncio.sleep(0.02)
    assert drops == ["device", "channel"] and not clock.proxy.clients


async def test_a_cancelled_connect_tells_the_clock_to_drop_the_address(hass, clock):
    await clock.connect()
    await heard(clock)
    client = bleak.BleakClient(bluetooth.async_ble_device_from_address(hass, DEVICE, connectable=True))
    task = hass.async_create_task(client.connect())
    connect = await clock.command()
    assert connect["command"] == "bt.connect"
    task.cancel()
    # the same attempt number: a newer link somebody else holds to this address must survive
    assert await clock.answer("bt.disconnect") == {"address": DEVICE, "attempt": connect["args"]["attempt"]}
    assert clock.proxy.connecting == 0 and not clock.proxy.clients


async def test_slots_and_the_option_switch(hass, clock):
    await clock.connect()
    assert clock.proxy.can_connect()
    assert clock.proxy.scanner.get_allocations().free == bt_proxy.SLOTS
    clock.proxy.connecting = bt_proxy.SLOTS
    assert not clock.proxy.can_connect() and clock.proxy.scanner.get_allocations().free == 0
    clock.proxy.connecting = 0
    hass.config_entries.async_update_entry(clock.entry, options={**clock.entry.options, "bluetooth_proxy": False})
    await hass.async_block_till_done()
    assert clock.proxy.scanner is None and not clock.proxy.can_connect()
    events = [(await clock.ws.receive_json())["event"] for _ in range(2)]
    assert [event["type"] for event in events] == ["appearance", "connection"] and events[1]["bluetooth"] is False, "the clock is told to stop scanning"


async def test_no_bluetooth_until_the_host_supports_it(hass, hass_ws_client, no_dbus, mock_bluetooth):
    entry, token = await paired(hass)
    ws = Clock(await hass_ws_client(hass, access_token=token))
    coordinator = hass.data[DOMAIN]["entries"][entry.entry_id]
    assert coordinator.bluetooth is None
    assert (await ws.connect())["bluetooth"] is False
    assert await async_setup_component(hass, "bluetooth", {})
    await hass.async_block_till_done()
    assert coordinator.bluetooth.active
    assert (await ws.ws.receive_json())["event"]["bluetooth"] is True


async def test_capability_is_rechecked_after_reconnect(hass, clock):
    assert (await clock.connect())["bluetooth"] is True
    assert clock.proxy.active
    # Replacing a subscription on the same socket also drops the old registry listener.
    old = clock.proxy.coordinator.sub_id
    clock.events.clear()
    response = await clock.send({"type": "helios/connect", "protocol": 2, "installation_id": INSTALLATION, "app_version": "0.21.0", "version_code": 47, "capabilities": []})
    assert response["success"]
    assert old not in clock.proxy.coordinator.connection.subscriptions
    assert clock.proxy.scanner is None and not clock.proxy.active
    clock.proxy.on_advertisements([[DEVICE, -60, b64(ADVERTISEMENT), 10]])
    assert bluetooth.async_ble_device_from_address(hass, DEVICE, connectable=True) is None


async def test_disabling_proxy_interrupts_pending_connect_and_cannot_revive_it(hass, clock):
    await clock.connect()
    client = bt_proxy.HeliosClient(DEVICE, proxy=clock.proxy, timeout=1)
    task = hass.async_create_task(client.connect())
    command = await clock.command()
    assert command["command"] == "bt.connect"
    hass.config_entries.async_update_entry(clock.entry, options={"bluetooth_proxy": False})
    with pytest.raises(BleakError, match="bluetooth_unavailable"):
        await asyncio.wait_for(task, 2)
    assert not clock.proxy.can_connect() and not clock.proxy.clients
    await clock.send({"type": "helios/result", "request_id": command["request_id"], "status": "ok", "data": {"conn": 8, "services": SERVICES}})
    assert not client.is_connected and not clock.proxy.clients
    hass.config_entries.async_update_entry(clock.entry, options={"bluetooth_proxy": True})
    await hass.async_block_till_done()
    assert clock.proxy.active and clock.proxy.can_connect()


async def test_bad_gatt_tree_abandons_only_its_own_attempt(hass, clock):
    await clock.connect()
    client = bt_proxy.HeliosClient(DEVICE, proxy=clock.proxy, timeout=10)
    task = hass.async_create_task(client.connect())
    args = await clock.answer("bt.connect", data={"conn": 4, "services": [{"uuid": "broken", "handle": 1}]})
    assert await clock.answer("bt.disconnect") == {"address": DEVICE, "attempt": args["attempt"]}
    with pytest.raises(BleakError, match="unusable answer"):
        await task
    assert not clock.proxy.clients and not clock.proxy.connecting


async def test_registration_failure_does_not_break_the_device_channel(clock, monkeypatch):
    unregistered = []
    monkeypatch.setattr(bt_proxy, "async_register_scanner", lambda *args, **kwargs: lambda: unregistered.append(True))

    def fail(_scanner):
        raise RuntimeError("simulated adapter setup failure")

    monkeypatch.setattr(bt_proxy.HeliosScanner, "async_setup", fail)
    assert (await clock.connect())["bluetooth"] is False
    assert unregistered == [True] and clock.proxy.scanner is None
    assert (await clock.send({"type": "helios/state", "state": {"voice_state": "idle"}}))["success"]


def test_invalid_packet_sizes_handles_and_types():
    for payload in [b"a" * 63, b"a" * 64]:
        with pytest.raises(ValueError):
            bt_proxy._decode(b64(payload), 62)
    assert bt_proxy._decode(b64(b"a" * 62), 62) == b"a" * 62
    for value in (None, {}, [None], [SERVICES[0], SERVICES[0]], [{**SERVICES[0], "handle": True}]):
        with pytest.raises(ValueError):
            bt_proxy.build_services(value, lambda: 20)


async def test_malformed_advertisements_never_register_a_device(hass, clock):
    await clock.connect()
    for data in ([DEVICE, True, b64(ADVERTISEMENT), 0], [DEVICE, -56, b64(ADVERTISEMENT), "nan"], [DEVICE, -56, b64(ADVERTISEMENT), -1], [DEVICE, -56, b64(ADVERTISEMENT), 999999], [DEVICE + "\n", -56, b64(ADVERTISEMENT), 0]):
        clock.proxy.on_advertisements([data])
    assert bluetooth.async_ble_device_from_address(hass, DEVICE, connectable=True) is None


async def test_admin_sees_only_aggregate_scanner_health(hass, clock, hass_ws_client):
    await clock.connect()
    assert clock.proxy.diagnostics()["last_packet_seconds"] is None
    await clock.send({"type": "helios/state", "state": {"bluetooth_state": "scanning"}})
    await clock.send({"type": "helios/bt/adv", "adv": [["bad", -60, "!!!", 0]]})
    await heard(clock)
    admin = await hass_ws_client(hass)
    await admin.send_json({"id": 1, "type": "helios/clocks"})
    stats = (await admin.receive_json())["result"]["clocks"][0]["bluetooth"]
    age = stats.pop("last_packet_seconds")
    assert 0 <= age < 5
    assert stats == {"active": True, "packets": 1, "in_use": 0, "slots": 3, "state": "scanning"}
    assert DEVICE not in str(stats)
