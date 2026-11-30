# Events (WebSocket)

The event socket is how a bot learns anything: messages, joins, role changes, and the
`InteractionCreate` that carries slash-command invocations. Bots get **everything they
can see**; `Subscribe` has no effect for them.

```
wss://app.sloga.gg/ws
```

The root document publishes the same URL in its `ws` field, so read it from there
rather than hardcoding.

## Lifecycle

```jsonc
// client -> server
{ "type": "Authenticate", "token": "<bot or session token>" }

// server -> client
{ "type": "Authenticated" }

// server -> client  (the useful payload)
{
  "type": "Ready",
  "users":    [ ... ],
  "servers":  [ ... ],
  "channels": [ ... ],
  "members":  [ ... ],
  "emojis":   [ ... ],
  "user_settings":  [ ... ],
  "channel_unreads":[ ... ],
  "policy_changes": [ ... ]
}
```

`Ready` is the **only** way to enumerate a bot's servers: there is no
`GET /users/@me/servers`. Cache `servers` from this event.

Bots are not sent `policy_changes`.

## The keepalive rule that silently breaks bots

**The server never pings you.** Presence has no timeout of its own, so a half-open
socket leaves your bot marked *online* while nothing is listening — commands are
accepted and answered into the void (or refused as `BotOffline`, depending on where the
cut is).

Send `Ping` every **10–30 seconds** and treat a missing `Pong` as a dead socket:

```jsonc
{ "type": "Ping", "data": 1234 }      // client -> server
{ "type": "Pong", "data": 1234 }      // server -> client, echoes data
```

On reconnect, make sure the old socket's handlers cannot still fire. A half-open
connection that revives will otherwise deliver the same interaction twice, and the
second response is rejected as a replay.

## Client → server events

| Type | Fields | Purpose |
|---|---|---|
| `Authenticate` | `token` | first message on the socket |
| `Ping` | `data` (any) | keepalive + latency probe |
| `BeginTyping` | `channel` | start typing indicator |
| `EndTyping` | `channel` | stop typing indicator |
| `Subscribe` | `server_id` | focus-based `UserUpdate` subscription; ≤ 15 min, 5 max, no effect for bots |

## Server → client events

Grouped, because there are a lot. Every object's schema matches the corresponding REST
object.

**Connection**

| Type | Notes |
|---|---|
| `Authenticated` | socket accepted |
| `Ready` | initial state, see above |
| `Pong` | reply to `Ping`, echoes `data` |
| `Error` | `error` is one of `LabelMe`, `InternalError`, `InvalidSession`, `OnboardingNotFinished`, `AlreadyAuthenticated` |
| `Logout` | session invalidated or bot token reset; socket closes shortly after |
| `Bulk` | `v` is an array — **process each element as its own event** |
| `Auth` | forwarded Authifier events: `DeleteSession`, `DeleteAllSessions` |

**Messages**

| Type | Key fields |
|---|---|
| `Message` | full message object + `type` |
| `MessageUpdate` | `id`, `channel`, `data` (partial message) |
| `MessageAppend` | `id`, `channel`, `append.embeds` |
| `MessageDelete` | `id`, `channel` |
| `MessageReact` / `MessageUnreact` | `id`, `channel_id`, `user_id`, `emoji_id` |
| `MessageRemoveReaction` | `id`, `channel_id`, `emoji_id` |

**Channels**

| Type | Key fields |
|---|---|
| `ChannelCreate` | full channel object + `type` |
| `ChannelUpdate` | `id`, `data`, `clear` (`Icon`, `Description`) |
| `ChannelDelete` | `id` |
| `ChannelGroupJoin` / `ChannelGroupLeave` | `id`, `user` |
| `ChannelStartTyping` / `ChannelStopTyping` | `id`, `user` |
| `ChannelAck` | `id`, `user`, `message_id` |

**Servers**

| Type | Key fields |
|---|---|
| `ServerCreate` | full server object + `type` |
| `ServerUpdate` | `id`, `data`, `clear` (`Icon`, `Banner`, `Description`) |
| `ServerDelete` | `id` |
| `ServerMemberUpdate` | `id.{server,user}`, `data`, `clear` (`Nickname`, `Avatar`) |
| `ServerMemberJoin` | `id`, `user`, `member` |
| `ServerMemberLeave` | `id`, `user` |
| `ServerRoleUpdate` | `id`, `role_id`, `data`, `clear` (`Colour`) |
| `ServerRoleDelete` | `id`, `role_id` |

**Users and emoji**

| Type | Key fields |
|---|---|
| `UserUpdate` | `id`, `data`, `clear` (`ProfileContent`, `ProfileBackground`, `StatusText`, `Avatar`, `DisplayName`) |
| `UserRelationship` | `id`, `user`, `status` |
| `UserPlatformWipe` | `user_id`, `flags` — drop the user's content |
| `EmojiCreate` / `EmojiUpdate` / `EmojiDelete` | emoji object, or `id` |

**Interactions** — the ones a bot lives on

| Type | Direction | Notes |
|---|---|---|
| `InteractionCreate` | to the bot only | `interaction` with `kind`, `channel_id`, `user_id`, `bot_id`, `token`, `options` |
| `InteractionEphemeralMessage` | to the invoking user | private bot reply, never stored |
| `InteractionAutocompleteResult` | to the invoking user | `interaction_id`, `choices` |
| `InteractionModalOpen` | to the invoking user | `interaction_id` (new), `source_id` (the opening one), `modal` |

`InteractionCreate` is **never broadcast to a channel** — it carries a response token
that only that bot may see. Check `bot_id` against your own and ignore anything else.
See [06-interactions.md](06-interactions.md).

## A working listener

`scripts/sloga_ws.py` implements the protocol with no dependencies (it writes the
RFC 6455 frames itself):

```bash
export SLOGA_BOT_TOKEN=...
python scripts/sloga_ws.py --raw --seconds 10
```

```console
{"type": "Authenticated"}
{"type": "Ready", "users": 1, "servers": 1, "channels": 1,
 "servers_list": [{"id": "01M8PPNC4ZMR2W79PBN05RB9MP", "name": "AI HUB"}]}
```

Filter and persist:

```bash
python scripts/sloga_ws.py --events Message,InteractionCreate --out events.jsonl
```

## Handling `Bulk`

Missed events are replayed inside a `Bulk` envelope after a reconnect. A loop that only
handles top-level types will silently drop them:

```python
for event in ws.events(deadline):
    stack = [event]
    while stack:
        item = stack.pop()
        if item["type"] == "Bulk":
            stack.extend(item["v"])
            continue
        handle(item)
```
