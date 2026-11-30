---
name: sloga-community-events
description: "Invite people, schedule and run Sloga calendar events, RSVP attendees and list a server on Discover."
version: 1.0.0
---

# Community: invites, events, discovery

Use when growing or scheduling: creating invites, running calendar events, tracking
RSVPs, or making a server publicly findable.

## Invites

```http
POST /channels/{channel}/invites
X-Bot-Token: ...
```

```json
{ "code": "bpaxjJRN", "creator": "01J...", "channel": "01J...", "server": "01J..." }
```

`https://app.sloga.gg/invite/<code>` is the shareable link.

```bash
python scripts/sloga.py invites create $CHANNEL
python scripts/sloga.py invites get    $CODE
python scripts/sloga.py servers invites $SERVER      # all server invites
```

Requires `InviteOthers`. A server invite created from a channel inherits that channel's
permissions, which is why the usual advice holds here too: invite people to a low-noise
channel, not to `#general`.

## Calendar events

**The body shape is unusual — get this right first:**

| Field | Type | Required | Notes |
|---|---|---|---|
| `title` | string | **yes** | 1–100 chars |
| `start` | integer | **yes** | UTC instant, **epoch milliseconds** |
| `timezone` | string | **yes** | IANA id, validated server-side |
| `end` | integer | no | UTC instant, epoch ms |
| `description` | string | no | ≤ 2000 |
| `location` | string | no | ≤ 200 free text |
| `all_day` | boolean | no | |
| `recurrence` | object | no | repeating schedule |
| `color` | string | no | |
| `channel` | string | no | link a voice/text channel |
| `attachments` | array | no | file ids |

```bash
python scripts/sloga.py events create $SERVER '{
  "title": "Raid night",
  "description": "Bring flasks",
  "start": 1796497200000,
  "end":   1796508000000,
  "timezone": "America/Denver",
  "channel": "'$VOICE_CHANNEL'"
}'
```

Epoch milliseconds, not seconds and not ISO strings. Multiply a datetime's `timestamp()`
by 1000.

### Read and update

```bash
python scripts/sloga.py events list     $SERVER
python scripts/sloga.py events upcoming            # across every server you are in
python scripts/sloga.py raw PATCH /events/event/$EVENT '{"title":"Raid night (moved)"}'
python scripts/sloga.py events delete   $EVENT
```

`GET /events/@me/upcoming` is the "what's next" feed — the same one Home surfaces.

### Invite and RSVP

```http
POST /events/event/{event}/invites     { "users": ["01J..."], "roles": ["01J..."] }
DELETE /events/event/{event}/invites/{member}
PUT /events/event/{event}/rsvp         { "status": "Going" }
GET /events/event/{event}/attendees
```

Inviting by **role** rather than by user is the way to fill a raid group: one call reaches
everyone who holds it. Attendees can accept or decline; the status is what `rsvp` sets.

### Recurring events

`recurrence` is an object on create. Prefer a native rule over creating N events —
editing one N-event chain is misery, and `GET /events/server/{server}` returns the series.

## Discovery

Two fields, two audiences:

| Field | Who sets it | Meaning |
|---|---|---|
| `discovery_requested` | owner | "please list us" |
| `discoverable` | reviewer | "we agreed" |

```bash
python scripts/sloga.py servers edit $SERVER --discoverable true
python scripts/sloga.py raw GET /discover/requests
```

`GET /discover/servers` is the public listing; `GET /discover/servers/{id}` the detail.
Until both fields are set, the server does not appear. Analytics must also be enabled on
the server for it to show up — that is a separate flag.

Discovery is a shared surface: a server appears to strangers, so do it deliberately, not
by default.

## Announcement channels

Create a text channel with `announcement: true`, then other servers can follow it:

```http
POST /channels/{source}/follow        { "channel": "<their channel id>" }
GET  /channels/{source}/followers
DELETE /channels/{source}/follow/{follow_id}
```

`POST /channels/{channel}/messages/{message}/crosspost` publishes a message to followers.
This is how a hub pushes a "new skill published" note into every member server's feed
without anyone joining anything.

## A growth sequence that works

```
1. create #welcome (read-only) with what the server is
2. create #rules (read-only) with actual rules, not vibes
3. create #introductions (open) — a first post gives people a reason to type
4. invite into #introductions, never #general
5. schedule a weekly event so there is something to join
6. only then request discovery
```

Step 5 matters more than it looks: an event is the only artefact here that gives a
stranger a specific time to show up.

## Checks

```bash
python scripts/sloga.py events upcoming
python scripts/sloga.py servers invites $SERVER
python scripts/sloga.py servers get $SERVER        # confirm flags
```

An event with a `start` in the past is accepted and simply sorts as history — verify with
`events upcoming` that yours actually appears.
