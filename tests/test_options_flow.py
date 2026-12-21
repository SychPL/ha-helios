"""The Configure form checks every field before the photo upload step, not only on the solid/keep path."""

from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.helios import appearance as ap
from custom_components.helios import identity
from custom_components.helios.const import DOMAIN

BEDROOM = "0f3c1b2a-9d8e-4c7b-a6f5-1e2d3c4b5a69"


async def paired(hass, installation):
    user_id, _ = await identity.async_create_identity(hass, installation)
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=installation, title=f"Helios {installation[:8]}",
        data={"installation_id": installation, "user_id": user_id, "app_version": "0.13.0", "version_code": 33, "music_assistant": None},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    return entry


def form(**overrides):
    saver = ap.SCREENSAVER_DEFAULTS
    values = {
        "theme": "warm_graphite", "background": "upload", "dim": 50, "focus_x": 50, "focus_y": 50,
        "music_token": "", "music_url": "", "sendspin_url": "", "diagnostics_url": "",
        "screensaver_mode": saver["mode"], "idle_seconds": saver["idle_seconds"], "dark_enter": saver["dark_enter"], "dark_exit": saver["dark_exit"],
        "notifications_block": True, "photos": saver["photos"], "photo_seconds": saver["photo_seconds"], "photo_dim": saver["photo_dim"],
    }
    values.update(overrides)
    return values


async def test_upload_waits_for_the_rest_of_the_form_to_be_valid(hass):
    entry = await paired(hass, BEDROOM)
    for bad, field in (
        ({"dark_enter": 10, "dark_exit": 10}, "dark_exit"),
        ({"music_url": "ma.local:8095"}, "music_url"),
        ({"sendspin_url": "http://ma.local:8927"}, "sendspin_url"),
        ({"diagnostics_url": "diag.local"}, "diagnostics_url"),
    ):
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(flow["flow_id"], form(**bad))
        assert result["type"] is FlowResultType.FORM, bad
        assert result["step_id"] == "init", bad  # not on to the upload step
        assert result["errors"] == {field: "dark_exit_too_low" if field == "dark_exit" else "invalid_url"}, bad
        hass.config_entries.options.async_abort(flow["flow_id"])


async def test_a_valid_form_still_goes_on_to_the_upload_step(hass):
    entry = await paired(hass, BEDROOM)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(flow["flow_id"], form())
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "upload"
