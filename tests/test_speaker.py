"""Playback is negotiated per subscription, including old and new clocks sharing the same HA."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from homeassistant.components.media_player import MediaPlayerEntityFeature, MediaPlayerState
from homeassistant.exceptions import ServiceValidationError

from custom_components.helios import media_player
from custom_components.helios.const import valid_endpoint
from custom_components.helios.media_player import HeliosSpeaker


@pytest.fixture
def speaker(hass):
    values = {"volume_percent": 20, "music_state": "none"}
    coordinator = SimpleNamespace(installation_id="test-clock", available=True, capabilities={"play_media"},
                                  async_command=AsyncMock(), value=values.get)
    entity = HeliosSpeaker(coordinator)
    entity.hass = hass
    entity.entity_id = "media_player.test_helios"
    return entity


async def test_old_clock_cannot_play_an_audio_url(speaker):
    speaker.coordinator.capabilities = {"music"}
    assert not speaker.supported_features & MediaPlayerEntityFeature.PLAY_MEDIA
    assert speaker.supported_features & MediaPlayerEntityFeature.PAUSE
    with pytest.raises(ServiceValidationError):
        await speaker.async_play_media("music", "http://example.test/a.mp3")
    speaker.coordinator.async_command.assert_not_called()


async def test_audio_url_does_not_need_music_assistant(speaker):
    assert speaker.supported_features & MediaPlayerEntityFeature.PLAY_MEDIA
    url = "https://radio.example.test/live?stream=1"
    await speaker.async_play_media("music", url, extra={"title": "Station  One"})
    speaker.coordinator.async_command.assert_awaited_once_with("music.play_media", {"url": url, "title": "Station One"}, timeout=16)
    speaker.coordinator.value = {"volume_percent": 5, "music_state": "buffering", "media_title": "Station One"}.get
    assert speaker.state == MediaPlayerState.BUFFERING
    assert speaker.media_title == "Station One"


@pytest.mark.parametrize("kind,url", [
    ("video/mp4", "https://example.test/test.mp4"), ("music", "file:///system"),
    ("music", "https://name:password@host/stream"), ("music", "//outside/resource"),
    ("audio/wav", "http://"), ("music", "http://host:99999"), ("music", "https://example.test/\n"),
    ("url", "content://test"), ("music", ""), ("audio/mpeg", "http://[bad"),
])
async def test_invalid_urls_or_video_are_rejected_before_delivery(speaker, kind, url):
    with pytest.raises(ServiceValidationError):
        await speaker.async_play_media(kind, url)
    speaker.coordinator.async_command.assert_not_called()


async def test_radio_browser_and_signed_local_media(speaker, monkeypatch):
    resolver = AsyncMock(return_value=SimpleNamespace(url="/media/local/demo.wav", mime_type="audio/wav"))
    monkeypatch.setattr(media_player.media_source, "async_resolve_media", resolver)
    monkeypatch.setattr(media_player, "async_process_play_media_url", lambda hass, url: f"http://ha.test{url}?authSig=demo")
    item = "media-source://media_source/local/demo.wav"
    await speaker.async_play_media("music", item)
    resolver.assert_awaited_once_with(speaker.hass, item, speaker.entity_id)
    speaker.coordinator.async_command.assert_awaited_once_with("music.play_media", {"url": "http://ha.test/media/local/demo.wav?authSig=demo"}, timeout=16)
    resolver.return_value = SimpleNamespace(url="http://radio.example.test/live", mime_type="video/mp4")
    with pytest.raises(ServiceValidationError):
        await speaker.async_play_media("music", "media-source://radio_browser/test")


def test_music_endpoint_only_accepts_a_server_address():
    assert valid_endpoint("https://[::1]:8095/prefix")
    assert not valid_endpoint("https://")
    assert not valid_endpoint("http://server?token=wrong")
    assert not valid_endpoint("http://user:pass@server")
    assert not valid_endpoint("ws://server")
    assert valid_endpoint("ws://server:8927/sendspin", ("ws", "wss"))
