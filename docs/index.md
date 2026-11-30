---
title: Sloga AI Skill
---

# Sloga AI Skill

Everything an AI agent — or a person — needs to operate [Sloga](https://sloga.gg): the
job-specific skills, the verified API notes, a dependency-free CLI, and a blueprint that
stands up a complete community server.

Sloga publishes no developer documentation — `https://sloga.gg/docs` is a 404 — so this
reverses that from three sources and proves it against the running server.

**Repo:** [github.com/THEROCKSSS/sloga-ai-skill](https://github.com/THEROCKSSS/sloga-ai-skill)

## Start here

- **[Build your own bot](11-build-your-own-bot.md)** — the full guide: create, register
  commands, hold the socket, answer interactions, host it. Read this first if you want to
  run something.
- **[Overview](00-overview.md)** — what Sloga is and why the documentation is scattered
- **[Gotchas](08-gotchas.md)** — the list of things that cost an afternoon each
- **[AI HUB template](10-ai-hub-template.md)** — a complete community server, built

## Reference

| Document | Question it answers |
|---|---|
| [Authentication](01-authentication.md) | which header, and bot or session? |
| [Endpoints](02-endpoints.md) | what hosts exist, what do the conventions mean? |
| [Permissions](03-permissions.md) | what bit is `ManageMessages`, why is my permission denied? |
| [Rate limits](04-rate-limits.md) | I got a 429 |
| [Events](05-events.md) | event names, keepalive, `Bulk` envelopes |
| [Interactions](06-interactions.md) | commands, buttons, forms, autocomplete |
| [Uploads and media](07-uploads-and-media.md) | files, emoji, stickers, soundboard, webhooks |
| [Endpoint index](09-api-index.md) | is route X real? (all 274) |
| [Planned: Control Center](12-planned-sloga-control-center.md) | what is coming next |

## The scripts

Standard library only — no install step:

| Script | Purpose |
|---|---|
| `scripts/sloga.py` | 40+ verbs, plus `raw` for any of the 274 routes |
| `scripts/sloga_ws.py` | events listener; implements RFC 6455 itself |
| `scripts/apply_template.py` | builds a whole server from JSON, idempotently |
| `scripts/import_emojis.py` / `install_media.py` | emoji, stickers, sounds, role icons |
| `scripts/verify.py` | proves the documented behaviour against the live API |
| `scripts/refresh_spec.py` | regenerates the endpoint index from the live spec |

```bash
git clone https://github.com/THEROCKSSS/sloga-ai-skill
cd sloga-ai-skill
export SLOGA_BOT_TOKEN=...
python scripts/sloga.py me
```

## Quick facts

| | |
|---|---|
| REST | `https://app.sloga.gg/api` (trailing slash for the root document) |
| Events | `wss://app.sloga.gg/ws` |
| Live spec | `https://app.sloga.gg/api/openapi.json` — 274 paths, 487 schemas |
| Auth | `X-Bot-Token` or `X-Session-Token` |
| Required | an explicit `User-Agent`, or Cloudflare answers 403 |

`api.sloga.gg` does not exist. Bots cannot create servers. There is no
`GET /users/@me/servers` — a bot's server list arrives in the `Ready` event.
