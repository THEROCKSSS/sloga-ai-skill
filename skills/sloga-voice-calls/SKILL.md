---
name: sloga-voice-calls
description: "Join Sloga voice calls from a bot, and understand watch-together, screen share, captions, recording and remote control."
version: 1.0.0
---

# Voice, calls and watch-together

Use when working with voice channels: joining a call, understanding the media path,
driving a watch party, or getting call audio into a bot.

## The honest headline

**Voice media does not flow over the REST API.** `PUT /channels/{id}/join_call` returns a
LiveKit token and URL; the actual audio/video is WebRTC to a LiveKit SFU. A bot that wants
to *hear* or *speak into* a call has to implement a WebRTC client against LiveKit — that
is a real project, not a header you add.

This is why almost all useful bot work lives on the **control plane**: announcing calls,
tracking who is in one, starting watch parties, recording, moderating.

## Joining a call

```http
POST /channels/{voice_channel}/join_call
{ "video": false, "device_id": "..." }
```

```json
{ "token": "<livekit token>", "url": "wss://<livekit node>" }
```

```bash
python scripts/sloga.py raw POST /channels/$VOICE/join_call '{"video":false}'
```

Request fields:

| Field | Purpose |
|---|---|
| `video` | join with camera |
| `recipients` | ring specific users instead of the channel |
| `answer` / `rejoin` | accept a ringing call / rejoin after a drop |
| `force_disconnect` | drop an existing session |
| `node` | pin a voice node |
| `device_id` | identify the device |

Voice servers run in the **US, São Paulo and Singapore**; the client is handed the fastest
one automatically. A server owner can pin a call to a region instead (per-server
`voice_region`). For a bot, treat the returned `node` as opaque.

The region list is a real design concern for a hub with international members: a
Singapore-only member in a US-pinned server has a bad time.

## Ringing and decline

```http
PUT /channels/{channel}/end_ring/{target_user}
PUT /channels/{channel}/decline_call
```

A one-to-one call is a ringing invitation; `end_ring` stops it, `decline_call` answers it
negatively. Group calls are joined rather than answered.

## Screen share

```http
POST /channels/{channel}/screen_leg   { "device_id": "..." }
```

Screen sharing is its own leg on top of an existing call, and it is where the interesting
permissions live. Sloga shares up to 4K, with system audio on the Windows app, and a
"privacy shield" that pixelates notifications before they are readable.

**Annotations** — letting chosen friends draw on your screen:

```http
GET    /channels/{channel}/annotations/allow
PUT    /channels/{channel}/annotations/allow   { "allow": ["<user id>"] }
DELETE /channels/{channel}/annotations/allow
POST   /channels/{channel}/annotations         { ... stroke ... }
```

Drawing can point but cannot click or type — the two capabilities are deliberately
separate.

## Remote control

Gated by `UseRemoteControl` (bit 41), which applies to the **sharer**, not the controller.
The flow is offer → request → respond, with heartbeats while granted:

```http
POST   /channels/{channel}/control/offer
POST   /channels/{channel}/control/request
PUT    /channels/{channel}/control/offers/{offer_id}/respond
POST   /channels/{channel}/control/heartbeat
DELETE /channels/{channel}/control/{grant_id}
PUT    /channels/{channel}/rc_capable
```

Nothing starts until the sharer approves on their own screen, and a banner stays visible
for the session. For a bot, the useful part is reading the state, not driving input.

## Watch together

Gated by `UseWatchTogether` (bit 43) — **starting and controlling playback only**; viewing
is gated on `Connect` alone.

```http
POST   /channels/{channel}/watch          { "media": { ... } }
GET    /channels/{channel}/watch
PATCH  /channels/{channel}/watch          { "playing": true, "position_ms": 12000, "rate_permille": 1000 }
PUT    /channels/{channel}/watch/host     { "user": "<id>" }
PUT    /channels/{channel}/watching
DELETE /channels/{channel}/watch
```

`PATCH` requires all three of `playing`, `position_ms` and `rate_permille` — it is a full
playback state, not a partial update. `position_ms` is milliseconds; `rate_permille` is
1000 for normal speed.

**Sloga does not host or relay the video.** Each participant plays their own copy; only
"what is playing and where" passes through the server. That is why a watch party costs
them nothing in bandwidth and why a member without access to the source sees nothing.

Handing the remote over is `watch/host`; whoever holds it drives.

## Captions and recording

```http
POST /channels/{channel}/captions   { ... caption line ... }
```

Transcription runs **on the device** with a local speech model — that is why it works
inside encrypted calls. It labels each line by speaker and exports as text or subtitles.
The server route carries finished caption lines; it does not do the transcription.

```http
PUT    /channels/{channel}/recording
DELETE /channels/{channel}/recording
```

Recording needs `RecordCall` (bit 42) and is **the one voice action whose output outlives
the call**, which is why it is deliberately excluded from default permissions. The
permission gates the in-app recording indicator and attribution; it cannot stop a member
recording with OBS, and Sloga says so plainly.

## AFK handling

```http
PUT    /channels/{channel}/afk_idle   { ... }
DELETE /channels/{channel}/afk_idle
```

The AFK *designation* lives on the server (`afk_channel_id` + `afk_timeout` in seconds,
1 minute to 1 hour). Setting it on create needs `ManageServer` as well as
`ManageChannel`, and a gated channel (age, spoiler, password) cannot be the AFK channel.

## Encryption

Every call is encrypted in transit. In the Windows, Linux and Android apps end-to-end
encryption turns on automatically when everyone supports it, screen shares included — the
media server forwards frames it has no keys for. The keys come from **MLS** (RFC 9420,
OpenMLS); the `/mls/*` routes move key packages, commits and welcomes.

A bot that joins a call is a participant without keys, so it cannot be a silent listener
in an encrypted call. Plan for "record with permission" rather than "eavesdrop".

## What is actually worth automating

| Task | Feasible | How |
|---|---|---|
| announce "call starting" | yes | `POST /channels/{id}/messages` |
| list who is in voice | yes | `GET /channels/{id}` → voice state |
| start a watch party | yes, with the bit | `/watch` |
| moderate a call | yes | `can_publish`, `can_receive`, `voice_channel` |
| record a call | yes, with the bit | `/recording` |
| listen to a call | not realistically | needs a LiveKit WebRTC client |
| speak into a call | not realistically | same |

Be honest with whoever asked: the last two are a media pipeline, not an API call.
