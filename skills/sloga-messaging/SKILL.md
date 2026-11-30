---
name: sloga-messaging
description: "Send, edit, delete, reply, react, pin, thread, poll and search messages in Sloga channels."
version: 1.0.0
---

# Messaging

Use when posting anything to a channel, or when editing, deleting, reacting, pinning,
threading, polling or searching messages.

## Send

```http
POST /channels/{channel}/messages
X-Bot-Token: ...
{ "content": "hello" }
```

The full body, with every field a bot may use:

```json
{
  "content": "text",
  "attachments": ["01HFILE..."],
  "embeds": [{ "title": "...", "description": "...", "url": "...", "colour": "#F97316" }],
  "replies": [{ "id": "01HMSG...", "mention": true }],
  "masquerade": { "name": "Patch Bot", "avatar": "01HAVATAR..." },
  "interactions": { "reactions": ["👍"] },
  "components": []
}
```

```bash
python scripts/sloga.py messages send $CHANNEL --content "hello"
python scripts/sloga.py messages send $CHANNEL --content "see notes" --embed '{"title":"Notes"}'
python scripts/sloga.py messages send $CHANNEL --content "agreed" --reply $MSG --mention
```

`replies` is a list of **objects**, not ids. `interactions.reactions` seeds the quick
reactions shown on the message. `masquerade` needs the `Masquerade` permission, and it is
how a webhook-ish identity is posted.

**Only bots may attach `components`.** The ordinary send route rejects them — use an
interaction response instead (`sloga-bot-building`).

Rate limit: **10 per 10 s per channel**. Different channels have independent buckets, so
fan-out is fine and streaming into one channel is not.

## Read

```bash
python scripts/sloga.py messages list $CHANNEL --limit 50
python scripts/sloga.py messages get  $CHANNEL $MSG
python scripts/sloga.py messages search $CHANNEL "raid night"
```

`GET /channels/{id}/messages` pages backwards from newest by default and takes `limit`,
`before`, `after`, `around`, `sort`. Search is a POST with a body —
`{"query": "..."}` — and honours the same paging fields.

Reading requires `ReadMessageHistory` to see messages sent before you joined.

## Edit and delete

```bash
python scripts/sloga.py messages edit   $CHANNEL $MSG --content "corrected"
python scripts/sloga.py messages delete $CHANNEL $MSG
```

- Editing is author-only.
- Deleting **someone else's** message requires `ManageMessages`; your own needs nothing
  extra. That asymmetry is what makes self-cleaning bots possible without admin.
- `DELETE` returns an empty body.
- Bulk delete exists: `DELETE /channels/{id}/messages/bulk` with `{ "ids": [...] }`.

Editing a message does **not** let you change its components — only an interaction
response with `edit: true` can do that.

## React

```bash
python scripts/sloga.py messages react $CHANNEL $MSG "👍"
python scripts/sloga.py raw DELETE /channels/$CHANNEL/messages/$MSG/reactions/%F0%9F%91%8D
```

The emoji goes in the **path**, URL-encoded. A custom emoji is sent as `id:name`.
Removing all of one emoji versus removing only your own is two different routes:
`DELETE .../reactions/{emoji}` (all) and `DELETE .../reactions/{emoji}/@me`-style variants
appear in `docs/09-api-index.md`.

Requires `React`.

## Pin

```bash
python scripts/sloga.py messages pin   $CHANNEL $MSG
python scripts/sloga.py messages unpin $CHANNEL $MSG
```

Both need `ManageMessages` — including for the bot's own messages.

## Threads

A thread is its own channel with a `parent`.

```http
POST /channels/{channel}/threads
{ "name": "Loot rules", "message": { "content": "discuss here" } }

POST /channels/{channel}/messages/{message}/threads
{ "name": "side topic" }
```

```bash
python scripts/sloga.py raw POST /channels/$CHANNEL/threads '{"name":"Loot rules"}'
python scripts/sloga.py raw PUT  /channels/$THREAD/thread_members/@me
```

Thread membership: `GET|DELETE /channels/{thread}/thread_members/{member}`, and
`PUT .../thread_members/@me` to join. **Threads own no permission overrides** — they
delegate to the parent channel entirely.

## Forums

A forum channel holds *posts*, which are threads with a title.

```http
POST /channels/{forum}/posts
{ "title": "Add a lofi skill", "message": { "content": "..." }, "tags": [] }
```

```bash
python scripts/sloga.py raw GET  /channels/$FORUM/posts
python scripts/sloga.py raw POST /channels/$FORUM/posts \
  '{"title":"Add a lofi skill","message":{"content":"what it should do"}}'
```

Posts auto-archive after a configured idle period (0 = never). Interactions do not work
in a forum **container**, only in the posts.

## Polls

```http
POST /channels/{channel}/polls
{ "title": "Raid night", "options": [{ "text": "Tuesday" }, { "text": "Thursday" }] }
```

Then `GET /channels/{id}/polls/{poll}`, `PUT .../vote` (body `{"option": 0}`),
`DELETE .../vote` to retract, `POST .../end` to close, `GET .../voters`.

## Scheduled messages

```http
POST /channels/{target}/scheduled_messages   { "content": "...", "scheduled_at": "..." }
GET  /channels/{target}/scheduled_messages
DELETE /channels/{target}/scheduled_messages/{id}
```

Useful for a bot's digest; the route is in `docs/09-api-index.md` under `Messaging`.

## Ack / unread

```http
PUT /channels/{channel}/ack/{message}
```

Marks a channel read up to a message — what a client does when you scroll. `GET
/sync/unreads` returns the whole unread state.

## Announcements and crosspost

A channel created with `announcement: true` can be followed by other servers.
`POST /channels/{source}/follow` subscribes a channel to it;
`POST /channels/{channel}/messages/{message}/crosspost` publishes to followers.

## Destroying evidence properly

Cold but correct: when a bot posts a transient message (a status, a "checking…"
placeholder), delete it in a `finally` block. A bot's own messages need no permission, so
this always works even when the bot has been demoted mid-run.

```python
sent = client.post(f"/channels/{ch}/messages", {"content": "checking…"})
try:
    ...work...
finally:
    client.delete(f"/channels/{ch}/messages/{sent['_id']}")
```
