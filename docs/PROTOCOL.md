# Helios protocol

Everything between the clock and Home Assistant: how a clock is paired over
HTTP, and the WebSocket channel it uses afterwards. This document describes
protocol revision **2**; revision 1 (clocks paired before the code flow existed,
with an account token) is still accepted on the channel.

The authoritative specification, in Polish, is `docs/SPEC-0.10-onboarding.md`
in the app repository. This file is the English summary of the wire contract.

## 1. Pairing over HTTP

Pairing exists because a clock that has never been paired holds no credential.
It is the only unauthenticated surface of the integration.

### `GET /api/helios/pair`

A capability probe, no authentication, no side effects.

```json
{ "protocol": 2 }
```

The clock uses it to check that the address the user typed really is a Home
Assistant with the integration installed, before it asks for a code.

### `POST /api/helios/pair`

The transaction. The body must be exactly this shape; unknown keys are ignored,
anything malformed is `400 invalid_request`:

```json
{
  "installation_id": "0f3c1b2a-9d8e-4c7b-a6f5-1e2d3c4b5a69",
  "code": "123456",
  "app_version": "0.9.1",
  "version_code": 29
}
```

`installation_id` is a UUID the app generates once per installation, `code` is
the six digits Home Assistant is showing in the *Add integration* dialog at that
moment.

On success, `200`:

```json
{
  "protocol": 2,
  "token": "<the clock's own long-lived access token>",
  "pipeline": "<assist pipeline id>",
  "dashboard_path": "helios-clock"
}
```

Failures are deliberately uniform and say nothing about why:

| Status | Body | Meaning |
| --- | --- | --- |
| 400 | `invalid_request` | the body is not the shape above |
| 401 | `unauthorized` | wrong or expired code, or this address is blocked |
| 409 | `pairing_failed` | another pairing for this installation id is in flight |
| 503 | `not_ready` | no Assist pipeline, or the transaction timed out |

Rules that matter for anyone implementing a client:

- A code is valid for five minutes and can be claimed once.
- Five refused attempts from one source address block that address for five
  minutes. Failed attempts are logged with the source address, never with the
  code.
- The body is read with a 5 s timeout and capped at 4 KiB.
- The whole transaction runs under a lock per installation id, and so does a
  re-pair, so two clocks with the same id cannot interleave.
- The token and the code never appear in the Home Assistant log.

### What Home Assistant creates

A successful pairing creates, in this order: a per-clock Home Assistant user
(system-generated, non-admin, `local_only`, plain users group) with a ten-year
system token; optionally a Music Assistant token for the clock; then the config
entry. Only after the entry is loaded is the previous identity of a re-paired
clock retired. Any failure before that point rolls the new identity back, and
the old clock keeps working.

## 2. The WebSocket channel

The clock authenticates to the normal Home Assistant WebSocket API with its
token and then issues one subscription.

### `helios/connect`

```json
{
  "id": 1,
  "type": "helios/connect",
  "protocol": 2,
  "installation_id": "0f3c1b2a-...",
  "app_version": "0.25.0",
  "version_code": 52,
  "capabilities": ["lamp", "volume", "music", "tap", "bluetooth", "play_media"]
}
```

The entry for that installation id must exist and must belong to the connecting
user; otherwise the command fails with `unauthorized`. Errors you can get:

| Code | When |
| --- | --- |
| `unsupported_protocol` | the protocol is not 1 or 2 |
| `unauthorized` | unknown device, a different owner, or the device was re-paired while this connect was waiting |
| `not_ready` | the integration is still loading |

A successful subscribe is followed immediately by three events.

### Events pushed to the clock

All events arrive as `event` payloads of the subscription.

**`connected`** - the device identity in Home Assistant:

```json
{ "type": "connected", "device_id": "...", "area_id": "...", "name": "Bedroom clock" }
```

**`appearance`** - the full appearance snapshot (theme, background, dimming,
focus point, image URL). Sent on connect and again after every options change.

**`connection`** - everything the clock needs to run:

```json
{
  "type": "connection",
  "pipeline": "<assist pipeline id>",
  "dashboard_path": "helios-clock",
  "bluetooth": true,
  "music_assistant": { "url": "http://ma:8095", "token": "...", "sendspin_url": "ws://ma:8927/sendspin" },
  "diagnostics_url": null
}
```

`music_assistant` is `null` when there is no Music Assistant. A missing key
means "unchanged", an explicit `null` means "drop it".

**`device`** - the Home Assistant device was renamed or moved to another area,
so the clock can follow with its player name and voice context.

**`command`** - a command from Home Assistant:

```json
{ "type": "command", "request_id": "...", "command": "lamp.set_brightness", "args": { "level": 7 } }
```

Lamp commands are `lamp.turn_on`, `lamp.turn_off` and `lamp.set_brightness`
with an integer `level` from 1 to 10. `audio.set_device_volume` accepts
`percent` from 0 to 100. The player accepts `music.play`, `music.pause` and
`music.stop`. Other supported commands are described below.

**Direct audio** requires the `play_media` capability. HA resolves a media
source and sends a playable URL over the existing subscription.

```json
{ "type": "command", "request_id": "...", "command": "music.play_media", "args": { "url": "https://media.example.org/live.mp3", "title": "Studio radio" } }
```

Only HTTP(S) URLs are accepted. The optional title is the only media metadata
returned in state. Never copy a signed URL into a title. The clock confirms
when playback starts. Loading can be cancelled by `music.stop` and has a
12-second limit. HA waits up to 16 seconds. Common error codes include
`speaker_busy`, `media_error`, `media_timeout` and `stopped`.

`banner.show` (Helios 0.22, sent by the `helios.show_banner` action) shows a
banner over the dashboard:

```json
{ "type": "command", "request_id": "...", "command": "banner.show",
  "args": { "title": "Someone at the door", "message": "Front camera",
            "image_entity": "image.camera_front_person", "duration": 60,
            "blink": true, "sound": true, "wake_screen": true } }
```

`title` is 1-40 characters, `message` (optional) up to 120, `image_entity`
(optional) an `image.*` or `camera.*` entity the clock fetches itself through
`/api/image_proxy` or `/api/camera_proxy`, `duration` 5-3600 seconds; `blink`,
`sound` and `wake_screen` are booleans. Home Assistant always sends the last
four. The banner has its own resource on the clock, outside the hardware
command queue, so it never answers `busy`; it may answer `not_visible` (the
Helios panel is not in front, nothing is kept) or `invalid_args`. A clock older
than 0.22 answers `unknown_command`, which the action reports as "needs Helios
0.22 or newer". `ok` means the banner was accepted, not that its photo loaded.

**`replaced`** - another device subscribed with the same installation id. The
clock stops; it does not retry, because it no longer owns the pairing.

**`removed`** - the integration was reloaded or the entry is going away. The
clock retries the subscription on the same socket.

### `helios/state`

Telemetry, pushed by the clock whenever something changes:

```json
{
  "id": 2, "type": "helios/state",
  "state": {
    "app_version": "0.25.0", "version_code": 52, "voice_state": "idle",
    "dock_connected": true, "charging": false, "led_on": true, "led_brightness": 7,
    "pad_version": null, "volume_percent": 35, "music_state": "playing",
    "media_title": "Studio radio", "bluetooth_state": "scanning",
    "lux": 23, "mic_muted": false, "uptime_seconds": 56
  }
}
```

Entities stay `unavailable` until the first snapshot arrives. A reported
`app_version` that differs from the stored one updates the device registry.

`null` always means "not known". `mic_muted` (0.25) is the switch on the casing,
which silences the microphone for every app; it is not Helios' own microphone
setting. `charging` turns false only after five seconds without a charge. `lux`
is sent once it differs from the last value sent by a tenth of it, or by 1 below
20 lx.

### `helios/event`

Something that happened to the clock, as opposed to a state it is in. The only
event so far is a series of taps on the casing, from a clock with the `tap`
capability:

```json
{ "id": 4, "type": "helios/event", "event": "tap", "count": 2 }
```

`count` is the number of taps, 1 when it is left out. The clock sends a series
once, half a second after its last tap, and never queues it: with the channel down
it is lost. An
integration older than 0.25 answers `unknown_command`, which the clock ignores.

### Bluetooth over the active subscription

The clock advertises the `bluetooth` capability. HA sets `connection.bluetooth`
to true only when the proxy is enabled and its HA scanner is registered.
The clock checks Android permissions and radio state before scanning.
Losing the session or disabling the proxy tears down its GATT connections.

- `helios/bt/adv` carries an `adv` array of tuples
  `[address, rssi, base64_advertisement, age_ms]`. Each clock message carries
  at most 50 entries. The receiver limits processing to 200 entries and
  accepts at most 62 decoded bytes per advertisement.
- `bt.connect` takes `address`, `timeout_ms` and an `attempt` identifier.
  Successful result data contains `conn`, `mtu` and the service tree. Handles
  are local to this connection. The clock exposes three slots.
- `bt.read`, `bt.write`, `bt.read_descriptor`, `bt.write_descriptor` and
  `bt.notify` use `conn` and `handle`. Values are base64 strings in `data`.
  Characteristic writes include `response`, and notifications use `enable`.
- `helios/bt/event` reports `conn` and `event` (`notify` with `handle` and
  `data`, or `disconnected`). `bt.disconnect` closes a known `conn` or
  cancels a specific connection attempt by `address` and `attempt`.
- GATT operations expire after 10 seconds, except connection attempts
  which allow up to 30 seconds. HA adds two seconds for the reply.

### `helios/result`

The answer to one `command` event:

```json
{ "id": 3, "type": "helios/result", "request_id": "...", "status": "ok" }
```

`status` is `ok`, `busy` (another hardware command is in flight)
or `error` with a separate `code`. GATT replies can also carry a `data`
object. The default HA timeout is 10 seconds. HA does not retry timed-out
commands because the result on the device is unknown.

`helios/state`, `helios/event` and `helios/result` require an active
`helios/connect` subscription on the same connection, otherwise they fail with
`unauthorized`.

### `helios/clocks` and `helios/clock/set_dashboard` (administrators)

Used by the editor panel, never by a clock (a clock's user is not an administrator).
`helios/clocks` returns a `clocks` list with `entry_id`, `name`, `area`,
`dashboard_path`, `app_version` and `online` for each paired clock. Connected
clocks with BLE support also report a `bluetooth` object containing `active`,
`state`, `packets`, `last_packet_seconds`, `slots` and `in_use`. `helios/clock/set_dashboard` with `entry_id` and `dashboard_path` (a lowercase
slug with a hyphen, at most 64 characters) stores the path with the clock's entry; the next `connection`
event, sent right away to a connected clock, carries it. Errors: `not_found`, `invalid_format`, `unauthorized`.

## 3. The slideshow over HTTP

### `GET /api/helios/screensaver/next?w=800&h=480&after=<id>`

The next photo for the asking clock (0.25), authenticated with the clock's own
token. `w` and `h` are the clock's screen, 240 to 1920 each, otherwise 800x480 is
used. `after` is the id of the last photo shown; without it the show starts at a
random photo.

| Status | Meaning | The clock asks again |
| --- | --- | --- |
| 200 | a JPEG of exactly that size, its id in `X-Helios-Photo` | one photo ahead |
| 404 with `X-Helios-Photo: none` | the slideshow is off, no album is chosen, nothing in it can be opened, or the caller is not a paired clock | after 10 minutes |
| 503, or a 404 without that header | the integration is still starting or the photo store does not answer | after 30 seconds |

The id is a hash, so no file or album name leaves Home Assistant. The order is
shuffled but fixed: every photo of the album comes up once before any repeats.

## 4. Versioning

`PROTOCOL` in `const.py` is the revision this integration speaks, `PROTOCOLS`
the set it accepts. A clock that announces something outside that set is
refused rather than tolerated; the app shows the user that it needs an update.
