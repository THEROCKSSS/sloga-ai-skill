# The AI HUB template

A staffed, ready-to-join server for people building with AI agents: a skill library, a
place to ask for skills, build logs, tooling notes and voice rooms. The blueprint lives
in [`template/ai-hub.json`](../template/ai-hub.json); the applier is
[`scripts/apply_template.py`](../scripts/apply_template.py).

## What it builds

```
START HERE      #welcome  #rules  #announcements  #roadmap  #introductions
SKILLS          #skill-library  #how-to-use  #skill-requests (forum)
TALK AI         #general  #models-and-tools  #prompting  #ai-news
PROJECTS        #projects  #find-a-team  #build-log  #bug-reports (forum)  #showcase
STAFF           #staff-chat  #mod-log  #reports        (private)
OFF TOPIC       #off-topic
VOICE           Lounge  Co-working  AFK
```

Five of those channels are read-only for members — `#welcome`, `#rules`,
`#announcements`, `#skill-library`, `#how-to-use` — writable by Admin, Moderator and
Contributor. `#AFK` is designated as the server's AFK channel with a 5-minute idle
timeout.

The shape is deliberate: **TALK AI is where the server lives.** Four channels for
conversation, one for news. SKILLS is the library, BUILD is where work is shown, and
only one channel is off-topic — a hub that opens with twenty channels reads as abandoned,
and one that opens with `#general` reads as alive.

## Applying it

```bash
export SLOGA_BOT_TOKEN=...
python scripts/apply_template.py --server <server_id> --dry-run   # show the plan
python scripts/apply_template.py --server <server_id>             # write it
```

**It needs `ManageChannel`, `ManageRole` and `ManagePermissions`.** A bot with only
`@everyone` defaults is refused — grant the bot a role first (see *Giving the bot
rights* below). `--dry-run` needs nothing but read access, so you can always see what
would happen.

The script is idempotent and matches by **name + kind**, so:

- re-running creates nothing and changes nothing;
- `#general` (text) and `General` (voice) are different channels and both survive;
- renaming a channel in Sloga and re-running creates a second one — rename it in the
  template instead.

It works in five ordered steps, because the API forces the order: roles, then channels,
then one `PATCH /servers/{id}` that replaces the whole categories array, then the role
rank order, then per-channel permission overrides.

## Roles

| Role | Gets | Why |
|---|---|---|
| **Admin** | every manage bit + moderation + voice moderation | staff |
| **Moderator** | `KickMembers`, `TimeoutMembers`, `ManageNicknames`, `ViewAuditLog`, `ManageMessages`, `MuteMembers`, `DeafenMembers`, `MoveMembers` | moderates, cannot restructure the server |
| **Contributor** | `InviteOthers`, `UploadFiles`, `SendEmbeds`, `React` | trusted people who can invite and post in read-only channels |
| **Member** | `React`, `UploadFiles`, `SendEmbeds` | the normal state |
| **Bots** | `SendEmbeds`, `UploadFiles`, `React`, `ManageMessages` | automation; can curate, cannot administer |

Rank order is Admin → Moderator → Builder → Member → Bots, highest first. Remember the
inversion: **smaller rank is higher**, and a role can only act on roles ranked below it.

## Giving the bot rights

A bot added to a server gets `@everyone` defaults and nothing else, which is why
`POST /servers/{id}/channels` answers `MissingPermission` on a fresh bot. To let it
build and maintain the hub:

1. Server Settings → Roles → create or pick a role, e.g. **Hub Bot**
2. Grant `ManageChannel`, `ManageRole`, `ManagePermissions`, `ManageMessages`,
   `ViewAuditLog`
3. Assign that role to the bot's member entry

Or headless, with a session token:

```bash
python scripts/sloga.py roles create $SERVER --name "Hub Bot"
python scripts/sloga.py roles perms  $SERVER $ROLE --allow \
  ManageChannel,ManageRole,ManagePermissions,ManageMessages,ViewAuditLog
python scripts/sloga.py members roles $SERVER $BOT_ID --roles $ROLE
```

## How the hub is meant to be used

The point of the structure is that each channel has exactly one job, and each job has a
skill and a script behind it.

### `#skill-library` — one message per skill

Post the skill's name, its one-line trigger, and the command that runs it. Keep the
canonical text in the skill file, not in the message, so there is one source of truth.
Format that survives being skimmed:

```text
**forgejo-access** — create and comment on Forgejo issues
Use when: tracking work on the local Forgejo
Run:      python scripts/sloga.py ...
```

### `#how-to-use` — worked examples, not reference

Reference material lives in `docs/`. This channel is for "I wanted X, here is the three
commands that did it". Every post should be copy-pasteable and should have been run.

### `#skill-requests` — a forum, one post per request

A forum channel gives each request its own thread, tags and auto-archive, and keeps the
list sorted instead of burying older asks. Ask for: the job to be done, the trigger
phrase, what "done" looks like.

### `#scripts` and `#apis` — the toolchain

`#scripts` holds drop-in CLIs and gists; `#apis` holds endpoint notes and quirks — the
kind of thing in [`docs/08-gotchas.md`](08-gotchas.md), where the cost of rediscovery is
an afternoon. Both are read-only so the library does not fill with chatter.

### `#build-log` — the memory of the project

Short, dated entries: what was attempted, what broke, what it cost. This is the channel
that makes the hub useful six months later. Prefer one message per session over one
message per thought.

### Voice

`Build Room` for pairing; `General` for hanging out; `AFK` is where idle members land
after five minutes, so a quiet call does not look attended.

## Day-2 operations

Everything below uses this repository's CLI, so it works from a script as well as a
terminal.

**Invite someone** — a channel invite, server-scoped:

```bash
python scripts/sloga.py invites create $CHANNEL
# {"code": "bpaxjJRN", ...}  -> https://app.sloga.gg/invite/bpaxjJRN
```

**Moderate** — always attach a reason; it lands in the audit log:

```bash
python scripts/sloga.py members timeout $SERVER $USER 2026-12-01T00:00:00Z \
  --reason "spamming #general"
python scripts/sloga.py members kick $SERVER $USER --reason "ban evasion"
python scripts/sloga.py members ban  $SERVER $USER --reason "ban evasion"
python scripts/sloga.py servers audit $SERVER --limit 50
```

**Run an event** — raid night, build jam, office hours. Note the field names and units:
`title`, `start`/`end` as **epoch milliseconds**, and an IANA `timezone`:

```bash
python scripts/sloga.py events create $SERVER '{
  "title": "Build jam",
  "description": "Bring something half-finished",
  "start": 1796497200000,
  "end":   1796508000000,
  "timezone": "America/Denver",
  "channel": "'$VOICE_CHANNEL'"
}'
```

**List the server publicly** so people can find it:

```bash
python scripts/sloga.py servers edit $SERVER --discoverable true
```

Discovery is gated: `discovery_requested` is the owner's ask, `discoverable` is the
approval. Both are needed before it appears in `GET /discover/servers`.

**Keep it tidy over time:**

```bash
python scripts/sloga.py servers get $SERVER          # channels, roles, categories
python scripts/sloga.py servers members $SERVER      # who is here
python scripts/refresh_spec.py --check               # has the API moved?
python scripts/verify.py --server $SERVER --channel $CHANNEL
```

## Adapting the template

The blueprint is plain JSON — copy it, rename it, edit it:

```json
{
  "roles":     [ { "name": "...", "colour": "#RRGGBB", "hoist": true, "allow": ["..."] } ],
  "categories":[ { "title": "...", "channels": [
                   { "name": "...", "type": "Text", "topic": "...",
                     "read_only": true, "announcement": false, "nsfw": false }
                 ] } ],
  "read_only_writers": ["Admin", "Moderator", "Builder"]
}
```

`type` is one of `Text`, `Voice`, `Forum`. `read_only` denies `SendMessage` to
`@everyone` on that channel and re-allows it for each role named in
`read_only_writers`. Anything omitted is simply not created — the applier never deletes.

## What the template cannot do

- **It cannot create the server.** `POST /servers/create` refuses bots with `IsBot`.
  Create the server as yourself, then apply the template to it.
- **It cannot move existing channels between categories destructively.** Categories are
  replaced wholesale, so a channel left out of the blueprint ends up ungrouped, not
  deleted.
- **It cannot set `@everyone` defaults.** Those are `PUT /servers/{id}/permissions/default`
  and are deliberately left alone so the template composes with whatever the server
  already grants.
