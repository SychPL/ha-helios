"""The Configure form checks every field before the photo upload step, not only on the solid/keep path."""

from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component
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
        "notifications_block": True, "photos": saver["photos"], "photo_seconds": saver["photo_seconds"], "photo_dim": saver["photo_dim"], "photo_source": "",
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


async def test_the_slideshow_needs_an_album_and_the_night_clock_in_a_lit_room(hass, tmp_path):
    """Each of these used to save fine and then show nothing at all on the clock."""
    from PIL import Image

    hass.config.media_dirs = {"local": str(tmp_path)}
    assert await async_setup_component(hass, "media_source", {})
    for name in ("empty", "family", "iphone"):
        (tmp_path / name).mkdir()
    Image.new("RGB", (64, 48)).save(tmp_path / "family" / "a.jpg")
    (tmp_path / "iphone" / "a.heic").write_bytes(b"a photo Home Assistant lists but cannot open")
    album, empty, heic = (f"media-source://media_source/local/{name}" for name in ("family", "empty", "iphone"))
    entry = await paired(hass, BEDROOM)

    async def answer(**overrides):
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(flow["flow_id"], form(background="solid", photos=True, **overrides))
        if result["type"] is FlowResultType.FORM:
            hass.config_entries.options.async_abort(flow["flow_id"])
        return result

    assert (await answer(screensaver_mode="dark", photo_source=album))["errors"] == {"photos": "photos_need_always"}
    assert (await answer(screensaver_mode="always", photo_source=""))["errors"] == {"photo_source": "no_photos"}
    assert (await answer(screensaver_mode="always", photo_source=empty))["errors"] == {"photo_source": "no_photos"}
    assert (await answer(screensaver_mode="always", photo_source=heic))["errors"] == {"photo_source": "no_photos"}
    assert (await answer(screensaver_mode="always", photo_source="media-source://nobody/x"))["errors"] == {"photo_source": "no_photos"}
    assert (await answer(screensaver_mode="always", photo_source=album))["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["photo_source"] == album and entry.options["appearance"]["screensaver"]["photos"] is True


async def test_an_error_does_not_throw_away_what_was_filled_in(hass, tmp_path):
    """The dialog shows what the flow suggests; with the stored values there, the second Submit switched the slideshow off again."""
    hass.config.media_dirs = {"local": str(tmp_path)}
    assert await async_setup_component(hass, "media_source", {})
    entry = await paired(hass, BEDROOM)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    filled = form(background="solid", photos=True, screensaver_mode="dark", photo_seconds=45)
    result = await hass.config_entries.options.async_configure(flow["flow_id"], filled)
    assert result["errors"] == {"photos": "photos_need_always"}
    shown = {key.schema: key.description["suggested_value"] for key in result["data_schema"].schema if key.description}
    assert shown["photos"] is True and shown["photo_seconds"] == 45 and shown["screensaver_mode"] == "dark"


async def test_an_album_out_of_reach_does_not_block_the_other_settings(hass, tmp_path):
    from PIL import Image

    hass.config.media_dirs = {"local": str(tmp_path)}
    assert await async_setup_component(hass, "media_source", {})
    (tmp_path / "family").mkdir()
    Image.new("RGB", (64, 48)).save(tmp_path / "family" / "a.jpg")
    entry = await paired(hass, BEDROOM)
    wanted = {"background": "solid", "photos": True, "screensaver_mode": "always", "photo_source": "media-source://media_source/local/family"}
    for step in ("chosen", "gone"):
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(flow["flow_id"], form(**wanted, theme="night_blue" if step == "gone" else "warm_graphite"))
        assert result["type"] is FlowResultType.CREATE_ENTRY, step
        (tmp_path / "family" / "a.jpg").unlink(missing_ok=True)
    assert entry.options["appearance"]["theme"] == "night_blue"


async def test_the_form_lists_albums_and_keeps_the_chosen_one(hass, tmp_path):
    hass.config.media_dirs = {"local": str(tmp_path)}
    assert await async_setup_component(hass, "media_source", {})
    (tmp_path / "family").mkdir()
    entry = await paired(hass, BEDROOM)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "photo_source": "media-source://immich/1|albums|gone"})
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    field = next(key for key in flow["data_schema"].schema if key == "photo_source")
    offered = [option["value"] for option in flow["data_schema"].schema[field].config["options"]]
    assert "media-source://media_source/local/family" in offered
    assert field.description["suggested_value"] in offered, "a store that is away for now does not lose the choice"
