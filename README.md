# Helios - Home Assistant integration for the Lenovo Smart Clock 2

Home Assistant side of [Helios](https://github.com/SychPL/helios), an Android
app that turns a Lenovo Smart Clock 2 into a Home Assistant dashboard and voice
satellite. The clock connects to Home Assistant over its own WebSocket
connection; this integration registers the device and its entities, pairs the
clock with a six-digit code and hands it everything it needs to run.

No pip dependencies, push only (`iot_class: local_push`).

## Version compatibility

Starting with 0.21, `ha-helios` and the clock app share the same major and
minor number for a feature release. Update this integration to 0.25.x in
HACS and restart HA before installing
[Helios 0.25.x](https://github.com/SychPL/helios/releases/tag/v0.25.0) over the existing app.
Pairing is preserved.
Patch numbers can differ. The dashboard editor shows each paired clock's app
version and the minimum version needed by the cards on the dashboard. It
refuses to save when a clock using that dashboard is too old or its version
is unknown. Update the clocks first or create a separate dashboard for the
newer clock. Older cards can still run on older app versions; the editor checks
the actual cards. The device WebSocket protocol is versioned separately.

## What you get

| Entity | Source on the clock |
| --- | --- |
| `sensor` App version (diagnostic) | the Helios APK version |
| `sensor` Voice state | idle / listening / processing / responding / error |
| `sensor` Dock version (diagnostic) | firmware of the charging dock |
| `binary_sensor` Dock connected | the OEM dock listener |
| `binary_sensor` Phone charging | Qi charging listener; unavailable without a dock |
| `binary_sensor` Microphone switch off | on = the switch on the casing mutes the microphone (0.25+) |
| `event` Casing tap | taps on the clock's body as button presses, one or several in a row (0.25+) |
| `light` Dock lamp | on/off read from the OEM service, brightness 1-10 |
| `number` Device volume | `STREAM_MUSIC` 0-100 %, polled every 3 s |
| `media_player` Clock speaker | volume, playback controls and direct audio playback on 0.24+ |
| `sensor` Bluetooth state | the clock's BLE scanner status |

The device carries the clock's stable installation id, so the area you assign in
Home Assistant becomes the room context of every voice command (the `device_id`
passed to `assist_pipeline/run`).

## Install

1. HACS -> Integrations -> three-dot menu -> **Custom repositories** -> add this
   repository's URL, category *Integration*.
2. Install **Helios** and restart Home Assistant.
3. On the clock (Helios 0.9.0 or newer): hold HELIOS -> **Paruj z HA** (Pair
   with HA) -> pick your Home Assistant from the mDNS list or type its address.
4. Settings -> Devices and services -> **Add integration** -> Helios. Home
   Assistant shows a six-digit code valid for five minutes. Leave that dialog
   open - it is what finishes the pairing.
5. On the clock tap **Dalej** (Next) and type the code. The clock receives its
   own Home Assistant token, and if the Music Assistant integration is present,
   music access too.
6. Assign the device to an area.

Pairing the same clock again refreshes the existing entry: a new user and token,
and the old ones are removed only once the new pairing succeeded.

## Security model

This integration creates a Home Assistant user and mints a token from an
endpoint that is **not authenticated**, so it is worth stating exactly what that
means before you install it.

- **What is created.** On a successful pairing the integration creates one Home
  Assistant user per clock: system-generated, **not an administrator**,
  `local_only` (it cannot be used from outside your LAN), in the plain users
  group. Its token is a system token with a ten-year expiry. That token is the
  only credential the clock ever holds; you never paste a long-lived admin token
  into the device.
- **Who may pair.** `POST /api/helios/pair` is unauthenticated because a clock
  that has never been paired has no credential to authenticate with. It only
  accepts a six-digit code that **you** generated in the Home Assistant UI
  moments earlier and that is valid for five minutes. Five wrong codes from one
  address block that address for five minutes. Error responses are uniform and
  reveal nothing; neither the code nor the token is ever logged.
- **Device commands.** Only that user can open the clock's device channel.
  The [protocol](docs/PROTOCOL.md) lists the supported lamp, audio, banner
  and Bluetooth commands. HA never retries a timed-out command.
- **Photos.** For the slideshow the clock gets resized copies without metadata,
  never a file name or the photo store's credentials. Its token still belongs to
  a Home Assistant user, and like any other user it can open what is in **Media**.
- **Removal cleans up.** Deleting the config entry deletes the clock's user, its
  Music Assistant token and its stored background image. The clock notices,
  stops reconnecting and asks to be paired again.
- **Music Assistant credentials.** The integration reads the address and token
  of the core `music_assistant` config entry in order to mint a separate token
  for the clock (it shows up in Music Assistant's own token list).
  Direct playback from the HA Media browser works without Music Assistant.
  When Music Assistant runs as an add-on it refuses to mint a usable token at
  all, and you paste one yourself in the options - see below.

## Protocol

The WebSocket channel (`helios/connect`, `helios/state`, `helios/event`,
`helios/result`), the slideshow request, the pairing exchange (`GET`/`POST /api/helios/pair`) and the `connection` event are
described in **[docs/PROTOCOL.md](docs/PROTOCOL.md)**.

## Behaviour

- Entities stay unavailable until the clock sends its first snapshot;
  a dropped socket marks them `unavailable` with no extra heartbeats.
- Commands are confirmed or they fail: a second command for the same resource
  while the first is in flight gets `busy`.
- Music Assistant as an add-on authenticates Home Assistant as a system user,
  and Music Assistant refuses such tokens on its LAN web server. Paste a token
  once in Settings -> Devices and services -> Helios -> Configure -> *Music
  Assistant token for the clock*. It is stored as given, never verified, never
  revoked, and changing it refreshes the connected clock immediately.
  A manual token is supported. If the library is empty, check the separate
  Music Assistant and Sendspin addresses from the clock's network.
  A clock paired later takes the token already pasted for another clock, so it
  plays music from the start. A clock left without music while Music Assistant
  runs shows up in Settings -> Repairs.

## Photo slideshow

A clock with Helios 0.25 can show your own photos behind the night clock while
the room is lit. In the dark the screen stays black.

1. Put the photos in a folder under **Media > My media**, or use an album of
   any photo integration that appears in **Media**, such as Immich.
2. Open Settings -> Devices and services -> Helios -> the clock -> **Configure**.
3. Set **Night clock** to *After every quiet spell*, turn on **Slideshow in a lit
   room** and choose the **Photo album**. A media source ID can be typed in too.

**Everything in that album and its subfolders will appear on the clock**, in
random order, up to 5000 photos in 500 folders. Choose an album you are happy to
see on a shelf in that room.

Saving fetches one photo as a test, so an empty or unreadable album is refused
right away. JPEG, PNG, WebP and AVIF files work. HEIC files in a plain folder are
skipped, because Home Assistant can't open them. A photo fills the screen unless
that would cut off more than a third of it. Then it is shown whole over a blurred
copy of itself. New photos join within half an hour.

## Tap on the casing

A light tap of a finger on the body of a clock with Helios 0.25 arrives as the
event entity **Casing tap**. It is a button that reports `single_press`, or
`multi_press` with the number of taps in `press_count`. Two taps to switch off
the light in the room:

```yaml
triggers:
  - trigger: button.pressed   # Home Assistant 2026.12 or newer
    target:
      entity_id: event.bedroom_clock_casing_tap
    options:
      press_count: 2          # leave out for a single tap
actions:
  - action: light.turn_off
    target:
      area_id: bedroom
```

On an older Home Assistant use the `event.received` trigger with
`event_type: multi_press` under `options`.

The clock counts taps while Helios is on the screen and child mode is off. It
feels motion, not a click, so don't let a tap open a door or a garage. A single
tap is known half a second later, once no second one has come. Single taps also
do something on the clock: they silence a blinking dock lamp or a banner, and in
the dark they turn the night clock into a night light and back. Two taps and
more are left to your automations.

## Playing audio

Use **Clock speaker** in HA's Media browser or Radio Browser. Music Assistant
is optional. For an automation, replace the example entity with the speaker
on your clock and put `chime.mp3` in HA's local media directory.

```yaml
action: media_player.play_media
target:
  entity_id: media_player.studio_clock_speaker
data:
  media_content_id: media-source://media_source/local/chime.mp3
  media_content_type: music
```

You can also supply a direct HTTP(S) audio URL as `media_content_id`. The
clock must be able to reach it, including HA's configured media address for
local files. Use a stream supported by Android 10. A station's web page
won't play. HA prepares the URL. Helios omits it from the speaker state
and sends no HA bearer token to the stream. A signed URL grants temporary
access to the file, so keep it out of logs and shared automation examples.

The speaker reports buffering, playback and pause. Stop cancels a pending
load. Preparation times out after 12 seconds. If the clock reports
`speaker_busy`, stop local Music Assistant playback to release the speaker.
The Sendspin player and the Helios speaker are separate targets.

## Bluetooth proxy

With the HA Bluetooth integration installed, a compatible clock forwards
nearby BLE advertisements and offers three GATT connection slots. Proxying
is enabled by default for supported clocks. Turn off **Bluetooth proxy** in
the options of an individual Helios entry to stop it. Nearby device identifiers
and advertising data reach the HA Bluetooth subsystem while it runs.

On Android 10, enable Bluetooth and location and grant location permission
for scanning. The app does not read GPS coordinates. The clock menu helps
resolve missing permissions. The Helios sidebar shows scanner status, received
packet count, time since the last packet and slots in use. A registered
scanner can be idle if no device is advertising. Classic Bluetooth, advertising
from the clock and peripherals that require bonding are unsupported.

## Banner action

`helios.show_banner` shows a banner over the clock's dashboard from an automation
(Helios 0.22 or newer): a title, optional text, an optional picture from an `image.*`
or `camera.*` entity, how long it stays (5-3600 s, default 60), and whether it blinks
the dock lamp, beeps once and wakes the screen. The newest banner replaces the one up;
a tap closes it. When to show it - quiet hours, which camera - is the automation's call.

```yaml
triggers:
  - trigger: state
    entity_id: image.camera_front_person
    to: null   # state changes only; the access_token attribute changes every 5 minutes
actions:
  - action: helios.show_banner
    data:
      config_entry_id: <the clock>
      title: Someone at the door
      image_entity: image.camera_front_person
      blink: true
      sound: true
```

An offline clock fails the action; a clock older than 0.22 fails it with a message
saying so. Details: SPEC 0.22 in the Helios repository.

## Clock appearance

Settings -> Devices and services -> Helios -> the clock -> **Configure**: theme
(warm graphite / night blue), background (theme colour, keep the current photo,
or upload a new JPEG/PNG up to 10 MB), dimming 35-80 % and a focus point, plus
the Sendspin, diagnostics and Music Assistant overrides.

An uploaded photo is normalised in Home Assistant (EXIF orientation applied,
metadata stripped, transparency flattened, bounded to 1600x960, JPEG under
2 MB) and stored privately in `config/helios/<entry_id>/`. The clock fetches it
with an authenticated `GET /api/helios/appearance/<entry_id>/<image_id>`, which
serves only the current image and only to that clock's user or an administrator.

## Dashboard editor

The sidebar follows HA's language, using Polish for Polish and English for
other languages. Double-click a page name to rename it. A card's type can
be changed in its form. If HA has a newer layout, the editor keeps your
unsaved changes and offers **Download layout** before you reload.

On Helios 0.24+, choose `display: icon` for an icon-only tile or
`display: trend` for a numeric `sensor.*` without an attribute. A trend
shows the current value and 24 completed hours of HA recorder statistics.
Missing hours leave a gap. [Example dashboard](https://github.com/SychPL/helios/blob/v0.24.0/ha/helios-clock-024.yaml).

An **Image** card accepts an `image.*` or `camera.*` entity. On a clock
running 0.24, tap a camera card for a full-screen MJPEG preview through HA.
It closes on tap, when the app goes into the background or after a minute.
Snapshot-only cameras show the last frame.

The sidebar entry **Helios** (administrators only) is a visual editor for the
clock's layout: a 4x3 canvas, pages, one form per card. Click an empty cell to
add a card, click a card to edit or delete it. Entity and icon pickers are Home
Assistant's own (`ha-form`); if they fail to load the panel falls back to plain
inputs with a datalist of your entities. The editor validates with the clock's
own rules and wording, so a layout it accepts is a layout the clock accepts.

The editor has one tab per paired clock, named after its Home Assistant device,
and each tab edits the dashboard that clock shows. Every clock starts on the
shared `helios-clock`; **Own dashboard** on a tab copies the current document
into a new hidden dashboard (`helios-<clock name>`) and switches that clock to
it on the spot, without a restart. The path is stored with the clock's config
entry and sent to the app in the `connection` event.

The card list includes **Energy (PV, house, battery)** (`energy`, Helios 0.14 or newer on the clock): PV
production and house load on top, the battery charge large under it; without a battery sensor the
production / load pair is the value.

**Spotify** (`spotify`) opens the installed Spotify app on the clock. **Assistant**
(`assistant`) starts its existing Home Assistant Assist conversation; select the
clock's voice-state sensor to show its current state. **Predbat** (`predbat`)
shows a `predbat.*` entity's current status and `detail` attribute without
calling a service or showing future targets. These cards require Helios 0.20 or
newer on the clock and this integration's editor 0.21 or newer. The editor
adaptations are credited in [NOTICE](NOTICE).

**Today at a glance** (`day_plan`) selects one calendar and, optionally, one
to-do list. The clock displays the next remaining event today and up to two
open tasks; both sources are read-only and refresh every five minutes. This
card requires Helios 0.21 or newer on the clock and editor 0.21 or newer.

**Thermostat** (`climate`, Helios 0.16 or newer): the measured temperature large, the setpoint under it; on the
clock a tap opens the full control panel (setpoint, mode, preset, fan, swing).

**Readings (1–3 entities)** (`entities`): one to three ordered rows, each with an entity and an optional short
label. Select the entities in the card's list editor; any HA entity domain is accepted. Numeric states use at most
one decimal place and their HA units; a missing, unknown or unavailable value shows `—` without hiding the other
rows. The card displays values only. Its title defaults to `Odczyty`, and its header icon to
`mdi:format-list-bulleted`. Update the clock to Helios 0.19 or newer before saving this card; older clocks reject the
document and retain their previous layout. The dashboard schema stays at version 6. Drag list entries by their
handles to change the display order.

**Alerts** (`alerts`, Helios 0.17 or newer): every warning in one 1x1, 1x2 or 2x1 tile - the count and the newest
few; on the clock a tap slides in the full list with "active since" times and an optional "turn off lights" button.
Each source is a text entity plus a condition (`when`); an optional stand-in card (`empty`: energy, climate, weather,
clock or tile) takes the tile's place while everything is known and nothing applies.

It edits the `helios` section of a storage-mode dashboard through the frontend's
`lovelace/config` and `lovelace/config/save` commands; everything else in that
dashboard is left untouched. Before saving it re-reads the dashboard and
refuses to overwrite a version changed elsewhere in the meantime. A document in
schema 2-5 loads as one page and is upgraded to schema 6 on the first save -
that needs Helios 0.12 on the clock; an older clock rejects the new document
and keeps its previous layout. The JavaScript is public (no secrets in it); the
only mutation path is `lovelace/config/save`, which Home Assistant gates to
administrators.

## Contributors

[@mkaatman](https://github.com/mkaatman) contributed the English editor,
inline page renaming, card type changes, config entry API updates, detailed
error messages and upload validation in [#10](https://github.com/SychPL/ha-helios/pull/10),
[#11](https://github.com/SychPL/ha-helios/pull/11),
[#12](https://github.com/SychPL/ha-helios/pull/12) and
[#13](https://github.com/SychPL/ha-helios/pull/13).

[Mark Graham](https://github.com/markgraham924) created the original Spotify,
Assist and Predbat editor support in his fork. It was adapted for ha-helios
0.21; [NOTICE](NOTICE) links the source commits.

## Development

```bash
pip install -r requirements_test.txt
python -m pytest tests
node --test tests/panel/schema.test.mjs   # the editor's model and validator, no npm needed
```

Python 3.14; `pytest-homeassistant-custom-component` pulls in Home Assistant
2026.8.3. The suite covers the pure helpers plus component tests of pairing,
identity, the device channel and the editor panel registration; `node --test`
covers the editor's validator. GitHub Actions runs hassfest, HACS validation,
those tests, the node tests and an import check on every push.

Strings live in `strings.json` (English) and `translations/pl.json` (Polish).
Logs and exception texts are English; entity names come from translation keys,
so they follow the language of each Home Assistant user. The dashboard editor
panel does the same: Polish for Polish users, English for everyone else. Its
texts live in `panel/helios-i18n.js`, keyed by the Polish source text, so
another language is one more catalog there.

The Polish README is kept as [README.pl.md](README.pl.md).
