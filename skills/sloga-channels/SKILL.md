---
name: sloga-channels
description: "Create, edit, delete and organise Sloga channels and categories, including read-only, announcement, forum and voice channels."
version: 1.0.0
---

# Channels and categories

Use when creating, renaming, reordering, hiding or deleting channels, or when a channel
is in the wrong place in the sidebar.

## The two-layer model

A Sloga server has **channels** and a separate **categories** array on the server
document. Channels know nothing about categories; categories list channel ids.

```json
// GET /servers/{id}  (abridged)
{
  "channels": ["01J...", "01J..."],
  "categories": [
    { "id": "01JCAT...", "title": "START HERE", "channels": ["01J...", "01J..."] }
  ]
}
```

Consequences you must plan for:

- Creating a channel **never** creates or assigns a category.
- Editing categories means sending the **whole array**; you cannot patch one entry.
- A channel missing from every category still exists, just ungrouped.

## Create

```http
POST /servers/{server}/channels
X-Bot-Token: ...
{ "type": "Text", "name": "build-log", "description": "Progress notes" }
```

`type` is `Text`, `Voice` or `Forum` — the legacy wire form, not the `TextChannel` you
read back.

| Field | Notes |
|---|---|
| `name` | 1–32 characters |
| `description` | 0–1024; doubles as the channel "topic" |
| `nsfw` | mark 18+ |
| `spoiler` | click-to-reveal gate |
| `announcement` | **Text only**; silently dropped on voice/forum |
| `voice` | `{ "max_users": n, "disabled": false }` |
| `afk` / `afk_timeout` | requires `ManageServer`; voice only; not on a gated channel |

```bash
python scripts/sloga.py channels create $SERVER --type Text --name announcements --announcement
python scripts/sloga.py channels create $SERVER --type Voice --name "Build Room"
python scripts/sloga.py channels create $SERVER --type Forum --name skill-requests
```

Rate limit: the `/channels` bucket is 15 per 10 s.

## Place a channel in a category

Read, modify, write — never construct the array from scratch:

```bash
python scripts/sloga.py servers get $SERVER          # note existing category ids
python scripts/sloga.py servers edit $SERVER --categories-json '[
  {"id":"01JCAT...","title":"START HERE","channels":["<welcome>","<rules>"]},
  {"id":"01JCAT...","title":"BUILD","channels":["<projects>","<build-log>","<showcase>"]}
]'
```

Generating a category id: any ULID works, e.g. `01JCAT00000000000000000001`. The server
does not validate that it was issued by anyone — it stores what you send.

`scripts/apply_template.py` does exactly this safely, and is the better tool when you are
building more than one or two categories.

## Edit

```http
PATCH /channels/{channel}
{ "name": "renamed", "description": "new topic" }
```

**PATCH ignores nulls.** To clear a field, name it in `remove`:

```bash
python scripts/sloga.py channels edit $CHANNEL --remove Description
```

Valid `remove` values for a channel: `Icon`, `Description`. To change `nsfw` or
`spoiler`, send explicit booleans — `--nsfw false` works, omitting it does nothing.

## Delete

```http
DELETE /channels/{channel}
```

Returns an empty body. Deleting the last text channel of a server is allowed but leaves
the server with nowhere to talk — check `GET /servers/{id}` first if you did not create
it yourself.

Deleting a **thread** is a different route (`DELETE /channels/{thread}`), and threads
inherit their parent's permissions, not their own.

## Permission overrides on a channel

Deny sending for everyone, so only roles you re-allow can post:

```bash
# @everyone: can view and read history, cannot send or ping
python scripts/sloga.py raw PUT /channels/$CHANNEL/permissions/default \
  '{"permissions":{"allow":3145728,"deny":137443147776}}'

# a specific role gets send back
python scripts/sloga.py raw PUT /channels/$CHANNEL/permissions/$ROLE_ID \
  '{"permissions":{"allow":4194304,"deny":0}}'
```

Write with `{allow, deny}`; a role reads *back* as `{a, d}`. Sending `{a, d}` here is a
422 with an HTML body.

**Order matters.** Grant the role its `SendMessage` *before* applying the `@everyone`
deny. Once the deny lands, the account that set it no longer holds `SendMessage` in that
channel and cannot grant it back — the deny becomes permanent for that account.

The numbers above are `ViewChannel|ReadMessageHistory` = 3145728,
`SendMessage|MentionEveryone` = 137443147776, `SendMessage` = 4194304,
`MentionEveryone` = 137438953472. Decode any value with
`python scripts/sloga.py perms <n>`.

Order of resolution matters: `@everyone` override, then each role highest-rank first,
then the member's own override. See `docs/03-permissions.md`.

## Read back

```bash
python scripts/sloga.py channels get $CHANNEL
python scripts/sloga.py servers get $SERVER      # ids + category titles
python scripts/sloga.py channels messages $CHANNEL --limit 20
```

A channel object answers with `channel_type` (`TextChannel`, `VoiceChannel`,
`Category`, `Forum`, `Thread`, `DirectMessage`, `Group`, `SavedMessages`). Voice is a
flag, not a type: a voice channel is a `TextChannel` with `voice: {...}` present.

## Checklist before calling it done

- [ ] every new channel appears in exactly one category
- [ ] read-only channels actually deny `SendMessage` for `@everyone`
- [ ] `announcement` was not set on a voice or forum channel
- [ ] the AFK channel (if any) is a voice channel with `ManageServer` rights used
- [ ] nothing was deleted that you did not create
