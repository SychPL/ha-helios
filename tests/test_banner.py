"""SPEC 0.22 pkt 1-2: the helios.show_banner action, validated in HA and delivered as a banner.show command over the clock's channel."""

import asyncio

import pytest
import voluptuous as vol
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.helios import BANNER_SCHEMA, identity
from custom_components.helios.const import DOMAIN

INSTALLATION = "0f3c1b2a-9d8e-4c7b-a6f5-1e2d3c4b5a69"


async def paired(hass):
    user_id, token = await identity.async_create_identity(hass, INSTALLATION)
    entry = MockConfigEntry(domain=DOMAIN, unique_id=INSTALLATION, data={"installation_id": INSTALLATION, "user_id": user_id, "app_version": "0.22.0", "version_code": 60, "music_assistant": None})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    return entry, token


async def connected(hass, hass_ws_client):
    """A paired clock with a live helios/connect subscription; the three connect events are already read."""
    entry, token = await paired(hass)
    ws = await hass_ws_client(hass, access_token=token)
    await ws.send_json({"id": 1, "type": "helios/connect", "protocol": 2, "installation_id": INSTALLATION, "app_version": "0.22.0", "version_code": 60})
    assert (await ws.receive_json())["success"]
    for _ in range(3):
        await ws.receive_json()
    return entry, ws


async def call_and_answer(hass, ws, data, status, code=None, msg_id=2):
    """Starts the action, reads the command the clock gets, answers it like the clock would and returns (command, the action's task)."""
    task = asyncio.create_task(hass.services.async_call(DOMAIN, "show_banner", data, blocking=True))
    async with asyncio.timeout(3):
        command = (await ws.receive_json())["event"]
    await ws.send_json({"id": msg_id, "type": "helios/result", "request_id": command["request_id"], "status": status, **({"code": code} if code else {})})
    assert (await ws.receive_json())["success"]
    return command, task


async def test_action_is_registered(hass):
    await paired(hass)
    assert hass.services.has_service(DOMAIN, "show_banner")


@pytest.mark.parametrize(
    "bad",
    [
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 41},
        {"message": "x" * 121},
        {"image_entity": "sensor.front"},
        {"image_entity": "image.a,camera.b"},
        {"image_entity": "not an entity"},
        {"duration": 4},
        {"duration": 3601},
        {"duration": "soon"},
        {"blink": "maybe"},
        {"extra": True},
    ],
)
def test_schema_rejects_out_of_range_fields(bad):
    with pytest.raises(vol.Invalid):
        BANNER_SCHEMA({"config_entry_id": "abc", "title": "Kurier", **bad})


def test_schema_fills_the_defaults_and_keeps_the_limits():
    assert BANNER_SCHEMA({"config_entry_id": "abc", "title": "x" * 40}) == {"config_entry_id": "abc", "title": "x" * 40, "duration": 60, "blink": False, "sound": False, "wake_screen": True}
    full = BANNER_SCHEMA({"config_entry_id": "abc", "title": " Kurier ", "message": "m" * 120, "image_entity": "camera.front", "duration": 3600})
    assert full["title"] == "Kurier" and full["image_entity"] == "camera.front" and full["duration"] == 3600
    assert BANNER_SCHEMA({"config_entry_id": "abc", "title": "a", "duration": 5})["duration"] == 5


async def test_a_call_reaches_the_clock_as_banner_show(hass, hass_ws_client):
    entry, ws = await connected(hass, hass_ws_client)
    data = {"config_entry_id": entry.entry_id, "title": "Ktoś przy drzwiach", "message": "Kamera Front", "image_entity": "image.camera_front_person", "blink": True, "sound": True}
    command, task = await call_and_answer(hass, ws, data, "ok")
    assert command["type"] == "command" and command["command"] == "banner.show"
    assert command["args"] == {"title": "Ktoś przy drzwiach", "message": "Kamera Front", "image_entity": "image.camera_front_person", "duration": 60, "blink": True, "sound": True, "wake_screen": True}
    await task  # ok from the clock completes the action

    command, task = await call_and_answer(hass, ws, {"config_entry_id": entry.entry_id, "title": "Pranie", "message": "  ", "wake_screen": False}, "ok", msg_id=3)
    assert command["args"] == {"title": "Pranie", "duration": 60, "blink": False, "sound": False, "wake_screen": False}, "optional text and photo are absent, never empty"
    await task


async def test_an_older_clock_asks_for_helios_0_22(hass, hass_ws_client):
    entry, ws = await connected(hass, hass_ws_client)
    _, task = await call_and_answer(hass, ws, {"config_entry_id": entry.entry_id, "title": "Kurier"}, "error", "unknown_command")
    with pytest.raises(HomeAssistantError, match="Helios 0.22 or newer"):
        await task


async def test_other_refusals_keep_the_clock_code(hass, hass_ws_client):
    entry, ws = await connected(hass, hass_ws_client)
    _, task = await call_and_answer(hass, ws, {"config_entry_id": entry.entry_id, "title": "Kurier"}, "error", "not_visible")
    with pytest.raises(HomeAssistantError, match="Helios refused the command: error not_visible"):
        await task


async def test_an_offline_clock_is_an_error(hass):
    entry, _ = await paired(hass)
    with pytest.raises(HomeAssistantError, match="Helios is offline"):
        await hass.services.async_call(DOMAIN, "show_banner", {"config_entry_id": entry.entry_id, "title": "Kurier"}, blocking=True)


async def test_an_unknown_clock_is_a_validation_error(hass):
    await paired(hass)
    other = MockConfigEntry(domain="other")
    other.add_to_hass(hass)
    for entry_id in ("nope", other.entry_id):
        with pytest.raises(ServiceValidationError):
            await hass.services.async_call(DOMAIN, "show_banner", {"config_entry_id": entry_id, "title": "Kurier"}, blocking=True)
