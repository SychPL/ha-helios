"""Helios: a Lenovo Smart Clock 2 running the Helios app, connected over HA's own WebSocket API."""

from __future__ import annotations

from importlib import import_module
import logging
import shutil

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.typing import ConfigType
from homeassistant.setup import async_when_setup

from . import appearance as ap
from . import identity, panel, websocket
from .const import DOMAIN, new_domain_data
from .coordinator import HeliosCommandError, HeliosCoordinator
from .http import async_register_views

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.EVENT, Platform.LIGHT, Platform.NUMBER, Platform.MEDIA_PLAYER]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
# SPEC 0.22 pkt 1: the same ranges the clock checks, so a bad field fails here and nothing reaches the clock; blank text is stripped to nothing
BANNER_SCHEMA = vol.Schema(
    {
        vol.Required("config_entry_id"): cv.string,
        vol.Required("title"): vol.All(cv.string, vol.Strip, vol.Length(min=1, max=40)),
        vol.Optional("message"): vol.All(cv.string, vol.Strip, vol.Length(max=120)),
        vol.Optional("image_entity"): cv.entity_domain(["image", "camera"]),  # the clock builds the proxy URL from it: never anything else
        vol.Optional("duration", default=60): vol.All(vol.Coerce(int), vol.Range(min=5, max=3600)),
        vol.Optional("blink", default=False): cv.boolean,
        vol.Optional("sound", default=False): cv.boolean,
        vol.Optional("wake_screen", default=True): cv.boolean,
    }
)


def _attach_bluetooth(coordinator: HeliosCoordinator, proxy_cls) -> None:
    if coordinator.bluetooth is not None:
        return
    proxy = coordinator.bluetooth = proxy_cls(coordinator.hass, coordinator)
    coordinator.entry.async_on_unload(proxy.unload)
    if coordinator.connection is not None:
        proxy.sync()
        entry = coordinator.entry
        coordinator.send_connection(identity.connection_payload(coordinator.hass, dict(entry.data), dict(entry.options)))


async def _bluetooth_ready(hass: HomeAssistant, _domain: str) -> None:
    """Load optional Bleak/USB code only on hosts that actually run the Bluetooth integration."""
    try:
        module = await hass.async_add_import_executor_job(import_module, f"{__package__}.bt_proxy")
    except ImportError:
        _LOGGER.exception("Helios Bluetooth proxy unavailable, the rest of the clock remains active")
        return
    data = hass.data[DOMAIN]
    data["bt_class"] = module.BluetoothProxy
    for coordinator in data["entries"].values():
        _attach_bluetooth(coordinator, module.BluetoothProxy)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    data = hass.data.setdefault(DOMAIN, new_domain_data())
    if not data.get("ws_registered"):
        websocket.async_register(hass)
        data["ws_registered"] = True
        if "bluetooth" in hass.config.components:
            await _bluetooth_ready(hass, "bluetooth")
        else:
            async_when_setup(hass, "bluetooth", _bluetooth_ready)
    async_register_views(hass)

    async def show_banner(call: ServiceCall) -> None:
        """One call, one clock (SPEC 0.22 pkt 1-2): the clock's answer is the action's result, offline is an error and nothing is queued."""
        coordinator: HeliosCoordinator | None = hass.data[DOMAIN]["entries"].get(call.data["config_entry_id"])
        if coordinator is None:
            raise ServiceValidationError(f"{call.data['config_entry_id']} is not a loaded Helios clock")
        args = {"title": call.data["title"]}
        args |= {key: call.data[key] for key in ("message", "image_entity") if call.data.get(key)}  # optional: absent rather than empty
        args |= {key: call.data[key] for key in ("duration", "blink", "sound", "wake_screen")}
        try:
            await coordinator.async_command("banner.show", args)
        except HeliosCommandError as err:
            if err.code == "unknown_command":  # a clock older than 0.22 does not know the command at all
                raise HomeAssistantError("This clock needs Helios 0.22 or newer to show a banner") from err
            raise

    hass.services.async_register(DOMAIN, "show_banner", show_banner, schema=BANNER_SCHEMA)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    data = hass.data.setdefault(DOMAIN, new_domain_data())
    user_id = entry.data.get("user_id")
    if user_id in data["cancelled_users"] or await hass.auth.async_get_user(user_id) is None:
        # the pairing that created this entry was rolled back after its flow had already finished: either the marker is
        # still there, or (a finish that took longer than the marker's TTL) the identity is already gone - an entry whose
        # user does not exist can never authenticate, so it removes itself either way
        data["cancelled_users"].pop(user_id, None)
        hass.async_create_task(hass.config_entries.async_remove(entry.entry_id))
        return False
    repaired = await hass.async_add_executor_job(ap.repair_storage, hass.config.path("helios", entry.entry_id), dict(entry.options))
    if repaired != dict(entry.options):
        hass.config_entries.async_update_entry(entry, options=repaired)
    coordinator = HeliosCoordinator(hass, entry)
    if proxy_cls := data.get("bt_class"):
        _attach_bluetooth(coordinator, proxy_cls)
    entry.async_on_unload(entry.add_update_listener(_options_updated))
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, coordinator.installation_id)},
        manufacturer="Lenovo",
        model="Smart Clock 2",
        name=entry.title,
        sw_version=entry.data.get("app_version"),
    )
    data["entries"][entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await panel.async_register_panel(hass)
    return True


async def _options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Options saved (appearance, sendspin_url, diagnostics_url): push both snapshots over the live subscription; no reload."""
    coordinator: HeliosCoordinator | None = hass.data[DOMAIN]["entries"].get(entry.entry_id)
    if coordinator is not None:
        coordinator.send_appearance()
        if coordinator.bluetooth is not None:
            coordinator.bluetooth.sync()
        access = tuple(entry.options.get(key) or "" for key in identity.MUSIC_ACCESS_KEYS)
        if access != coordinator.music_access:
            coordinator.music_access = access
            await websocket.async_refresh_music(hass, entry, force=True)
            if coordinator.music_access != access or hass.data[DOMAIN]["entries"].get(entry.entry_id) is not coordinator:
                return
            device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, coordinator.installation_id), entry.entry_id)
            websocket.update_music_issue(hass, entry, entry.data.get("music_assistant"), device)
        coordinator.send_connection(identity.connection_payload(hass, dict(entry.data), dict(entry.options)))


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    data = hass.data.setdefault(DOMAIN, new_domain_data())
    data["cancelled_users"].pop(entry.data.get("user_id"), None)
    ir.async_delete_issue(hass, DOMAIN, f"no_music_{entry.entry_id}")
    data["locks"].pop(entry.data.get("installation_id"), None)
    await identity.async_remove_identity(hass, entry.data.get("user_id"))
    await identity.async_revoke_music_section(hass, entry.data.get("music_assistant"))
    await hass.async_add_executor_job(shutil.rmtree, hass.config.path("helios", entry.entry_id), True)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator: HeliosCoordinator | None = hass.data[DOMAIN]["entries"].pop(entry.entry_id, None)
    if coordinator is not None:
        coordinator.send_removed()
    if not hass.data[DOMAIN]["entries"]:
        panel.async_remove_panel(hass)  # the sidebar entry goes with the last clock
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
