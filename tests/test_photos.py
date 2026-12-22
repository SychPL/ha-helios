"""The slideshow behind the night clock (SPEC 0.14): one album, one finished photo at a time, only for the clock it belongs to."""

import asyncio
import io
from types import SimpleNamespace

from PIL import Image
import pytest

from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.helios import appearance as ap
from custom_components.helios import identity, photos
from custom_components.helios.const import DOMAIN

INSTALLATION = "0f3c1b2a-9d8e-4c7b-a6f5-1e2d3c4b5a69"
URL = "/api/helios/screensaver/next"
ALBUM = "media-source://media_source/local/album"


def picture(path, size, color, **save):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path, **save)


def opened(data):
    return Image.open(io.BytesIO(data)).convert("RGB")


@pytest.fixture
async def album(hass, tmp_path):
    """Two photos, one of them in a subfolder, next to things that are not photos."""
    hass.config.media_dirs = {"local": str(tmp_path)}
    assert await async_setup_component(hass, "media_source", {})
    picture(tmp_path / "album" / "beach.jpg", (1200, 720), (200, 30, 30))
    picture(tmp_path / "album" / "2025" / "lake.png", (1200, 720), (30, 30, 200))
    (tmp_path / "album" / "song.mp3").write_bytes(b"ID3")
    (tmp_path / "empty").mkdir()
    return tmp_path


async def clock(hass, source=ALBUM, on=True):
    user_id, token = await identity.async_create_identity(hass, INSTALLATION)
    entry = MockConfigEntry(domain=DOMAIN, unique_id=INSTALLATION, data={"installation_id": INSTALLATION, "user_id": user_id, "app_version": "0.25.0", "version_code": 52, "music_assistant": None})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    saver = {**ap.SCREENSAVER_DEFAULTS, "mode": "always", "photos": on}
    look = {"version": 2, "theme": "warm_graphite", "background": {"type": "solid"}, "screensaver": saver}
    hass.config_entries.async_update_entry(entry, options={"appearance": look, "photo_source": source})
    await hass.async_block_till_done()
    return entry, token


async def test_the_clock_walks_through_the_album_and_starts_over(hass, hass_client, album):
    _, token = await clock(hass)
    client = await hass_client(token)
    seen, after = [], ""
    for _ in range(4):
        answer = await client.get(URL, params={"w": "800", "h": "480", "after": after})
        assert answer.status == 200 and answer.content_type == "image/jpeg"
        assert opened(await answer.read()).size == (800, 480)
        after = answer.headers["X-Helios-Photo"]
        seen.append(after)
    assert seen[0] != seen[1] and seen[:2] == seen[2:], "both photos, none twice in a row, then again"
    assert not any(word in " ".join(seen) for word in ("beach", "lake", "album")), "file names stay in Home Assistant"


async def test_a_square_panel_gets_a_square_photo(hass, hass_client, album):
    _, token = await clock(hass)
    client = await hass_client(token)
    assert opened(await (await client.get(URL, params={"w": "480", "h": "480"})).read()).size == (480, 480)
    for odd in ({"w": "99999", "h": "480"}, {"w": "x"}, {}):
        assert opened(await (await client.get(URL, params=odd)).read()).size == (800, 480), odd


async def test_only_a_paired_clock_with_the_slideshow_on_gets_photos(hass, hass_client, hass_client_no_auth, hass_access_token, album):
    entry, token = await clock(hass, on=False)
    client = await hass_client(token)
    assert (await client.get(URL)).status == 404, "switched off"
    hass.config_entries.async_update_entry(entry, options={**entry.options, "photo_source": ""})
    assert (await client.get(URL)).status == 404, "no album"
    assert (await (await hass_client(hass_access_token)).get(URL)).status == 404, "a person is not a clock"
    assert (await (await hass_client_no_auth()).get(URL)).status == 401


async def test_unreadable_photos_are_skipped_and_an_album_of_them_is_none(hass, hass_client, album):
    (album / "album" / "2025" / "lake.png").write_bytes(b"not a picture")
    _, token = await clock(hass)
    client = await hass_client(token)
    ids = {(await client.get(URL, params={"after": after})).headers["X-Helios-Photo"] for after in ("", "0", "f")}
    assert len(ids) == 1
    (album / "album" / "beach.jpg").write_bytes(b"neither")
    answer = await client.get(URL)
    assert answer.status == 404 and answer.headers["X-Helios-Photo"] == "none", "the clock can tell this from an address that does not exist"


async def test_a_folder_full_of_iphone_photos_still_shows_the_others(hass, hass_client, album):
    for n in range(60):
        (album / "album" / f"{n}.heic").write_bytes(b"a photo Home Assistant lists but cannot open")
    _, token = await clock(hass)
    client = await hass_client(token)
    seen, after = set(), "0"
    for _ in range(4):
        answer = await client.get(URL, params={"after": after})
        assert answer.status == 200
        after = answer.headers["X-Helios-Photo"]
        seen.add(after)
    assert len(seen) == 2


async def test_a_store_that_is_down_for_a_while_loses_no_photo(hass, hass_client, album, monkeypatch):
    entry, token = await clock(hass)
    client = await hass_client(token)
    assert (await client.get(URL)).status == 200
    fetch = photos._async_fetch

    async def down(*args):
        raise OSError("connection refused")

    monkeypatch.setattr(photos, "_async_fetch", down)
    assert [(await client.get(URL)).status for _ in range(5)] == [503] * 5
    monkeypatch.setattr(photos, "_async_fetch", fetch)
    after = ""
    seen = set()
    for _ in range(4):
        after = (await client.get(URL, params={"after": after})).headers["X-Helios-Photo"]
        seen.add(after)
    assert len(seen) == 2

    async def nothing(*args):  # what a Synology that is switched off says of its albums
        return []

    monkeypatch.setattr(photos, "async_photos", nothing)
    monkeypatch.setattr(photos, "LIST_SECONDS", -1)
    for _ in range(3):
        assert (await client.get(URL)).status == 200


async def test_a_slow_album_is_read_once_and_a_slow_photo_is_passed_over(hass, hass_client, album, monkeypatch):
    """Each request has 20 seconds. What takes longer has to get somewhere all the same."""
    _, token = await clock(hass)
    client = await hass_client(token)
    monkeypatch.setattr(photos, "GIVE_UP_SECONDS", 0.2)
    read, started = photos.async_photos, []

    async def slowly(*args):
        started.append(1)
        await asyncio.sleep(0.5)
        return await read(*args)

    monkeypatch.setattr(photos, "async_photos", slowly)
    assert (await client.get(URL)).status == 503
    await asyncio.sleep(0.6)
    assert (await client.get(URL)).status == 200 and len(started) == 1

    fetch, stuck = photos._async_fetch, []

    async def one_hangs(hass, media_id):
        stuck[:] = stuck or [media_id]
        if media_id == stuck[0]:
            await asyncio.sleep(5)
        return await fetch(hass, media_id)

    monkeypatch.setattr(photos, "_async_fetch", one_hangs)
    assert (await client.get(URL)).status == 503
    assert (await client.get(URL)).status == 200, "the next request starts behind the one that hangs"


async def test_a_clock_that_asks_before_the_integration_is_up_asks_again_soon(hass, hass_client, album):
    entry, token = await clock(hass)
    client = await hass_client(token)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert (await client.get(URL)).status == 503


async def test_a_store_not_there_yet_is_worth_asking_again(hass, hass_client, album, monkeypatch, caplog):
    """After a restart Home Assistant answers before the photo store's integration has loaded: 503, not the 404 of a clock without an album."""
    _, token = await clock(hass)
    client = await hass_client(token)
    browse = photos.media_source.async_browse_media

    async def away(*args, **kwargs):
        raise RuntimeError("not loaded yet")

    monkeypatch.setattr(photos.media_source, "async_browse_media", away)
    assert [(await client.get(URL)).status for _ in range(3)] == [503] * 3
    assert caplog.text.count("cannot be read") == 1, "said once per outage"
    monkeypatch.setattr(photos.media_source, "async_browse_media", browse)
    assert (await client.get(URL)).status == 200


async def test_a_store_that_goes_away_leaves_the_known_photos(hass, hass_client, album, monkeypatch):
    _, token = await clock(hass)
    client = await hass_client(token)
    assert (await client.get(URL)).status == 200
    monkeypatch.setattr(photos, "LIST_SECONDS", -1)  # every request reads the album again

    async def gone(*args, **kwargs):
        raise photos.BrowseError("store down")

    monkeypatch.setattr(photos.media_source, "async_browse_media", gone)
    assert (await client.get(URL)).status == 200


async def test_photos_of_other_stores_come_through_their_own_view(hass, hass_client, album, aioclient_mock, monkeypatch):
    """Immich and the like give a URL of a Home Assistant view, not a file: signed, over the loopback, never with a token."""
    out = io.BytesIO()
    Image.new("RGB", (800, 480), (9, 200, 9)).save(out, "JPEG")
    _, token = await clock(hass)
    client = await hass_client(token)

    async def resolved(hass, media_id, target):
        return photos.media_source.PlayMedia("/immich/1/abc/fullsize/image/jpeg", "image/jpeg")

    monkeypatch.setattr(photos.media_source, "async_resolve_media", resolved)
    asked = []

    async def fetched(hass, url, verify):
        asked.append((url, verify))
        return out.getvalue()

    monkeypatch.setattr(photos, "_download", fetched)
    answer = await client.get(URL)
    assert answer.status == 200 and opened(await answer.read()).getpixel((400, 240))[1] > 150
    assert asked[0][0].startswith("http://127.0.0.1:") and "authSig=" in asked[0][0] and asked[0][1] is False


async def test_an_address_with_a_query_is_signed_too_and_goes_where_home_assistant_listens(hass, album, monkeypatch):
    """Unsigned it would be a 401, and after a few of those Home Assistant bans its own address."""
    asked = []

    async def resolved(hass, media_id, target):
        return photos.media_source.PlayMedia("/synology_dsm/1/a.jpg?x=1", "image/jpeg")

    async def fetched(hass, url, verify):
        asked.append(url)
        return b""

    monkeypatch.setattr(photos.media_source, "async_resolve_media", resolved)
    monkeypatch.setattr(photos, "_download", fetched)
    assert await async_setup_component(hass, "http", {})
    for host, expected in (("0.0.0.0", "http://127.0.0.1:8123/"), ("192.0.2.7", "http://192.0.2.7:8123/"), ("fd00::7", "http://[fd00::7]:8123/")):
        monkeypatch.setattr(hass.config, "api", SimpleNamespace(host=host, port=8123, use_ssl=False))
        await photos._async_fetch(hass, "media-source://synology_dsm/x")
        assert asked[-1].startswith(expected + "synology_dsm/1/a.jpg?") and "authSig=" in asked[-1] and "x=1" in asked[-1]


async def test_folders_come_from_the_real_media_folder(hass, album):
    found = await photos.async_folders(hass)
    assert found[ALBUM].endswith(" / album") and any(label.endswith(" / album / 2025") for label in found.values())
    assert not any("song" in label or "beach" in label for label in found.values())


async def test_folders_reach_an_immich_album_and_skip_what_holds_no_photos(hass, monkeypatch):
    def node(domain, identifier, title, *children):
        item = photos.media_source.BrowseMediaSource(domain=domain, identifier=identifier, media_class="directory", media_content_type="image", title=title, can_play=False, can_expand=True)
        item.children = list(children)
        return item

    album = node("immich", "1|albums|abc", "Holidays")
    tree = [node("immich", None, "Immich", node("immich", "1", "Home", node("immich", "1|albums", "albums", album))), node("tts", None, "Text-to-speech"), node("frigate", None, "Frigate")]
    asked = []

    async def browse(hass, media_id):
        asked.append(media_id)
        if media_id is None:
            root = photos.media_source.models.RootBrowseMediaSource(media_class="app", media_content_type="apps", title="Media", can_play=False, can_expand=True)
            root.children = tree
            return root
        if media_id == "media-source://frigate":
            raise RuntimeError("somebody else's bug")
        todo = list(tree)
        while todo:
            item = todo.pop()
            if item.media_content_id == media_id:
                return item
            todo.extend(item.children)
        raise photos.BrowseError(media_id)

    monkeypatch.setattr(photos.media_source, "async_browse_media", browse)
    found = await photos.async_folders(hass)
    assert found["media-source://immich/1|albums|abc"] == "Immich / Home / albums / Holidays"
    assert "media-source://frigate" in found and not any(key.startswith("media-source://tts") for key in found)
    assert "media-source://immich/1|albums|abc" not in asked, "an album is offered without being read"


async def test_a_store_that_hangs_does_not_hide_the_albums_of_the_others(hass, monkeypatch):
    def node(domain, identifier, title, expand=True):
        return photos.media_source.BrowseMediaSource(domain=domain, identifier=identifier, media_class="directory", media_content_type="", title=title, can_play=False, can_expand=expand)

    async def browse(hass, media_id):
        if media_id is None:
            root = photos.media_source.models.RootBrowseMediaSource(media_class="app", media_content_type="apps", title="Media", can_play=False, can_expand=True)
            root.children = [node("slow", None, "Slow"), node("nas", None, "NAS")]
            return root
        if media_id == "media-source://slow":
            await asyncio.sleep(60)
        item = node("nas", None, "NAS")
        item.children = [node("nas", str(n), f"Album {n}") for n in range(80)] if media_id == "media-source://nas" else []
        return item

    monkeypatch.setattr(photos.media_source, "async_browse_media", browse)
    monkeypatch.setattr(photos, "FOLDER_SECONDS", 0.3)
    found = await photos.async_folders(hass)
    assert "media-source://slow" in found
    assert {f"media-source://nas/{n}" for n in range(80)} <= set(found), "albums are offered without being opened one by one"


def test_a_store_may_call_its_photos_just_image():
    """Google Photos does."""
    photo = SimpleNamespace(can_expand=False, media_content_type="image")
    assert photos._is_photo(photo) and not photos._is_photo(SimpleNamespace(can_expand=True, media_content_type="image"))
    assert not photos._is_photo(SimpleNamespace(can_expand=False, media_content_type=None))


async def test_an_album_is_its_photos_and_those_of_its_subfolders(hass, album):
    assert len(await photos.async_photos(hass, ALBUM)) == 2
    assert await photos.async_photos(hass, "media-source://media_source/local/empty") == []
    with pytest.raises(photos.BrowseError):
        await photos.async_photos(hass, "media-source://media_source/local/missing")


def jpeg(size, paint=None, **save):
    image = Image.new("RGB", size, (20, 20, 20))
    if paint:
        image.paste(paint[1], paint[0])
    out = io.BytesIO()
    image.save(out, "JPEG", quality=95, **save)
    return out.getvalue()


def test_a_giant_picture_is_refused_before_it_takes_the_memory(tmp_path):
    Image.new("1", (6000, 5000)).save(tmp_path / "giant.png")  # a few kilobytes on the disk, 30 million pixels in memory
    with pytest.raises(photos.NotAPhoto):
        photos.cut(tmp_path / "giant.png", 800, 480)
    assert opened(photos.cut(jpeg((6000, 5000)), 800, 480)).size == (800, 480), "a large JPEG is read at a fraction of its size"


def test_a_landscape_photo_fills_the_screen():
    cut = opened(photos.cut(jpeg((4000, 3000), ((0, 0, 4000, 3000), (200, 40, 40))), 800, 480))
    assert cut.size == (800, 480) and all(cut.getpixel(p)[0] > 150 for p in ((2, 2), (797, 477), (400, 240)))


def test_a_portrait_keeps_the_face_at_its_top():
    """A blind crop to 5:3 would throw away everything above the shoulders."""
    cut = opened(photos.cut(jpeg((3000, 4000), ((1200, 200, 1800, 800), (250, 250, 250))), 800, 480))
    assert cut.size == (800, 480)
    assert cut.getpixel((400, 60))[0] > 200, "the face is on screen"


def test_a_phone_photo_is_turned_upright_and_loses_its_metadata():
    exif = Image.Exif()
    exif[0x0112] = 6  # stored lying down
    data = photos.cut(jpeg((4000, 3000), ((0, 1200, 600, 1800), (250, 250, 250)), exif=exif), 800, 480)
    assert not Image.open(io.BytesIO(data)).getexif()
    assert opened(data).getpixel((400, 40))[0] > 200, "its left edge is the top"


def test_order_survives_a_deleted_photo():
    ids = [f"media-source://x/{n}" for n in range(9)]
    order = photos.in_order(ids)
    assert sorted(order) == sorted(ids) and photos.in_order(reversed(ids)) == order
    gone = order[3]
    rest = [i for i in ids if i != gone]
    assert photos.in_order(rest, after=photos.photo_id(gone))[0] == order[4]
    assert photos.in_order(ids, after=photos.photo_id(order[-1]))[0] == order[0]
