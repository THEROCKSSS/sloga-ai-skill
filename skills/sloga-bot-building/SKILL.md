---
name: sloga-bot-building
description: "Build a Sloga bot: register slash commands, handle interactions, send buttons and forms, and hold a live event socket."
version: 1.0.0
---

# Building a Sloga bot

Use when writing or debugging a bot: registering commands, answering interactions,
attaching components, opening forms, or keeping a stable connection.

## What a bot is here

A bot is an ordinary user account with a `bot` field, its own token, and no process
hosted by Sloga. **Nothing about your bot runs on their servers.** If your process is not
connected, your bot is offline and commands addressed to it are refused immediately with
`BotOffline`.

That single fact dictates the architecture: a bot needs a **live WebSocket**, not just
REST. A REST-only bot can post messages but can never receive a slash command.

## Create and authenticate

Settings → My Bots → Create Bot, or:

```http
POST /bots/create
X-Session-Token: ...
{ "name": "my-bot" }
```

Send `X-Bot-Token` on every request. Limits: **5 bots per account** (2 while new).

## Step 1 — register commands

```http
POST /bots/{bot_id}/commands
X-Bot-Token: ...

{
  "name": "8ball",
  "description": "Ask the magic 8-ball a question",
  "options": [
    { "name": "question", "description": "Your yes/no question",
      "kind": "String", "required": true }
  ]
}
```

```bash
python scripts/sloga.py commands create $BOT \
  --name 8ball --description "Ask the magic 8-ball a question" \
  --options '[{"name":"question","description":"Your yes/no question","kind":"String","required":true}]'
```

Reconcile on boot: `GET /bots/{bot_id}/commands`, PATCH the differences, create what is
missing. Re-registering an existing name is an error.

Rules: name 1–32 chars `^[a-z0-9_-]+$`; description 1–100; ≤ 10 options; ≤ 25 choices per
option; `choices` only on String/Integer; `choices` and `autocomplete` are mutually
exclusive.

Values arrive as **strings** whatever the kind, but the server validates them against the
kind first.

## Step 2 — hold the socket

```jsonc
// connect wss://app.sloga.gg/ws
{ "type": "Authenticate", "token": "<bot token>" }
// ->
{ "type": "Authenticated" }
{ "type": "Ready", "users": [...], "servers": [...], "channels": [...] }
```

Then **ping every 20 seconds**:

```jsonc
{ "type": "Ping", "data": 1 }   // -> { "type": "Pong", "data": 1 }
```

The server never pings you. A half-open socket leaves the bot "online" with no listener,
which is worse than being visibly offline.

```bash
python scripts/sloga_ws.py --events InteractionCreate --raw
```

## Step 3 — answer interactions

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

The payload is nested under `interaction` — this trips people up constantly.

```http
POST /interactions/{interaction_id}/respond
X-Bot-Token: ...
{ "token": "<from the event>", "content": "Signs point to yes." }
```

Both credentials are required. Answer **once**, within **15 minutes**. A second attempt is
`InteractionAlreadyResponded`; permissions are re-checked at response time, so a bot
kicked mid-exchange cannot post.

## Step 4 — components and forms

Buttons, dropdowns and modals are covered in `docs/06-interactions.md`. The three things
worth memorising:

- **`custom_id` must be unique across the message** (≤ 64 chars).
- **`edit: true` is the only way to change a message's components.** PATCH cannot.
- **Opening a form consumes the interaction's single response.** It is an alternative to
  replying.

```json
{ "token": "...", "content": "Are you sure?",
  "components": [{ "components": [
    { "type": "Button", "custom_id": "yes", "label": "Yes", "style": "Danger" },
    { "type": "Button", "custom_id": "no",  "label": "No",  "style": "Secondary" } ]}]}
```

## A minimal working bot

`examples/minimal_bot.py` is a complete bot in ~90 lines: it registers one command, holds
the socket with a keepalive, and answers both the command and its button.

```bash
export SLOGA_BOT_TOKEN=...
python examples/minimal_bot.py --register
```

The skeleton it demonstrates:

```python
ws.send_json({"type": "Authenticate", "token": TOKEN})
for event in ws.events(deadline):          # pings for you
    if event.get("type") != "InteractionCreate":
        continue
    interaction = event["interaction"]      # note: nested
    if interaction.get("bot_id") != BOT_ID:
        continue
    if interaction["kind"] == "Command":
        client.post(f"/interactions/{interaction['_id']}/respond",
                    {"token": interaction["token"], "content": "pong"})
```

## Errors you will actually hit

| Error | Cause |
|---|---|
| `BotOffline` | no live socket — connect before testing commands |
| `InteractionExpired` | slower than 15 minutes |
| `InteractionAlreadyResponded` | answered twice, or two workers raced |
| `NotFound` | interaction addressed to a different bot (ids are not probeable) |
| `FailedValidation` | broke a limit — components, options or lengths |
| `IsNotBot` | you sent a session token to an interaction route |

## Design notes

- **Answer fast, then work.** Claim the interaction with a short response or a deferral,
  then do the slow part. The 15-minute window sounds generous until a rate limit lands
  in the middle of it.
- **Guard against replays.** On reconnect, ensure the old socket's handlers cannot fire;
  a revived half-open connection delivers the same interaction twice and the second
  response is rejected.
- **Check `bot_id`.** If you run several bots from one process, filter.
- **Interactions do not work in DMs, saved messages or forum containers.** Do not build a
  DM command surface.
- **Commands need a live socket, not just a registered command.** A bot that registered
  100 commands but is not connected is a bot nobody can use.

## Test loop

```bash
python scripts/sloga.py commands list $BOT                  # is it registered?
python scripts/sloga_ws.py --raw --seconds 10               # is it connected?
python scripts/sloga.py commands available $CHANNEL          # what users can run here
python scripts/verify.py --server $SERVER --channel $CHANNEL # is the API still behaving?
```
