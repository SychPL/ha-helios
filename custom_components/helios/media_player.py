"""The clock as a media_player: its own output volume plus play/pause/stop of the local music session, so Assist media intents ("turn off the music", Polish "wyłącz muzykę") can target it by area."""

from __future__ import annotations

from typing import Any

from homeassistant.components import media_source
from homeassistant.components.media_player import (
    BrowseMedia, MediaPlayerDeviceClass, MediaPlayerEntity, MediaPlayerEntityFeature,
    MediaPlayerState, MediaType, async_process_play_media_url,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, valid_endpoint
from .entity import HeliosEntity

VOLUME_STEP = 0.1


def _audio_type(media_type: str | None) -> bool:
    kind = (media_type or "").lower().split(";", 1)[0].strip()
    return kind.startswith("audio/") or kind in {
        "music", "url", "radio", "track", "podcast", "sound", "tts", "application/vnd.apple.mpegurl",
        "application/x-mpegurl", "application/octet-stream",
    }


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([HeliosSpeaker(hass.data[DOMAIN]["entries"][entry.entry_id])])


class HeliosSpeaker(HeliosEntity, MediaPlayerEntity):
    """Local speaker, including direct audio playback on capable clocks."""

    _attr_translation_key = "clock_speaker"
    _attr_device_class = MediaPlayerDeviceClass.SPEAKER
    _base_features = (
        MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.VOLUME_STEP
        | MediaPlayerEntityFeature.PLAY
        | MediaPlayerEntityFeature.PAUSE
        | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.TURN_OFF
    )
    _attr_icon = "mdi:speaker"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "volume_percent")

    @property
    def state(self) -> MediaPlayerState | None:
        if not self.available:
            return None
        music = self.coordinator.value("music_state")
        if music == "buffering":
            return MediaPlayerState.BUFFERING
        if music == "playing":
            return MediaPlayerState.PLAYING
        if music == "paused":
            return MediaPlayerState.PAUSED
        voice = self.coordinator.value("voice_state")
        return MediaPlayerState.PLAYING if voice == "responding" else MediaPlayerState.IDLE

    @property
    def supported_features(self) -> MediaPlayerEntityFeature:
        features = self._base_features
        if "play_media" in self.coordinator.capabilities:
            features |= MediaPlayerEntityFeature.PLAY_MEDIA
            if "media_source" in self.hass.config.components:
                features |= MediaPlayerEntityFeature.BROWSE_MEDIA
        return features

    @property
    def media_title(self) -> str | None:
        title = self.coordinator.value("media_title")
        return title[:120] if isinstance(title, str) and title else None

    async def async_browse_media(
        self, media_content_type: MediaType | str | None = None, media_content_id: str | None = None,
    ) -> BrowseMedia:
        return await media_source.async_browse_media(
            self.hass, media_content_id,
            content_filter=lambda item: _audio_type(item.media_content_type),
        )

    async def async_play_media(self, media_type: MediaType | str, media_id: str, **kwargs: Any) -> None:
        """Resolve Radio Browser, HA Media and TTS URLs without forwarding an HA bearer token."""
        if "play_media" not in self.coordinator.capabilities:
            raise ServiceValidationError("This clock requires Helios 0.24.0 or later for direct audio playback")
        if not media_id:
            raise ServiceValidationError("Missing audio URL")
        if media_source.is_media_source_id(media_id):
            item = await media_source.async_resolve_media(self.hass, media_id, self.entity_id)
            media_id, media_type = item.url, item.mime_type or media_type
        if not _audio_type(media_type) or not media_id:
            raise ServiceValidationError("Helios can only play audio")
        if not valid_endpoint(media_id, query=True) and not (
            media_id.startswith("/") and not media_id.startswith("//") and "\\" not in media_id
        ):
            raise ServiceValidationError("Helios requires an HTTP or HTTPS audio URL")
        url = async_process_play_media_url(self.hass, media_id)
        if not valid_endpoint(url, query=True):
            raise ServiceValidationError("Home Assistant could not prepare an audio URL for Helios")
        args = {"url": url}
        extra = kwargs.get("extra")
        if isinstance(extra, dict) and isinstance(title := extra.get("title"), str) and "://" not in title:
            args["title"] = " ".join(title.split())[:120]
        await self.coordinator.async_command("music.play_media", args, timeout=16)

    async def async_media_play(self) -> None:
        await self.coordinator.async_command("music.play", {})

    async def async_media_pause(self) -> None:
        await self.coordinator.async_command("music.pause", {})

    async def async_media_stop(self) -> None:
        await self.coordinator.async_command("music.stop", {})

    async def async_turn_off(self) -> None:
        """A "turn off the music" intent lands here through the Assist media intents: stop the local session, the clock itself stays on."""
        await self.coordinator.async_command("music.stop", {})

    @property
    def volume_level(self) -> float | None:
        percent = self.value
        return None if percent is None else max(0.0, min(1.0, int(percent) / 100))

    async def async_set_volume_level(self, volume: float) -> None:
        await self.coordinator.async_command("audio.set_device_volume", {"percent": int(round(max(0.0, min(1.0, volume)) * 100))})

    async def async_volume_up(self) -> None:
        await self.async_set_volume_level((self.volume_level or 0.0) + VOLUME_STEP)

    async def async_volume_down(self) -> None:
        await self.async_set_volume_level((self.volume_level or 0.0) - VOLUME_STEP)
