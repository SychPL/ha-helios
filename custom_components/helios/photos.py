"""The slideshow behind the night clock (SPEC 0.14): one album of a Home Assistant media source, one finished photo at a time.

The clock never talks to the photo store. It asks for the next photo and gets a JPEG cut to its own screen, so the store's
credentials stay here, the heavy work is done by the stronger machine, and any store with a media source will do.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Iterable
import hashlib
import io
import logging
from pathlib import Path
import random
import time

import aiohttp

from homeassistant.components import media_source
from homeassistant.components.media_player import BrowseError, async_process_play_media_url
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

_LOGGER = logging.getLogger(__name__)
MAX_FOLDERS = 60  # an album is a folder or a few; a whole library is not an album
MAX_PHOTOS = 5000
MAX_BYTES = 40 * 1024 * 1024
LIST_SECONDS = 1800  # new photos show up within half an hour
TRIES = 20  # unreadable photos in a row before the clock is told there is none
GIVE_UP_SECONDS = 20  # for one answer; the clock itself waits 25
FOLDER_SECONDS = 6  # how long the options form may look around for albums
KEEP_WHOLE = 2 / 3  # a crop that would keep less than this shows the photo whole instead
SOURCES_WITHOUT_PHOTOS = {"camera", "radio_browser", "tts"}


def photo_id(media_id: str) -> str:
    """What the clock knows a photo by: opaque, so no file or album name leaves Home Assistant."""
    return hashlib.sha256(media_id.encode()).hexdigest()[:16]


def in_order(ids: Iterable[str], after: str = "") -> list[str]:
    """A shuffled but fixed order, starting behind `after` - which may be a photo deleted since."""
    order = sorted(ids, key=photo_id)
    start = next((n for n, media_id in enumerate(order) if photo_id(media_id) > after), 0)
    return order[start:] + order[:start]


def _is_photo(item) -> bool:
    return not item.can_expand and (item.media_content_type or "").startswith("image/")


async def async_photos(hass: HomeAssistant, source: str) -> list[str]:
    """The photos of one folder or album with its subfolders. Raises when the album itself cannot be read."""
    found: list[str] = []
    queue = deque([source])
    for _ in range(MAX_FOLDERS):
        if not queue or len(found) >= MAX_PHOTOS:
            break
        folder = queue.popleft()
        try:
            node = await media_source.async_browse_media(hass, folder)
        except Exception:  # noqa: BLE001 - somebody else's integration; one unreadable subfolder does not cost the rest
            if folder == source:
                raise
            continue
        for child in node.children or ():
            if _is_photo(child):
                found.append(child.media_content_id)
            elif child.can_expand:
                queue.append(child.media_content_id)
    return found[:MAX_PHOTOS]


async def async_folders(hass: HomeAssistant) -> dict[str, str]:
    """Media source id -> "Source / album" for the options form: every folder found in a few seconds, the nearest first."""
    folders: dict[str, str] = {}
    try:
        async with asyncio.timeout(FOLDER_SECONDS):
            root = await media_source.async_browse_media(hass, None)
            queue = deque((child, child.title, 0) for child in root.children or () if child.domain not in SOURCES_WITHOUT_PHOTOS)
            if root.domain is not None:  # the only source answers in place of the list of sources
                queue = deque([(root, root.title, 0)])
            for _ in range(MAX_FOLDERS):
                if not queue:
                    break
                node, label, depth = queue.popleft()
                folders[node.media_content_id] = label
                if depth > 2:  # Immich: source / instance / albums / the album
                    continue
                try:
                    inside = await media_source.async_browse_media(hass, node.media_content_id)
                except Exception:  # noqa: BLE001 - somebody else's integration; its folder is simply not offered further down
                    continue
                queue.extend((child, f"{label} / {child.title}", depth + 1) for child in inside.children or () if child.can_expand)
    except (TimeoutError, BrowseError):
        pass  # what was found so far is still a useful list, and any id can be typed in
    return folders


async def _download(hass: HomeAssistant, url: str, verify_ssl: bool) -> bytes:
    async with async_get_clientsession(hass, verify_ssl=verify_ssl).get(url, timeout=aiohttp.ClientTimeout(total=15)) as answer:
        answer.raise_for_status()
        if not answer.content_type.startswith("image/"):
            raise ValueError(answer.content_type)  # an endless camera stream, for one
        data = bytearray()
        async for chunk in answer.content.iter_chunked(65536):
            data += chunk
            if len(data) > MAX_BYTES:
                raise ValueError("photo too large")
        return bytes(data)


def _read(path: Path) -> bytes:
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("photo too large")
    return path.read_bytes()


async def _async_bytes(hass: HomeAssistant, media_id: str) -> bytes:
    media = await media_source.async_resolve_media(hass, media_id, None)
    if media.path is not None:
        return await hass.async_add_executor_job(_read, media.path)
    url = async_process_play_media_url(hass, media.url, allow_relative_url=True)  # signed when it is one of our own views
    if not url.startswith("/"):
        return await _download(hass, url, True)
    api = hass.config.api
    return await _download(hass, f"{'https' if api.use_ssl else 'http'}://127.0.0.1:{api.port}{url}", False)  # our own certificate does not name the loopback


def cut(data: bytes, width: int, height: int) -> bytes:
    """The photo as a JPEG of exactly this size, upright and without its metadata. Runs in an executor.

    It fills the screen, unless that would throw away more than a third of it - a portrait on a wide screen, where a blind crop
    takes the faces first. Such a photo is shown whole, over a blurred copy of itself.
    """
    from PIL import Image, ImageFilter, ImageOps

    with Image.open(io.BytesIO(data)) as source:
        source.draft("RGB", (max(width, height),) * 2)  # a large JPEG is decoded at a fraction of its size
        photo = ImageOps.exif_transpose(source).convert("RGB")
    screen = ImageOps.fit(photo, (width, height), Image.Resampling.LANCZOS)
    across, down = photo.width * height, photo.height * width
    if min(across, down) / max(across, down) < KEEP_WHOLE:
        small = screen.resize((width // 8, height // 8), Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(4))
        whole = ImageOps.contain(photo, (width, height), Image.Resampling.LANCZOS)
        screen = small.resize((width, height), Image.Resampling.BICUBIC)
        screen.paste(whole, ((width - whole.width) // 2, (height - whole.height) // 2))
    out = io.BytesIO()
    screen.save(out, format="JPEG", quality=88)
    return out.getvalue()


class Slideshow:
    """The album of one clock as last read, and the way through it."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._lock = asyncio.Lock()
        self._source = ""
        self._photos: list[str] = []
        self._read_at = 0.0
        self._warned = False

    async def _async_refresh(self, source: str) -> None:
        if source == self._source and self._photos and time.monotonic() - self._read_at < LIST_SECONDS:
            return
        if source != self._source:
            self._source, self._photos, self._warned = source, [], False
        try:
            self._photos = await async_photos(self._hass, source)
            self._warned = False
        except Exception as err:  # not loaded yet after a restart, offline, broken: the photos already known stay
            if not self._warned:  # once per outage: the clock asks again every half a minute
                self._warned = True
                _LOGGER.warning("The photo album chosen for the clock cannot be read: %s", err or type(err).__name__)
            if not self._photos:
                raise
        self._read_at = time.monotonic()

    async def async_next(self, source: str, after: str, width: int, height: int) -> tuple[str, bytes] | None:
        """The next photo's id and JPEG; None for an empty album or one with nothing readable in it. Raises when the store does not answer."""
        async with self._lock, asyncio.timeout(GIVE_UP_SECONDS):
            await self._async_refresh(source)
            # a clock that has just started says nothing about its last photo: begin anywhere, not at the same one every time
            order = in_order(self._photos, after or f"{random.getrandbits(64):016x}")
            for media_id in order[:TRIES]:
                try:
                    data = await _async_bytes(self._hass, media_id)
                    return photo_id(media_id), await self._hass.async_add_executor_job(cut, data, width, height)
                except Exception as err:  # noqa: BLE001 - the store, the network, Pillow on a broken file: the next photo may be fine
                    _LOGGER.debug("Skipped a photo of the slideshow: %s", type(err).__name__)
                    self._photos.remove(media_id)  # until the album is read again; a run of such photos would hold the show at the same spot for good
        return None
