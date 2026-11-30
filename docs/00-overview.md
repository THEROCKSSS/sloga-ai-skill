# Sloga: what it is and what this repository documents

## What Sloga is

[Sloga](https://sloga.gg) is a chat platform for gaming groups — servers, channels,
roles, voice and video, screen sharing, watch-together, forums, threads, events and
calendar. It advertises end-to-end encrypted DMs and calls, a 5 GB attachment limit,
and a Discord/Stoat/Fluxer server importer. Clients exist for Windows, macOS, Linux,
Android and the browser.

Its name comes from the Serbian word for unity and concord. The project was called
**Acutest** until July 2026, which is why parts of its own API still answer as
`Acutest API`.

## Why an API guide is needed

Sloga's public site has marketing pages, patch notes and a support section, but no
developer documentation: `https://sloga.gg/docs` returns 404. The developer docs that
do exist are the Docusaurus site checked into
[`sloga-mcp/sloga-backend/docs`](https://github.com/sloga-mcp/sloga-backend/tree/acutest/docs),
which is an unreleased copy of the upstream **Stoat** documentation. It is still
written against `api.stoat.chat` and does not mention Sloga's host at all.

So the usable knowledge is spread across three places:

| Source | What it is good for | Caveat |
|---|---|---|
| `https://app.sloga.gg/api/openapi.json` | the complete, live route and schema list | machine-readable only, no prose |
| `github.com/sloga-mcp/sloga-backend` (Rust) | exact validation rules, permission gates, error names | you have to read Rust |
| the docs site in that same repo | prose for auth, bots, interactions, events | describes the upstream host, not Sloga's |

This repository merges all three into something an AI agent or a developer can act on,
and every non-obvious claim in it was checked against the running server — see
[`scripts/verify.py`](../scripts/verify.py).

## The API lineage, stated once

Sloga's server is a modified fork of the Revolt/Stoat backend. The root endpoint says
so itself:

```console
$ curl -s https://app.sloga.gg/api/ | python -m json.tool | head -3
{
    "revolt": "0.13.7",
    "ws": "wss://app.sloga.gg/ws",
    "app": "https://app.sloga.gg",
```

Practical consequences:

- **Revolt API v0 conventions apply.** `X-Bot-Token` / `X-Session-Token` headers,
  ULID identifiers, `{ "type": "ErrorName" }` error bodies, soft-delete semantics.
- **Stoat libraries mostly work.** `stoat.js` and friends target the same routes; you
  point them at Sloga's base URL.
- **Sloga adds things upstream does not have.** `Prot` fuel tanks, `Cipher` funding,
  MLS-protected channels, watch-together, remote control, call recording, passkeys,
  soft reserves, the Discord/Stoat/Fluxer importers. Those are documented here, not
  in the Stoat docs.
- **Sloga also changes things.** Permission bits beyond upstream's table, categories
  edited through the server document rather than a channel route, and a handful of
  route-specific rules listed in [08-gotchas.md](08-gotchas.md).

## The parts of the platform, mapped to documentation

| Area | Read | Skill |
|---|---|---|
| Tokens, bot vs session auth | [01-authentication.md](01-authentication.md) | `sloga-ultimate` |
| Base URLs, event host, spec | [02-endpoints.md](02-endpoints.md) | `sloga-ultimate` |
| Permission bits and how they resolve | [03-permissions.md](03-permissions.md) | `sloga-roles-permissions` |
| Rate-limit buckets | [04-rate-limits.md](04-rate-limits.md) | any |
| WebSocket event protocol | [05-events.md](05-events.md) | `sloga-bot-building` |
| Slash commands, buttons, forms | [06-interactions.md](06-interactions.md) | `sloga-bot-building` |
| Attachments, emoji, stickers | [07-uploads-and-media.md](07-uploads-and-media.md) | `sloga-media-uploads` |
| Traps that cost time | [08-gotchas.md](08-gotchas.md) | all |
| Every route, by tag | [09-api-index.md](09-api-index.md) | all |

## The shape of the API in numbers

Measured from the live specification on 2026-11-30:

- **274 paths**, **487 schemas**, OpenAPI 3.0.0.
- 41 tags, largest being `User Information` (18), `Voice` (17), `Messaging` (16),
  `Payments` (16), `Passkey` (16), `E2EE` (15) and `Interactions` (15).
- Server version `0.13.7`; build commit `bab05da` (2026-11-27).

## Version and drift

Sloga ships often — 77 releases between July 2026 and November 2026. Treat the live
specification as canonical and this repository as a fast, readable layer on top of it:

```bash
python scripts/refresh_spec.py --check    # is the endpoint index stale?
python scripts/verify.py                  # does documented behaviour still hold?
```
