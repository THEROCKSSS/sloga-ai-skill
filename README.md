# Sloga AI Skill

Everything an AI agent — or a person — needs to actually operate
**[Sloga](https://sloga.gg)**: the job-specific skills, the verified API notes, a
dependency-free CLI, and a blueprint that stands up a complete community server.

Sloga is a Discord-alternative chat platform for gaming groups: servers, channels, roles,
voice and video, screen sharing, watch-together, forums, threads, events and an
end-to-end encrypted DM and call path. It has clients for Windows, macOS, Linux, Android
and the browser.

**It has no developer documentation.** `https://sloga.gg/docs` returns 404. This
repository fixes that.

```bash
git clone <this repo> && cd sloga-ai-skill
export SLOGA_BOT_TOKEN=...
python scripts/sloga.py me
```

---

## What is actually in here

| | Count | What |
|---|---|---|
| **Skills** | 11 | one router + ten job skills, each independently loadable |
| **Docs** | 11 | auth, endpoints, permissions, limits, events, interactions, uploads, gotchas, the full route index, the AI HUB guide |
| **Scripts** | 5 | CLI, events listener, template applier, verifier, spec refresher |
| **Routes covered** | 274 | the complete live API surface, regenerated from Sloga's own OpenAPI spec |

### Skills

Load `sloga-ultimate` first — it routes to the rest.

| Skill | The job |
|---|---|
| **`sloga-ultimate`** | the map: which skill, which doc, which script |
| `sloga-server-setup` | stand up a whole server from scratch or from the blueprint |
| `sloga-channels` | create, edit, delete, organise channels and categories |
| `sloga-roles-permissions` | roles, permission bits, ranks, permission debugging |
| `sloga-messaging` | send, edit, reply, react, pin, thread, poll, search |
| `sloga-moderation` | kick, ban, time out, audit log, voice moderation |
| `sloga-bot-building` | commands, buttons, forms, event socket, a working example bot |
| `sloga-community-events` | invites, calendar events, RSVPs, Discover |
| `sloga-voice-calls` | calls, watch-together, screen share, recording, remote control |
| `sloga-media-uploads` | uploads, embeds, emoji, stickers, soundboard, webhooks |

Each `SKILL.md` is self-contained: frontmatter with a trigger description, the route
shapes, the commands, and the traps specific to that job.

### Docs

Start at [`docs/00-overview.md`](docs/00-overview.md). The one people need first is
[`docs/08-gotchas.md`](docs/08-gotchas.md) — it is the list of things that cost an
afternoon each.

### Scripts

All standard library only. No `pip install`, no virtualenv, no Node.

| Script | Purpose |
|---|---|
| `scripts/sloga.py` | 40+ verbs across servers, channels, roles, members, messages, invites, commands, events, emoji and upload — plus `raw` for any of the 274 routes |
| `scripts/sloga_ws.py` | events listener; implements RFC 6455 itself, with the keepalive the server requires |
| `scripts/apply_template.py` | builds a whole server from JSON, idempotently |
| `scripts/verify.py` | proves the documented behaviour against the live API |
| `scripts/refresh_spec.py` | regenerates the endpoint index from the live spec |

```bash
python scripts/sloga.py --help
python scripts/sloga.py servers get <server_id>
python scripts/sloga.py raw GET /servers/<server_id>/audit_log
python scripts/sloga_ws.py --events Message,InteractionCreate --seconds 30
```

---

## Quickstart

**1. Authenticate.** A bot token from Settings → My Bots, or `POST /bots/create`:

```bash
export SLOGA_BOT_TOKEN=...
python scripts/sloga.py me
```

```json
{ "_id": "01M8PPFTZ0X2FN90QX4WS890NF", "username": "HERMES",
  "discriminator": "6742", "bot": { "owner": "01M8PP9..." } }
```

**2. Find your servers.** There is no REST route for this — the list is in the `Ready`
event:

```bash
python scripts/sloga_ws.py --raw --seconds 5
```

**3. Read before writing.**

```bash
python scripts/sloga.py servers get <server_id>       # channels, roles, categories
python scripts/sloga.py servers members <server_id>   # who is here
```

**4. Do the thing.** Pick a skill, or go direct:

```bash
python scripts/sloga.py channels create <server_id> --type Text --name build-log
python scripts/sloga.py messages send <channel_id> --content "hello"
```

---

## The AI HUB template

`template/ai-hub.json` describes a complete, staffed server for people building with AI
agents — six categories, 19 channels including a forum and three voice rooms, five roles
with real permission masks, and seven read-only channels with per-role write overrides.

```bash
python scripts/apply_template.py --server <server_id> --dry-run   # see the plan
python scripts/apply_template.py --server <server_id>             # build it
```

It is idempotent and matches by name + kind, so re-running creates nothing and
`#general` (text) never collides with `General` (voice).

Read [`docs/10-ai-hub-template.md`](docs/10-ai-hub-template.md) for what each channel is
for and how the hub is meant to be operated — that is the part that makes it a community
rather than a folder tree.

> **One caveat, up front:** `POST /servers/create` refuses bots (`IsBot`). Create the
> server as yourself, then let the bot build inside it. Give the bot `ManageChannel`,
> `ManageRole` and `ManagePermissions` first.

---

## Documentation site

Every document in [`docs/`](docs/) renders as a browsable site:

**https://therocksss.github.io/sloga-ai-skill/**

Start with [Build your own bot](https://therocksss.github.io/sloga-ai-skill/11-build-your-own-bot.html) —
the complete guide to creating, running and hosting a bot.

## Planned: Sloga Control Center

A second repository, **`sloga-control-center`**, is planned. Its purpose is to run
**multiple bots** from one installation — several bots in different servers, or several
instances of one bot in a single server — each with **its own plugins**, configured per
server rather than redeployed.

The part that makes it worth building: a plugin can expose a tool to a language model, so
a bot can do things nobody wrote a command for, while inheriting exactly the permissions
of its role and never more.

**Status: planned, not started.** The design record is in
[docs/12-planned-sloga-control-center.md](docs/12-planned-sloga-control-center.md).

## Verified, not assumed

```
$ python scripts/verify.py --server ... --channel ...
[PASS] API root advertises a Revolt-compatible version - revolt 0.13.7, 23 feature flags
[PASS] OpenAPI specification is served - 274 paths, 487 schemas
[PASS] Cloudflare rejects the default urllib User-Agent - custom UA required
[PASS] Bot token authenticates via X-Bot-Token - HERMES#6742
[PASS] Fetch server document - AI HUB: 1 channels, 0 roles
[PASS] Decode the default permission bitfield - @everyone = 9972619416576 (15 permissions)
[PASS] List server members - 2 members
[SKIP] Read the audit log - bot lacks ViewAuditLog
[PASS] Register and remove a slash command - register / list / delete round-trip
[PASS] Permission gate answers MissingPermission, not a generic 403
[PASS] Send, react, reply and delete a message - send / react / reply / fetch round-trip
[PASS] Rate-limit headers are present on responses - bucket=... remaining=18
[PASS] Events socket authenticates and answers Ping - Authenticated -> Ready -> Pong

12 passed, 0 failed, 1 skipped
```

That is the whole contract of this repository: re-run the verifier after a Sloga release
and it tells you whether these notes still hold. A `SKIP` is reported honestly rather than
counted as a pass — the audit-log check needs `ViewAuditLog`, which the test bot lacked.

Write-side checks that need server administration (creating a channel, a role, a category)
are the one gap: they need `ManageChannel`, and the test bot holds only `@everyone`
defaults. The route shapes for those are taken from the backend source and the live
OpenAPI schema; `apply_template.py --dry-run` exercises the planning path end to end.

---

## The API at a glance

| | |
|---|---|
| REST base | `https://app.sloga.gg/api` |
| Events | `wss://app.sloga.gg/ws` |
| Live spec | `https://app.sloga.gg/api/openapi.json` |
| Style | Revolt API v0, server reports `0.13.7` |
| Auth | `X-Bot-Token` or `X-Session-Token` |
| Errors | JSON `{"type": "..."}`; HTML 401 means bad credential |

`api.sloga.gg` does **not** exist. Send a `User-Agent` or Cloudflare answers
`403 error code: 1010`.

Sloga's server is a modified fork of the Revolt/Stoat backend, so Revolt conventions
apply — and Sloga adds a great deal on top (Prot fuel tanks, Cipher funding, MLS-protected
channels, watch-together, remote control, call recording, passkeys, Discord/Stoat/Fluxer
import). All of it is in [`docs/09-api-index.md`](docs/09-api-index.md).

---

## Staying current

Sloga shipped 77 releases between July and November 2026. Documentation rots; these two
commands catch it:

```bash
python scripts/refresh_spec.py --check    # has any route changed?
python scripts/verify.py                  # does documented behaviour still hold?
```

If the spec moved, `python scripts/refresh_spec.py` rewrites the endpoint index from the
live document — never by hand.

---

## Attribution

Not affiliated with Sloga Technologies LLC. Route shapes and behaviour derive from the
publicly published OpenAPI document and the AGPL-3.0
[`sloga-mcp/sloga-backend`](https://github.com/sloga-mcp/sloga-backend) source; prose and
scripts here are original. See [`NOTICE`](NOTICE).

This repository's own content is [MIT licensed](LICENSE).

**Do not commit tokens.** `.env` is git-ignored; credentials come from the environment.
