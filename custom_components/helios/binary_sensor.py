"""Dock connected, phone charging and the microphone switch on the casing."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import HeliosEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator = hass.data[DOMAIN]["entries"][entry.entry_id]
    async_add_entities(
        [
            HeliosBinarySensor(coordinator, "dock_connected", BinarySensorDeviceClass.CONNECTIVITY),
            HeliosChargingSensor(coordinator),
            HeliosMicSwitchSensor(coordinator),
        ]
    )


class HeliosBinarySensor(HeliosEntity, BinarySensorEntity):
    def __init__(self, coordinator, key, device_class) -> None:
        super().__init__(coordinator, key)
        self._attr_translation_key = key
        self._attr_device_class = device_class

    @property
    def is_on(self):
        return self.value


class HeliosChargingSensor(HeliosBinarySensor):
    """Charging is only meaningful while a dock is known to be connected; a stop is not proof the phone was lifted."""

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "charging", BinarySensorDeviceClass.BATTERY_CHARGING)

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.value("dock_connected") is True


class HeliosMicSwitchSensor(HeliosBinarySensor):
    """On = the switch on the casing mutes the microphone for every app on the clock; Helios' own microphone setting is not this."""

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "mic_muted", None)

    @property
    def icon(self) -> str:
        return "mdi:microphone-off" if self.is_on else "mdi:microphone"
