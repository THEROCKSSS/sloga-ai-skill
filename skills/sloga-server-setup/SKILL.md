---
name: sloga-server-setup
description: "Build a complete Sloga server: categories, channels, roles and permissions from scratch or from the AI HUB blueprint."
version: 1.0.0
---

# Stand up a Sloga server

Use when creating a new server structure, restructuring an existing one, or applying the
AI HUB blueprint.

## The constraint that shapes everything

**A bot cannot create a server.** `POST /servers/create` checks `user.bot.is_some()`
first and answers `{"type":"IsBot"}`. Someone with a session token creates the server;
a bot with `ManageChannel` can then build inside it.

So the flow is always:

```
session token  ->  create server  ->  invite the bot  ->  bot token builds the rest
```

## 1. Create the server (session token only)

```bash
export SLOGA_SESSION_TOKEN=...
python scripts/sloga.py servers create "AI HUB" --description "A hub for people building with AI agents"
```

```json
{
  "server": { "_id": "01M8PPNC4ZMR2W79PBN05RB9MP", "name": "AI HUB", "owner": "01M8PP9M...",
              "default_permissions": 9972619416576, "channels": ["01J..."], "roles": {} },
  "channels": [ { "_id": "01J...", "channel_type": "TextChannel", "name": "General" } ]
}
```

A new server arrives with **one text channel and no roles**. `default_permissions`
is `9972619416576`, which decodes to: `ViewChannel`, `ReadMessageHistory`,
`SendMessage`, `InviteOthers`, `SendEmbeds`, `UploadFiles`, `React`, `ChangeNickname`,
`ChangeAvatar`, `Connect`, `Speak`, `Video`, `Listen`, `UseSoundboard`,
`UseWatchTogether` — 15 bits, no management bits at all.

Server creation is rate-limited to **5 per 10 seconds** and may be restricted to an
allowlist on a given deployment (`CantCreateServers`).

## 2. Get the bot in, with rights

Invite the bot to a server you own:

```http
POST /bots/{bot_id}/invite
X-Session-Token: ...
{ "server": "01M8PPNC4ZMR2W79PBN05RB9MP" }
```

A bot that joins gets `@everyone` defaults and nothing else — it cannot create a channel
yet. Give it a role:

```bash
python scripts/sloga.py roles create $SERVER --name "Hub Bot"
python scripts/sloga.py roles perms  $SERVER $ROLE \
  --allow ManageChannel,ManageRole,ManagePermissions,ManageMessages,ViewAuditLog
python scripts/sloga.py members roles $SERVER $BOT_ID --roles $ROLE
```

`PUT /servers/{id}/permissions/{role}`, which `roles perms` calls, requires the caller to
already hold `ManagePermissions` **and** every bit it grants. When the caller is the
server owner this is satisfied; when it is a bot, the bot must already have those bits.
Easiest path: assign an existing admin role to the bot in the client, then let it work.

## 3. Build the structure

### Apply the blueprint

```bash
python scripts/apply_template.py --server $SERVER --dry-run
python scripts/apply_template.py --server $SERVER
```

This creates roles, channels (text/voice/forum), the category array, rank order and
read-only overrides — in that order, because the API forces it. It is idempotent and
matches by name + kind. See `docs/10-ai-hub-template.md`.

### Or build it by hand

```bash
# channels
python scripts/sloga.py channels create $SERVER --type Text  --name welcome --description "Start here"
python scripts/sloga.py channels create $SERVER --type Voice --name "Build Room"
python scripts/sloga.py channels create $SERVER --type Forum --name skill-requests

# categories: ONE call replaces the whole array
python scripts/sloga.py servers edit $SERVER --categories-json '[
  {"id":"01JCAT00000000000000000001","title":"START HERE","channels":["<welcome id>","<rules id>"]},
  {"id":"01JCAT00000000000000000002","title":"VOICE","channels":["<build room id>"]}
]'
```

### Roles, in the right order of operations

```bash
python scripts/sloga.py roles create $SERVER --name Moderator --colour "#38BDF8" --hoist
python scripts/sloga.py roles perms  $SERVER $ROLE \
  --allow KickMembers,TimeoutMembers,ManageMessages,ViewAuditLog
python scripts/sloga.py roles ranks  $SERVER "$ADMIN_ROLE,$MOD_ROLE,$MEMBER_ROLE"
```

Creating a role does **not** set its permissions and does **not** set its position:
`DataCreateRole` accepts `name` plus an ignored `rank`. Both are separate calls.

## 4. Verify

```bash
python scripts/sloga.py servers get $SERVER
python scripts/verify.py --server $SERVER --channel $CHANNEL
```

`servers get` prints a compact view — id, name, owner, default_permissions, channel ids,
category titles and role ids with their allow/deny. Check that every channel you created
appears in exactly one category, and that no category lost members.

## Rules that bite

| Trap | Reality |
|---|---|
| `POST /servers/{id}/channels` with `type: "TextChannel"` | the create route takes `Text` / `Voice` / `Forum`; the stored form is different |
| creating a channel inside a category | there is no category parameter; create the channel, then patch the category array |
| `announcement: true` on a voice channel | silently dropped — only the `Text` arm reads it |
| `afk: true` | needs `ManageServer` as well as `ManageChannel` |
| `rank` on create/edit | accepted, ignored; use `PATCH /servers/{id}/roles/ranks` |
| patching one category | the whole array is replaced |

## Sequence worth remembering

```
session: create server
session: invite bot
owner:   assign admin role to bot
bot:     roles -> channels -> categories -> ranks -> overrides
bot:     verify with servers get
```

Getting this order wrong is the usual reason a "half-built server" exists: channels
created after the category patch stay ungrouped, and roles created after the rank patch
sit at the bottom.
