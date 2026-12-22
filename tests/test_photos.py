"""The slideshow behind the night clock (SPEC 0.14): one album, one finished photo at a time, only for the clock it belongs to."""

import io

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
    assert (await client.get(URL)).status == 404


async def test_a_run_of_unreadable_photos_does_not_hold_the_show(hass, hass_client, album, monkeypatch):
    """The clock names the last photo it showed, so without letting go of the bad ones it would be offered the same run for ever."""
    monkeypatch.setattr(photos, "TRIES", 2)
    for n in range(12):
        (album / "album" / f"{n}.heic").write_bytes(b"a photo Home Assistant lists but cannot open")
    _, token = await clock(hass)
    client = await hass_client(token)
    seen, after = set(), "0"
    for _ in range(12):
        answer = await client.get(URL, params={"after": after})
        if answer.status == 200:
            after = answer.headers["X-Helios-Photo"]
            seen.add(after)
    assert len(seen) == 2, "both good photos were reached"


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
