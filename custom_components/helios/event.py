"""Knocks on the clock's casing (SPEC 0.24): button presses for automations, one or several in a row."""

from __future__ import annotations

from homeassistant.components.event import EventDeviceClass, EventEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, SIGNAL_TAP
from .entity import HeliosEntity

# Home Assistant's standard types since 2026.12, spelled out for the older versions we support
SINGLE_PRESS, MULTI_PRESS, PRESS_COUNT = "single_press", "multi_press", "press_count"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([HeliosTap(hass.data[DOMAIN]["entries"][entry.entry_id])])


class HeliosTap(HeliosEntity, EventEntity):
    _attr_translation_key = "tap"
    _attr_device_class = EventDeviceClass.BUTTON
    _attr_event_types = [SINGLE_PRESS, MULTI_PRESS]
    _attr_icon = "mdi:gesture-tap"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "tap")

    @property
    def available(self) -> bool:
        return self.coordinator.available and "tap" in self.coordinator.capabilities

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_TAP.format(self.coordinator.entry.entry_id), self._knocked))

    @callback
    def _knocked(self, count: int) -> None:
        if count == 1:
            self._trigger_event(SINGLE_PRESS)
        else:
            self._trigger_event(MULTI_PRESS, {PRESS_COUNT: count})
        self.async_write_ha_state()
