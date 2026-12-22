"""A knock on the casing and the switch that mutes the microphone (SPEC 0.24), as Home Assistant sees them."""

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.helios import identity
from custom_components.helios.const import DOMAIN

INSTALLATION = "0f3c1b2a-9d8e-4c7b-a6f5-1e2d3c4b5a69"
TAP, SWITCH = "event.helios_0f3c1b2a_casing_tap", "binary_sensor.helios_0f3c1b2a_microphone_switch_off"


async def connected(hass, hass_ws_client, capabilities=("lamp", "volume", "music", "tap")):
    user_id, token = await identity.async_create_identity(hass, INSTALLATION)
    entry = MockConfigEntry(domain=DOMAIN, unique_id=INSTALLATION, title="Helios 0f3c1b2a", data={"installation_id": INSTALLATION, "user_id": user_id, "app_version": "0.25.0", "version_code": 52, "music_assistant": None})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    ws = await hass_ws_client(hass, access_token=token)
    await ws.send_json({"id": 1, "type": "helios/connect", "protocol": 2, "installation_id": INSTALLATION, "app_version": "0.25.0", "version_code": 52, "capabilities": list(capabilities)})
    assert (await ws.receive_json())["success"]
    for _ in range(3):
        await ws.receive_json()
    return ws


async def say(hass, ws, number, **message):
    await ws.send_json({"id": number, **message})
    answer = await ws.receive_json()
    await hass.async_block_till_done()
    return answer


async def test_every_knock_is_a_button_press(hass, hass_ws_client):
    ws = await connected(hass, hass_ws_client)
    assert (await say(hass, ws, 2, type="helios/state", state={"voice_state": "idle"}))["success"]
    assert hass.states.get(TAP).state == "unknown", "nobody has knocked yet"
    assert (await say(hass, ws, 3, type="helios/event", event="tap"))["success"]
    first = hass.states.get(TAP)
    assert first.attributes["event_type"] == "single_press" and first.attributes["device_class"] == "button"
    assert (await say(hass, ws, 4, type="helios/event", event="tap", count=1))["success"]
    assert hass.states.get(TAP).state > first.state, "a second knock is a new event"
    assert (await say(hass, ws, 5, type="helios/event", event="tap", count=2))["success"]
    pair = hass.states.get(TAP).attributes
    assert pair["event_type"] == "multi_press" and pair["press_count"] == 2
    assert (await say(hass, ws, 6, type="helios/event", event="tap"))["success"]
    assert "press_count" not in hass.states.get(TAP).attributes, "the count of the last series does not stick to a single knock"


async def test_an_older_clock_has_no_knock_and_unknown_events_are_refused(hass, hass_ws_client):
    ws = await connected(hass, hass_ws_client, capabilities=("lamp", "volume", "music"))
    await say(hass, ws, 2, type="helios/state", state={"voice_state": "idle"})
    assert hass.states.get(TAP).state == "unavailable"
    for number, wrong in enumerate(({"event": "unlock"}, {"event": "tap", "count": 0}, {"event": "tap", "count": "2"}), 3):
        assert (await say(hass, ws, number, type="helios/event", **wrong))["error"]["code"] == "invalid_format", wrong


async def test_only_the_clock_itself_can_knock(hass, hass_ws_client):
    await connected(hass, hass_ws_client)
    stranger = await hass_ws_client(hass)
    assert (await say(hass, stranger, 5, type="helios/event", event="tap"))["error"]["code"] == "unauthorized"


async def test_the_microphone_switch_is_known_or_unavailable_never_guessed(hass, hass_ws_client):
    ws = await connected(hass, hass_ws_client)
    for number, (value, state) in enumerate(((True, "on"), (False, "off"), (None, "unavailable")), 2):
        await say(hass, ws, number, type="helios/state", state={"voice_state": "idle", "mic_muted": value})
        assert hass.states.get(SWITCH).state == state, value
