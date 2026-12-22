"""The slideshow behind the night clock (SPEC 0.14): one album of a Home Assistant media source, one finished photo at a time.

The clock never talks to the photo store. It asks for the next photo and gets a JPEG cut to its own screen, so the store's
credentials stay here, the heavy work is done by the stronger machine, and any store with a media source will do.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Iterable
from datetime import timedelta
import hashlib
import io
import logging
from pathlib import Path
import random
import time

import aiohttp
from yarl import URL

from homeassistant.components import media_source
from homeassistant.components.http.auth import async_sign_path
from homeassistant.components.media_player import BrowseError, async_process_play_media_url
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .appearance import MAX_PIXELS

_LOGGER = logging.getLogger(__name__)
MAX_FOLDERS, MAX_PHOTOS = 500, 5000  # of one album; the rest is left out
MAX_BYTES = 40 * 1024 * 1024
LIST_SECONDS = 1800  # new photos show up within half an hour
TRIES = 5  # photos the store does not hand over before the clock is told to ask again later
GIVE_UP_SECONDS = 20  # for one answer; the clock itself waits 25
FOLDER_SECONDS, MAX_ASKED, MAX_OFFERED = 6, 60, 1000  # how far the options form looks around for albums
KEEP_WHOLE = 2 / 3  # a crop that would keep less than this shows the photo whole instead
SOURCES_WITHOUT_PHOTOS = {"camera", "radio_browser", "tts"}


class NotAPhoto(Exception):
    """What came is not a picture, or not one Home Assistant can open. It will not be one next time either."""


def photo_id(media_id: str) -> str:
    """What the clock knows a photo by: opaque, so no file or album name leaves Home Assistant."""
    return hashlib.sha256(media_id.encode()).hexdigest()[:16]


def in_order(ids: Iterable[str], after: str = "") -> list[str]:
    """A shuffled but fixed order, starting behind `after` - which may be a photo deleted since."""
    order = sorted(ids, key=photo_id)
    start = next((n for n, media_id in enumerate(order) if photo_id(media_id) > after), 0)
    return order[start:] + order[:start]


def _is_photo(item) -> bool:
    return not item.can_expand and (item.media_content_type or "").split("/")[0] == "image"  # some stores say just "image"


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
    if queue or len(found) > MAX_PHOTOS:
        _LOGGER.info("The photo album is larger than %d folders or %d photos, the rest is left out", MAX_FOLDERS, MAX_PHOTOS)
    return found[:MAX_PHOTOS]


async def async_folders(hass: HomeAssistant) -> dict[str, str]:
    """Media source id -> "Source / album" for the options form: what each source tells of its folders within a few seconds."""
    found: dict[str, str] = {}

    async def walk(top) -> None:
        found[top.media_content_id] = top.title
        queue = deque([(top.media_content_id, top.title, 0)])
        for _ in range(MAX_ASKED):
            if not queue or len(found) >= MAX_OFFERED:
                return
            media_id, label, depth = queue.popleft()
            try:
                inside = await media_source.async_browse_media(hass, media_id)
            except Exception:  # noqa: BLE001 - somebody else's integration; its folder is simply not offered further down
                continue
            for child in inside.children or ():
                if child.can_expand:
                    found[child.media_content_id] = f"{label} / {child.title}"
                    if depth < 2:  # Immich: source / instance / albums / the album
                        queue.append((child.media_content_id, found[child.media_content_id], depth + 1))

    try:
        async with asyncio.timeout(FOLDER_SECONDS):
            root = await media_source.async_browse_media(hass, None)
            # the only source answers in place of the list of sources
            tops = [root] if root.domain is not None else [child for child in root.children or () if child.domain not in SOURCES_WITHOUT_PHOTOS]
            await asyncio.gather(*(walk(top) for top in tops))  # side by side, so a store that hangs does not hide the others
    except (TimeoutError, BrowseError):
        pass  # what was found so far is still a useful list, and any id can be typed in
    return dict(sorted(found.items(), key=lambda item: item[1].casefold()))


async def _download(hass: HomeAssistant, url: str, verify_ssl: bool) -> bytes:
    async with async_get_clientsession(hass, verify_ssl=verify_ssl).get(url, timeout=aiohttp.ClientTimeout(total=15)) as answer:
        answer.raise_for_status()
        if not answer.content_type.startswith("image/"):
            raise NotAPhoto(answer.content_type)  # an endless camera stream, for one
        data = bytearray()
        async for chunk in answer.content.iter_chunked(65536):
            data += chunk
            if len(data) > MAX_BYTES:
                raise NotAPhoto("too large")
        return bytes(data)


async def _async_fetch(hass: HomeAssistant, media_id: str) -> Path | bytes:
    media = await media_source.async_resolve_media(hass, media_id, None)
    if media.path is not None:
        await hass.async_add_executor_job(media.path.stat)  # a share that is not mounted is the store's trouble, not a bad photo
        return media.path
    url = async_process_play_media_url(hass, media.url, allow_relative_url=True)  # signed when it is one of our own views
    if not url.startswith("/"):
        return await _download(hass, url, True)
    if "authSig=" not in url:  # Home Assistant leaves an address with a query unsigned
        url = async_sign_path(hass, url, timedelta(minutes=5), use_content_user=True)
    api = hass.config.api
    host = "127.0.0.1" if api.host in ("0.0.0.0", "::") else api.host  # bound to one address, it does not answer on the loopback
    return await _download(hass, f"{URL.build(scheme='https' if api.use_ssl else 'http', host=host, port=api.port)}{url}", False)  # our own certificate does not name that address


def cut(photo_file: Path | bytes, width: int, height: int) -> bytes:
    """The photo as a JPEG of exactly this size, upright and without its metadata. Runs in an executor.

    It fills the screen, unless that would throw away more than a third of it - a portrait on a wide screen, where a blind crop
    takes the faces first. Such a photo is shown whole, over a blurred copy of itself.
    """
    from PIL import Image, ImageFilter, ImageOps

    with Image.open(photo_file if isinstance(photo_file, Path) else io.BytesIO(photo_file)) as source:
        source.draft("RGB", (max(width, height),) * 2)  # a large JPEG is decoded at a fraction of its size
        if source.width * source.height > MAX_PIXELS:
            raise NotAPhoto("too many pixels")  # nothing else is, and a small Home Assistant would run out of memory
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
        self._reading: asyncio.Task | None = None
        self._start_over("")

    def _start_over(self, source: str) -> None:
        if self._reading is not None:
            self._reading.cancel()
        self._source = source
        self._photos: list[str] = []
        self._unreadable: set[str] = set()  # not photos after all: never tried again
        self._failed: set[str] = set()  # not handed over lately: left alone until the others have been tried
        self._reading = None
        self._read_at = 0.0
        self._error: Exception | None = None

    async def _async_read(self, source: str) -> None:
        try:
            found = await async_photos(self._hass, source)
        except Exception as err:  # noqa: BLE001 - not loaded yet after a restart, offline, broken: the photos already known stay
            if self._error is None:  # once per outage: the clock asks again every half a minute
                _LOGGER.warning("The photo album chosen for the clock cannot be read: %s", err or type(err).__name__)
            self._error = err
        else:
            self._error = None
            self._photos = found or self._photos  # some stores call themselves empty when they are only switched off
            self._failed.clear()
        self._read_at = time.monotonic()

    async def _async_refresh(self, source: str) -> None:
        if source != self._source:
            self._start_over(source)
        if (self._reading is None or self._reading.done()) and (not self._photos or time.monotonic() - self._read_at >= LIST_SECONDS):
            self._reading = self._hass.async_create_background_task(self._async_read(source), "helios photo album")
        if not self._photos and not self._reading.done():
            await asyncio.shield(self._reading)  # when this request runs out of time, the reading goes on for the next one
        if not self._photos and self._error is not None:
            raise self._error

    async def async_next(self, source: str, after: str, width: int, height: int) -> tuple[str, bytes] | None:
        """The next photo's id and JPEG. None when the album is empty or nothing in it opens; raises when asking again soon makes sense."""
        async with self._lock, asyncio.timeout(GIVE_UP_SECONDS):
            await self._async_refresh(source)
            photos = [media_id for media_id in self._photos if media_id not in self._unreadable]
            if photos and self._failed.issuperset(photos):
                self._failed.clear()
            # a clock that has just started says nothing about its last photo: begin anywhere, not at the same one every time
            order = in_order((media_id for media_id in photos if media_id not in self._failed), after or f"{random.getrandbits(64):016x}")
            tries = 0
            for media_id in order:
                self._failed.add(media_id)  # taken back below; if the time runs out on this one, the next request starts behind it
                try:
                    photo = await _async_fetch(self._hass, media_id)
                except NotAPhoto:
                    self._unreadable.add(media_id)
                    continue
                except Exception as err:  # noqa: BLE001 - the store, the network, a photo deleted since
                    _LOGGER.debug("A photo of the slideshow was not handed over: %s", type(err).__name__)
                    tries += 1
                    if tries >= TRIES:
                        break
                    continue
                try:
                    picture = await self._hass.async_add_executor_job(cut, photo, width, height)
                except Exception as err:  # noqa: BLE001 - whatever Pillow says of a file it cannot open
                    _LOGGER.debug("A file of the slideshow is not a photo that opens here: %s", type(err).__name__)
                    self._unreadable.add(media_id)
                    continue
                self._failed.discard(media_id)
                return photo_id(media_id), picture
        if tries:
            raise HomeAssistantError("The photo store does not hand over its photos")
        return None
