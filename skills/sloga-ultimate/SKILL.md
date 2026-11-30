---
name: sloga-ultimate
description: "Entry point for every Sloga task. Routes to the job-specific skill, the verified docs and the bundled CLI. Load this first."
version: 1.0.0
---

# The Ultimate Sloga Skill

Sloga is a Discord-alternative chat platform for gaming groups, built on the
Revolt/Stoat backend lineage. This skill is the **map**: it tells you which skill to
load for the job, which document explains the detail, and which script does the work.

Load this first. Then load exactly one job skill (two at most) — they are written to be
read independently.

## The 30-second orientation

| Fact | Value |
|---|---|
| API base | `https://app.sloga.gg/api` |
| Events socket | `wss://app.sloga.gg/ws` |
| API style | Revolt API v0 (`"revolt": "0.13.7"`) |
| Auth headers | `X-Bot-Token` / `X-Session-Token` |
| Live spec | `https://app.sloga.gg/api/openapi.json` — 274 paths, 487 schemas |
| Required header | an explicit `User-Agent`, or Cloudflare answers 403 code 1010 |
| CLI | `scripts/sloga.py` (stdlib only) |

Three facts that break naive attempts immediately:

1. **`api.sloga.gg` does not exist.** Everything is on the web app's host.
2. **Bots cannot create servers** (`IsBot`). Only a session token can.
3. **There is no "list my servers" route.** The list arrives in the `Ready` event.

## Which skill for which job

| The job | Skill | Primary route |
|---|---|---|
| Stand up a server with categories, channels, roles | `sloga-server-setup` | `POST /servers/{id}/channels`, `PATCH /servers/{id}` |
| Build the AI HUB layout from a blueprint | `sloga-server-setup` | `scripts/apply_template.py` |
| Create, rename, reorder or delete channels and categories | `sloga-channels` | `/servers/{id}/channels`, `PATCH /servers/{id}` |
| Create roles, grant permissions, reorder ranks | `sloga-roles-permissions` | `PUT /servers/{id}/permissions/{role}` |
| Send, edit, pin, reply, thread, poll, search messages | `sloga-messaging` | `/channels/{id}/messages` |
| Kick, ban, time out, read the audit log, handle reports | `sloga-moderation` | `/servers/{id}/bans`, `/servers/{id}/audit_log` |
| Build a bot: commands, buttons, forms, events | `sloga-bot-building` | `/bots/{id}/commands`, `/interactions/{id}/respond` |
| Schedule events, invite people, list on Discover | `sloga-community-events` | `/events/server/{id}`, `/channels/{id}/invites` |
| Voice calls, watch-together, screen share, recording | `sloga-voice-calls` | `/channels/{id}/join_call` |
| Upload files, embeds, emoji, stickers, soundboard, webhooks | `sloga-media-uploads` | `POST /attachments` |

## Which document for which question

| Question | Document |
|---|---|
| What is Sloga, and why is documentation scattered? | `docs/00-overview.md` |
| Which header, and bot or session? | `docs/01-authentication.md` |
| What hosts exist, what do the conventions mean? | `docs/02-endpoints.md` |
| What bit is `ManageMessages`, and why is my permission denied? | `docs/03-permissions.md` |
| I got a 429 | `docs/04-rate-limits.md` |
| Event names, keepalive, `Bulk` envelopes | `docs/05-events.md` |
| Commands, components, modals, autocomplete | `docs/06-interactions.md` |
| Uploading, the 20 MB rule, emoji and webhooks | `docs/07-uploads-and-media.md` |
| Something "should" work and does not | `docs/08-gotchas.md` |
| Is route X real? | `docs/09-api-index.md` (all 274) |
| Building the AI HUB community server | `docs/10-ai-hub-template.md` |

## The bundled scripts

All of them are dependency-free and read credentials from the environment.

| Script | What it does |
|---|---|
| `scripts/sloga.py` | 40+ verbs across servers, channels, roles, members, messages, invites, commands, events, emoji, upload; plus `raw` for any route |
| `scripts/sloga_ws.py` | events listener; implements the WebSocket protocol itself |
| `scripts/apply_template.py` | builds a whole server from `template/ai-hub.json`, idempotently |
| `scripts/verify.py` | proves the documented behaviour against the live API |
| `scripts/refresh_spec.py` | regenerates the endpoint index from the live OpenAPI spec |

```bash
export SLOGA_BOT_TOKEN=...
python scripts/sloga.py me
python scripts/sloga.py --compact servers get $SERVER
python scripts/sloga.py raw GET /servers/$SERVER/audit_log
python scripts/sloga_ws.py --events Message,InteractionCreate --seconds 30
```

If a verb is missing, use `raw` — it covers all 274 routes:

```bash
python scripts/sloga.py raw POST /channels/$CHANNEL/messages '{"content":"hi"}'
```

## Rules that apply to every Sloga task

- **Send a `User-Agent`.** Without one, Cloudflare returns `403 error code: 1010`.
- **Treat a JSON `{"type": ...}` body as an API answer** and an HTML 401 page as a
  credential problem. They mean different things.
- **`MissingPermission` names the missing bit** — read it instead of guessing.
- **`NotElevated` means rank**, not permission. Smaller rank is higher.
- **Never mutate with an id you did not read back.** Read the server, pick the id, act.
- **Attach a reason** to moderation and structure changes (`--reason`, sent as
  `X-Audit-Log-Reason`, percent-encoded, ≤ 512 chars).
- **Categories are replaced wholesale.** Any edit to one category resends the entire
  array — read first, or you will drop categories you did not know about.
- **Respect the buckets.** `POST /channels/{id}/messages` is 10 per 10 s per channel.

## Minimum viable flow

```bash
export SLOGA_BOT_TOKEN=...

python scripts/sloga.py me                                  # who am I
python scripts/sloga_ws.py --raw --seconds 5                # which servers am I in
python scripts/sloga.py servers get <server_id>             # channels, roles, categories
python scripts/sloga.py servers members <server_id>         # who is here
```

Then branch into the job skill. When something behaves differently from this
repository, run `python scripts/verify.py` — if it still passes, the difference is your
usage; if it fails, Sloga changed and `docs/` needs updating.
