# Build your own Sloga bot

A complete guide to running your own bot on Sloga — the Discord-bot workflow, without
Discord. Everything here is tested against the live API.

If you have written a Discord bot before, the mental model transfers almost completely.
The differences are listed first, because they are the things that will bite you.

## What is different from Discord

| Discord | Sloga | Why it matters |
|---|---|---|
| `discord.py` / `discord.js` | any HTTP client, or the bundled CLI | the API is plain REST + JSON |
| Bot token in the Developer Portal | Settings → **My Bots** → Create Bot | the token is shown **once** |
| Gateway keeps the connection | you must `Ping` every 10–30 s | **the server never pings you** |
| Slash commands via `tree.sync()` | `POST /bots/{id}/commands` | reconcile on boot, don't re-create |
| Interactions arrive on the gateway | `InteractionCreate` on the same socket | a REST-only bot can **never** receive them |
| `@everyone` + Administrator bit | a bitfield, no Administrator bit | an owner is `GrantAllSafe`; roles are not |
| Emoji upload → file | the id **is** the uploaded file | `PUT /custom/emoji/{file_id}` |
| Permission overwrites `{allow, deny}` | same, but reads return `{a, d}` | writing `{a, d}` is a 422 |

The single most expensive difference: **a bot needs a live socket to receive commands.**
Your process can happily post messages over REST and still be unable to answer `/ping`,
because the interaction is delivered over the WebSocket and is refused with `BotOffline`
when nothing is listening.

## 1. Create the bot

In the client: **Settings → My Bots → Create Bot**. You get a user account, an id, and a
token. The token is shown once.

Over the API, as yourself:

```bash
curl -s https://app.sloga.gg/api/bots/create \
  -H "X-Session-Token: $SLOGA_SESSION_TOKEN" \
  -H "Content-Type: application/json" \
  -H "User-Agent: my-bot/1.0" \
  -d '{"name":"my-bot"}'
```

Store the token in the environment, never in code:

```bash
export SLOGA_BOT_TOKEN=...
```

Verify it:

```bash
curl -s https://app.sloga.gg/api/users/@me \
  -H "X-Bot-Token: $SLOGA_BOT_TOKEN" \
  -H "User-Agent: my-bot/1.0"
```

```json
{ "_id": "01M8PPFTZ0X2FN90QX4WS890NF", "username": "HERMES",
  "bot": { "owner": "01M8PP9M..." } }
```

`"bot": {...}` present means you authenticated as a bot. Limits: **5 bots per account**
(2 while the account is new).

> **The `User-Agent` header is not optional.** Cloudflare answers `403 error code: 1010`
> to clients that look like scripts. Any explicit agent works.

## 2. Give it a home

Create a server as **yourself** — a bot cannot (`POST /servers/create` returns `IsBot`).
Then invite the bot:

```bash
curl -s -X POST https://app.sloga.gg/api/bots/$BOT_ID/invite \
  -H "X-Session-Token: $SLOGA_SESSION_TOKEN" \
  -H "Content-Type: application/json" \
  -d "{\"server\":\"$SERVER_ID\"}"
```

A new bot has only `@everyone` defaults, which is **no management bits at all**. Assign it
a role before it can build anything — see [Permissions](03-permissions.md).

## 3. Register a command

```http
POST /bots/{bot_id}/commands
X-Bot-Token: ...
Content-Type: application/json

{
  "name": "8ball",
  "description": "Ask the magic 8-ball a question",
  "options": [
    { "name": "question", "description": "Your yes/no question",
      "kind": "String", "required": true }
  ]
}
```

Rules that will reject you: `name` is `^[a-z0-9_-]+$`, 1–32 chars; `description` 1–100;
at most 10 options; at most 25 choices per option. Re-registering an existing name is an
**error**, so reconcile instead:

```bash
python scripts/sloga.py commands list $BOT_ID     # what exists
python scripts/sloga.py commands create $BOT_ID --name ... --description ...
```

Commands are global unless you pass `server` to scope one to a single server.

## 4. Hold the socket

```
wss://app.sloga.gg/ws
```

```jsonc
// you -> server
{ "type": "Authenticate", "token": "<bot token>" }
// server -> you
{ "type": "Authenticated" }
{ "type": "Ready", "users": [...], "servers": [...], "channels": [...] }
```

`Ready` is the **only** way to list the servers a bot is in — there is no
`GET /users/@me/servers`.

Then keep it alive:

```jsonc
{ "type": "Ping", "data": 1 }   // -> { "type": "Pong", "data": 1 }
```

**Every 10–30 seconds.** A half-open socket leaves your bot marked online with nothing
listening, and commands are accepted and dropped.

Two more things about the socket:

- **Handlers must not survive a reconnect.** A revived half-open connection delivers the
  same interaction twice, and the second answer is rejected as a replay.
- **`Bulk` envelopes exist.** After a reconnect, missed events arrive inside
  `{"type":"Bulk","v":[...]}`. Unwrap them or lose events silently.

## 5. Answer an interaction

```json
{
  "type": "InteractionCreate",
  "interaction": {
    "_id": "01ABC...", "kind": "Command",
    "channel_id": "01ABC...", "user_id": "01ABC...", "bot_id": "01ABC...",
    "command_name": "8ball", "options": { "question": "will it work" },
    "token": "..."
  }
}
```

Note the nesting: everything is under `interaction`, not at the top of the event.

```http
POST /interactions/{interaction_id}/respond
X-Bot-Token: ...
{ "token": "<from the event>", "content": "Signs point to yes." }
```

**Both credentials are required.** Answer **once**, within **15 minutes**. The single
response slot is claimed atomically — two workers racing produce
`InteractionAlreadyResponded` for the loser.

## 6. A whole bot, in one file

`examples/minimal_bot.py` in the repo is a working bot: it registers a command, holds the
socket with the keepalive, answers with buttons, and rewrites the message when a button is
clicked.

```bash
export SLOGA_BOT_TOKEN=...
python examples/minimal_bot.py --register   # register commands, exit
python examples/minimal_bot.py              # run
```

The skeleton, if you would rather write your own:

```python
from sloga import Client
from sloga_ws import WebSocket

client = Client()                                  # reads SLOGA_BOT_TOKEN
bot_id = client.get("/users/@me")["_id"]

ws = WebSocket("wss://app.sloga.gg/ws")
ws.send_json({"type": "Authenticate", "token": client.token})

for event in ws.events():                          # pings for you
    if event.get("type") != "InteractionCreate":
        continue
    interaction = event["interaction"]             # nested
    if interaction.get("bot_id") != bot_id:
        continue                                   # someone else's bot
    client.post(f"/interactions/{interaction['_id']}/respond",
                {"token": interaction["token"], "content": "pong"})
```

## 7. Buttons and forms

```json
{
  "token": "...",
  "content": "Are you sure?",
  "components": [{ "components": [
    { "type": "Button", "custom_id": "yes", "label": "Yes", "style": "Danger" },
    { "type": "Button", "custom_id": "no",  "label": "No",  "style": "Secondary" }
  ]}]
}
```

- `custom_id` must be unique across the message (≤ 64 chars).
- **`edit: true` is the only way to change components.** The ordinary message edit route
  cannot touch them, so an empty `components` array on an `edit` response is how you
  retire a button.
- **Opening a modal consumes the interaction's single response** — it replaces the reply,
  it does not follow it.

Full detail: [Interactions](06-interactions.md).

## 8. Host it

Anywhere that can hold an outbound WebSocket. No inbound port, no public IP, no ngrok —
the bot connects out.

```bash
# systemd
[Unit]
Description=my sloga bot
After=network-online.target
[Service]
Environment=SLOGA_BOT_TOKEN=...
ExecStart=/usr/bin/python3 /opt/bot/main.py
Restart=always
[Install]
WantedBy=multi-user.target
```

`Restart=always` matters more than it looks: a dropped socket means an unreachable bot,
and a bot that is offline is invisible rather than broken.

## 9. When it breaks

| Symptom | Cause |
|---|---|
| `403 error code: 1010` | no `User-Agent` |
| HTML page titled `401` | wrong credential kind, or a route bots cannot use |
| `BotOffline` on a command | no live socket |
| `InteractionAlreadyResponded` | answered twice, or two processes racing |
| `MissingPermission` | name the bit in the error and grant it |
| `NotElevated` | rank, not permission — smaller rank is higher |
| `NotFound` on an emoji create | the path id must be the **uploaded file id** |
| 422 with an HTML body | wrong JSON shape, e.g. `{a,d}` where `{allow,deny}` is expected |

## What to build first

1. **A ping command** — proves the socket, the registration and the response path.
2. **A moderation command** — kick, ban, timeout, each with `--reason` in
   `X-Audit-Log-Reason`. Immediate value, small surface.
3. **A digest poster** — reads from somewhere and posts into a channel on a schedule.
   `POST /channels/{id}/messages` is 10 per 10 s per channel, so pace it.

Then read [Gotchas](08-gotchas.md) before adding anything clever. Every entry there cost
somebody an afternoon.
