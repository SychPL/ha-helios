import pytest
from homeassistant.config_entries import ConfigEntryState
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.helios import identity
from custom_components.helios.const import DOMAIN

INSTALLATION = "0f3c1b2a-9d8e-4c7b-a6f5-1e2d3c4b5a69"


async def paired(hass):
    user_id, token = await identity.async_create_identity(hass, INSTALLATION)
    entry = MockConfigEntry(domain=DOMAIN, unique_id=INSTALLATION, data={"installation_id": INSTALLATION, "user_id": user_id, "app_version": "0.9.0", "version_code": 28, "music_assistant": None})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    return entry, token


async def connect(ws, protocol=2, msg_id=1, capabilities=()):
    await ws.send_json({"id": msg_id, "type": "helios/connect", "protocol": protocol, "installation_id": INSTALLATION, "app_version": "0.9.0", "version_code": 28, "capabilities": list(capabilities)})
    result = await ws.receive_json()
    events = []
    if result["success"]:
        for _ in range(3):
            events.append((await ws.receive_json())["event"])
    return result, events


async def test_connect_accepts_protocol_1_and_2_and_sends_connection(hass, hass_ws_client):
    entry, token = await paired(hass)
    for protocol in (1, 2):
        ws = await hass_ws_client(hass, access_token=token)
        result, events = await connect(ws, protocol)
        assert result["success"], protocol
        assert [e["type"] for e in events] == ["connected", "appearance", "connection"]
        assert events[2]["music_assistant"] is None and events[2]["dashboard_path"] == "helios-clock" and events[2]["diagnostics_url"] is None


async def test_pairing_code_is_no_longer_part_of_connect(hass, hass_ws_client):
    entry, token = await paired(hass)
    ws = await hass_ws_client(hass, access_token=token)
    await ws.send_json({"id": 1, "type": "helios/connect", "protocol": 2, "installation_id": INSTALLATION, "app_version": "0.9.0", "version_code": 28, "pairing_code": "123456"})
    assert (await ws.receive_json())["error"]["code"] == "invalid_format"


async def test_protocol_3_is_refused(hass, hass_ws_client):
    entry, token = await paired(hass)
    ws = await hass_ws_client(hass, access_token=token)
    result, _ = await connect(ws, 3)
    assert result["error"]["code"] == "unsupported_protocol"


async def test_music_section_is_minted_on_connect_when_ma_appears(hass, hass_ws_client, monkeypatch):
    entry, token = await paired(hass)
    monkeypatch.setattr(identity, "music_source", lambda hass: ("http://ma:8095", "ma-token"))

    async def fake_create(hass, installation_id, options=None):
        return {"url": "http://ma:8095", "token": "clock-token"}

    monkeypatch.setattr(identity, "async_create_music_section", fake_create)
    ws = await hass_ws_client(hass, access_token=token)
    _, events = await connect(ws)
    assert events[2]["music_assistant"] == {"url": "http://ma:8095", "token": "clock-token", "sendspin_url": "ws://ma:8927/sendspin"}
    assert entry.data["music_assistant"] == {"url": "http://ma:8095", "token": "clock-token"}


async def until_connection(ws):
    async with __import__("asyncio").timeout(3):
        while True:
            msg = await ws.receive_json()
            if msg.get("event", {}).get("type") == "connection":
                return msg["event"]


async def test_options_change_resends_connection_without_restart(hass, hass_ws_client):
    entry, token = await paired(hass)
    coordinator = hass.data[DOMAIN]["entries"][entry.entry_id]
    ws = await hass_ws_client(hass, access_token=token)
    await connect(ws)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "diagnostics_url": "http://pc:8757/x/events"})
    await hass.async_block_till_done()
    assert (await until_connection(ws))["diagnostics_url"] == "http://pc:8757/x/events"
    hass.config_entries.async_update_entry(entry, data={**entry.data, "music_assistant": {"url": "http://ma:8095", "token": "clock-token"}}, options={**entry.options, "sendspin_url": "ws://other:8927/sendspin"})
    await hass.async_block_till_done()
    assert (await until_connection(ws))["music_assistant"]["sendspin_url"] == "ws://other:8927/sendspin"
    assert hass.data[DOMAIN]["entries"][entry.entry_id] is coordinator and entry.state is ConfigEntryState.LOADED, "options never reload the entry"


async def test_failed_section_save_keeps_the_old_token_and_revokes_only_the_new_one(hass, hass_ws_client, monkeypatch):
    entry, token = await paired(hass)
    old = {"url": "http://old:8095", "token": "old-clock-token"}
    hass.config_entries.async_update_entry(entry, data={**entry.data, "music_assistant": old})
    monkeypatch.setattr(identity, "music_source", lambda hass: ("http://new:8095", "ma-token"))
    revoked = []

    async def fake_revoke(hass, section):
        revoked.append(section)

    async def fake_create(hass, installation_id, options=None):
        return {"url": "http://new:8095", "token": "new-clock-token"}

    def failing_update(entry_, **kwargs):
        raise RuntimeError("store down")

    monkeypatch.setattr(identity, "async_revoke_music_section", fake_revoke)
    monkeypatch.setattr(identity, "async_create_music_section", fake_create)
    monkeypatch.setattr(hass.config_entries, "async_update_entry", failing_update)
    ws = await hass_ws_client(hass, access_token=token)
    _, events = await connect(ws)
    assert entry.data["music_assistant"] == old and events[2]["music_assistant"]["token"] == "old-clock-token"
    assert revoked == [{"url": "http://new:8095", "token": "new-clock-token"}], "the old token is never revoked before the new section is persisted"


async def test_a_section_from_0_8_0_is_refreshed_once(hass, hass_ws_client, monkeypatch):
    """0.8.0 stored the supervisor-internal address and no source_url: the next connect must mint a clock-facing section (SPEC 0.10 pkt 6.1)."""
    entry, token = await paired(hass)
    old = {"url": "http://d5369777-music-assistant:8094", "token": "old-clock-token"}  # no source_url
    hass.config_entries.async_update_entry(entry, data={**entry.data, "music_assistant": old})
    monkeypatch.setattr(identity, "music_source", lambda hass: ("http://d5369777-music-assistant:8094", "ma-token"))
    revoked = []

    async def fake_revoke(hass, section):
        revoked.append(section)

    async def fake_create(hass, installation_id, options=None):
        return {"url": "http://192.0.2.10:8095", "source_url": "http://d5369777-music-assistant:8094", "token": "new-clock-token", "minted": 2}

    monkeypatch.setattr(identity, "async_revoke_music_section", fake_revoke)
    monkeypatch.setattr(identity, "async_create_music_section", fake_create)
    ws = await hass_ws_client(hass, access_token=token)
    _, events = await connect(ws)
    assert events[2]["music_assistant"] == {"url": "http://192.0.2.10:8095", "token": "new-clock-token", "sendspin_url": "ws://192.0.2.10:8927/sendspin"}
    assert revoked == [old], "the internal-address token is revoked after the new section is stored"
    ws2 = await hass_ws_client(hass, access_token=token)
    revoked.clear()
    _, events = await connect(ws2, msg_id=2)
    assert revoked == [], "a section of the current revision is not refreshed again"

    # a 0.8.1 section: right address, but a token MA refuses on its LAN webserver - the revision marker forces one refresh
    hass.config_entries.async_update_entry(entry, data={**entry.data, "music_assistant": {"url": "http://192.0.2.10:8095", "source_url": "http://d5369777-music-assistant:8094", "token": "system-user-token"}})
    ws3 = await hass_ws_client(hass, access_token=token)
    _, events = await connect(ws3, msg_id=3)
    assert events[2]["music_assistant"]["token"] == "new-clock-token"
    assert revoked and revoked[-1]["token"] == "system-user-token"


async def test_ma_removed_from_ha_drops_the_section(hass, hass_ws_client, monkeypatch):
    entry, token = await paired(hass)
    hass.config_entries.async_update_entry(entry, data={**entry.data, "music_assistant": {"url": "http://old:8095", "token": "old-clock-token"}})
    revoked = []

    async def fake_revoke(hass, section):
        revoked.append(section)

    monkeypatch.setattr(identity, "async_revoke_music_section", fake_revoke)
    ws = await hass_ws_client(hass, access_token=token)
    _, events = await connect(ws)  # no loaded music_assistant entry in this test
    assert events[2]["music_assistant"] is None and entry.data["music_assistant"] is None
    assert revoked == [{"url": "http://old:8095", "token": "old-clock-token"}]


async def test_ma_server_change_revokes_the_old_token_and_mints_a_new_one(hass, hass_ws_client, monkeypatch):
    entry, token = await paired(hass)
    hass.config_entries.async_update_entry(entry, data={**entry.data, "music_assistant": {"url": "http://old:8095", "token": "old-clock-token"}})
    monkeypatch.setattr(identity, "music_source", lambda hass: ("http://new:8095", "ma-token"))
    revoked, created = [], []

    async def fake_revoke(hass, section):
        revoked.append(section)

    async def fake_create(hass, installation_id, options=None):
        created.append(installation_id)
        return {"url": "http://new:8095", "token": "new-clock-token"}

    monkeypatch.setattr(identity, "async_revoke_music_section", fake_revoke)
    monkeypatch.setattr(identity, "async_create_music_section", fake_create)
    ws = await hass_ws_client(hass, access_token=token)
    _, events = await connect(ws)
    assert revoked == [{"url": "http://old:8095", "token": "old-clock-token"}] and created == [INSTALLATION]
    assert events[2]["music_assistant"] == {"url": "http://new:8095", "token": "new-clock-token", "sendspin_url": "ws://new:8927/sendspin"}
    assert entry.data["music_assistant"]["url"] == "http://new:8095"


async def test_connect_rechecks_the_owner_after_waiting_for_the_lock(hass, hass_ws_client, monkeypatch):
    entry, token = await paired(hass)
    monkeypatch.setattr(identity, "music_source", lambda hass: ("http://ma:8095", "ma-token"))
    import asyncio

    lock = hass.data[DOMAIN]["locks"].setdefault(INSTALLATION, asyncio.Lock())
    await lock.acquire()
    ws = await hass_ws_client(hass, access_token=token)
    await ws.send_json({"id": 1, "type": "helios/connect", "protocol": 2, "installation_id": INSTALLATION, "app_version": "0.9.0", "version_code": 28})
    async with asyncio.timeout(3):
        while not lock._waiters:  # noqa: SLF001 - the handler must really be parked on the lock before the owner changes
            await asyncio.sleep(0.01)
    new_user, _ = await identity.async_create_identity(hass, INSTALLATION)  # re-pair while the connect waits
    hass.config_entries.async_update_entry(entry, data={**entry.data, "user_id": new_user})
    lock.release()
    result = await ws.receive_json()
    assert result["success"] is False and result["error"]["code"] == "unauthorized"


async def test_changing_the_pasted_token_refreshes_the_section_on_connect(hass, hass_ws_client, monkeypatch):
    entry, token = await paired(hass)
    hass.config_entries.async_update_entry(
        entry,
        data={**entry.data, "music_assistant": {"url": "http://ma:8095", "source_url": "http://ma:8094", "token": "old-paste", "minted": 2, "manual": True}},
        options={**entry.options, "music_token": "new-paste"},
    )
    monkeypatch.setattr(identity, "quiet_music_source", lambda hass: ("http://ma:8094", ""))
    seen = []

    async def fake_create(hass, installation_id, options=None):
        seen.append(options)
        return {"url": "http://ma:8095", "source_url": "http://ma:8094", "token": "new-paste", "minted": 2, "manual": True}

    monkeypatch.setattr(identity, "async_create_music_section", fake_create)
    ws = await hass_ws_client(hass, access_token=token)
    _, events = await connect(ws)
    assert seen == [{"music_token": "new-paste"}], "the options reach the section builder"
    assert events[2]["music_assistant"]["token"] == "new-paste"


async def test_a_clock_without_music_while_ma_runs_is_a_repairs_issue(hass, hass_ws_client, monkeypatch):
    from homeassistant.helpers import issue_registry as ir

    entry, token = await paired(hass)
    monkeypatch.setattr(identity, "music_source", lambda hass: ("http://ma:8095", "ha-token"))
    monkeypatch.setattr(identity, "quiet_music_source", lambda hass: ("http://ma:8095", "ha-token"))

    async def refused(hass, installation_id, options=None):
        return None  # what the MA add-on answers to create_token

    monkeypatch.setattr(identity, "async_create_music_section", refused)
    ws = await hass_ws_client(hass, access_token=token)
    result, _ = await connect(ws)
    assert result["success"]
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"no_music_{entry.entry_id}")
    assert issue is not None and issue.translation_key == "no_music" and issue.translation_placeholders["name"]

    async def pasted(hass, installation_id, options=None):
        return {"url": "http://ma:8095", "source_url": "http://ma:8095", "token": "pasted", "minted": 2, "manual": True}

    monkeypatch.setattr(identity, "async_create_music_section", pasted)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "music_token": "pasted"})
    ws2 = await hass_ws_client(hass, access_token=token)
    result, _ = await connect(ws2)
    assert result["success"]
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"no_music_{entry.entry_id}") is None


async def test_manual_music_edit_reaches_a_connected_clock_without_pairing(hass, hass_ws_client):
    entry, token = await paired(hass)
    ws = await hass_ws_client(hass, access_token=token)
    await connect(ws)
    for address, credential in (("music", "first"), ("new", "replacement"), ("new", "")):
        hass.config_entries.async_update_entry(entry, options={"music_token": credential, "music_url": f"http://{address}:8095"})
        await hass.async_block_till_done()
        expected = {"url": f"http://{address}:8095", "token": credential, "sendspin_url": f"ws://{address}:8927/sendspin"} if credential else None
        assert (await until_connection(ws))["music_assistant"] == expected
        if credential:
            assert entry.data["music_assistant"]["manual"]
            assert entry.data["music_assistant"]["token"] == credential
            # A data write schedules the entry listener once more.
            assert (await until_connection(ws))["music_assistant"] == expected
        else:
            assert entry.data["music_assistant"] is None


async def test_pending_manual_edit_never_sends_previous_token_to_new_host(hass):
    data = {"music_assistant": {"url": "http://old", "token": "old-token", "manual": True}}
    assert identity.connection_payload(hass, data, {"music_url": "http://new", "music_token": "new-token"})["music_assistant"] is None
    assert identity.connection_payload(hass, data, {})["music_assistant"] is None


async def test_play_media_service_and_capability_change_over_the_device_channel(hass, hass_ws_client):
    import asyncio
    from homeassistant.components.media_player import MediaPlayerEntityFeature

    _, token = await paired(hass)
    ws = await hass_ws_client(hass, access_token=token)
    await connect(ws, capabilities=["music", "play_media"])
    await ws.send_json({"id": 2, "type": "helios/state", "state": {"volume_percent": 30, "music_state": "none"}})
    assert (await ws.receive_json())["success"]
    await hass.async_block_till_done()
    speaker = hass.states.async_all("media_player")[0]
    assert speaker.attributes["supported_features"] & MediaPlayerEntityFeature.PLAY_MEDIA
    url = "https://audio.example.org/radio"
    data = {"entity_id": speaker.entity_id, "media_content_type": "music", "media_content_id": url}
    request = asyncio.create_task(hass.services.async_call("media_player", "play_media", data, blocking=True))
    async with asyncio.timeout(4):
        command = (await ws.receive_json())["event"]
        assert command["command"] == "music.play_media"
        assert command["args"] == {"url": url}
        await ws.send_json({"id": 3, "type": "helios/result", "request_id": command["request_id"], "status": "ok"})
        assert (await ws.receive_json())["success"]
        await request
    legacy = await hass_ws_client(hass, access_token=token)
    await connect(legacy, capabilities=["music"])
    await legacy.send_json({"id": 4, "type": "helios/state", "state": {"volume_percent": 30, "music_state": "none"}})
    assert (await legacy.receive_json())["success"]
    await hass.async_block_till_done()
    assert not hass.states.get(speaker.entity_id).attributes["supported_features"] & MediaPlayerEntityFeature.PLAY_MEDIA
