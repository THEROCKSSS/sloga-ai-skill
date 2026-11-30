# Sloga AI Skill — Handoff Document

## Session

- **Session date:** 2026-11-30 (UTC 21:42 at time of writing)
- **Agent:** Familiar (Hermes profile `familiar`)
- **Prior sessions:** none — this project was created in this session
- **Repo:** https://github.com/THEROCKSSS/sloga-ai-skill (canonical, public)
- **Mirror:** http://192.168.0.190:3000/familiar/sloga-ai-skill (LAN Forgejo, `familiar` account)
- **Docs site:** https://therocksss.github.io/sloga-ai-skill/ (GitHub Pages, built)
- **Live server:** AI HUB on Sloga, id `01M8PPNC4ZMR2W79PBN05RB9MP`

## Current state

**Clean and in sync.** The last commit before this document was
`4ee5ede docs: bot guide, control-center plan, and a rendered Pages site`; this handoff was
added in its own commit (`4310f8d`, or later — check `git log -1`). 8 commits, 76 tracked
files at that point, `git status --porcelain` empty.

Everything below was verified against `4ee5ede` and the live server at that moment. Re-check
the commit hashes before trusting them: they move, this paragraph does not.

Both remotes carry that exact commit:

| Remote | Commit | Verified by |
|---|---|---|
| `github` | `4ee5ede` | `git rev-list --left-right --count github/main...HEAD` → `0 0` |
| `proxmox` (Forgejo) | `4ee5ede` | Forgejo API `/commits?limit=1` |

The local `proxmox/main` tracking ref does not exist — pushes have been done by URL rather
than through the named remote — so the Forgejo commit was confirmed through its API, not
git. `git fetch proxmox` times out (>180 s); do not bother with it.

GitHub Pages status is `built`. Verified by fetching both
`/` (200, correct title, links the bot guide) and `/11-build-your-own-bot.html`
(200, 30 KB, renders).

The AI HUB server is fully structured and populated. The one unfinished area is **role
permissions** — see the gap.

## What was done (this session)

**Repository**

- 11 skills (1 router + 10 job skills), 12 docs, 12 scripts, an AI HUB blueprint,
  brand assets, reaction stickers and soundboard sounds, and a content set for the hub's
  informational channels.
- `docs/09-api-index.md` is **generated** from the live OpenAPI spec by
  `scripts/refresh_spec.py` — 274 paths, 487 schemas. Never hand-edit it.
- `scripts/verify.py` runs the documented behaviour against the live API:
  **12 passed, 0 failed, 1 skipped** (the audit-log check skips because the test bot lacks
  `ViewAuditLog`).
- Docs site published from `docs/` with `_config.yml` (minima, dark skin).

**AI HUB server — built and populated**

- 24 live channels in 7 categories; 3 orphan channels remain (see gap).
- 127 emoji: 34 CC BY 4.0 utility icons by FableEV, plus 93 from seven emoji.gg packs the
  user supplied. Extracted pack images live in `.packs/` and are **git-ignored**; only the
  tooling is committed.
- 7 reaction stickers and 8 soundboard sounds, all generated in code (no third-party art).
- 6 role icons set from the FableEV set; 5 pronoun roles created with pack icons.
- 6 read-only channels and 3 private staff channels, correctly overridden.
- Informational content posted and later link-updated: `#welcome`, `#rules`, `#roadmap`,
  `#skill-library`, `#how-to-use`, `#projects`, `#find-a-team`, `#staff-chat`.

**API facts discovered and recorded in `docs/08-gotchas.md`** (each cost real time):

- Permission **writes** take `{permissions:{allow,deny}}`; reads return `{a,d}`. The wrong
  shape is a `422` with an HTML body.
- Stickers, sounds, emoji and role icons all use the uploaded file id as the **path id**,
  with tags `stickers` / `soundboard` / `emojis` / `icons`. A wrong tag surfaces as
  `NotFound` on the create, not the upload.
- **A role cannot write an override for a role at its own rank** (`NotElevated`), so an
  automation account cannot grant itself. Consequence: it cannot both lock a channel and
  keep access. Post content first, then lock (`--skip-overrides` → `post_content.py` →
  apply).
- Uploads go to `features.autumn.url` (`https://app.sloga.gg/media`), not the API base.

## What's NOT done (the gap)

1. **Admin, Moderator and Bots have no permission bits.** Measured state:
   `Admin=1 bit`, `Moderator=0`, `Bots=0`. The bot holds only 5 manage bits, and
   `throw_permission_override` refuses to grant bits the caller does not hold. **Needs the
   server owner** (or a broader BOT role).
2. **Three orphan staff channels** duplicated under the STAFF category by a rebuild. They
   are invisible to the bot, so it cannot delete them. Ids:
   - `01M8Q20V649T9JPXTYR59Q306E` (staff-chat)
   - `01M8Q20VGAQV2ZZ3SHZJA11FEY` (mod-log)
   - `01M8Q20VSK0JTMVSXQ7G1XSYKV` (reports)

   Server channel count is 27 = 24 live + these 3.
3. **The bot is blind to the STAFF category.** It locked itself out when it applied the
   private override, and cannot re-grant. `mod-log` therefore receives no automated entries.
   Owner-side fix: grant **BOT → View Channel** on the STAFF category.
4. **BOT role has no icon** — a role cannot edit itself (`NotElevated`). Cosmetic.
5. **GitHub wiki not created.** `hasWikiEnabled` is true, but GitHub does not create the
   wiki repo until a first page is made through the web UI; there is no API for it. Pages
   covers the need. After one manual page, the wiki can be pushed from the same markdown.
6. **`AGENTS.md` is absent.** The write was blocked as a protected agent-instruction file
   and deliberately not routed around.

## How to resume

```bash
# 1. the repo
git clone https://github.com/THEROCKSSS/sloga-ai-skill
cd sloga-ai-skill

# 2. credentials (see next section) — then sanity check
python scripts/sloga.py me                    # identity of the bot token
python scripts/sloga_ws.py --raw --seconds 5  # which servers it can see

# 3. is the API still what the docs claim?
python scripts/refresh_spec.py --check        # endpoint index stale?
python scripts/verify.py --server 01M8PPNC4ZMR2W79PBN05RB9MP \
                         --channel <a text channel id>

# 4. server state
python scripts/sloga.py servers get 01M8PPNC4ZMR2W79PBN05RB9MP
python scripts/sloga.py servers members 01M8PPNC4ZMR2W79PBN05RB9MP

# 5. rebuild or reconcile the hub (idempotent)
python scripts/apply_template.py --server <id> --dry-run
python scripts/apply_template.py --server <id>
```

The Python is standard library only. Python 3.9+; this machine runs 3.11.

## Credentials / config

**This repository is public. No secret values are recorded here — names only.**

| Name | Where it lives | Purpose |
|---|---|---|
| `SLOGA_BOT_TOKEN` | Hermes profile `.env` at `%LOCALAPPDATA%\hermes\profiles\familiar\.env` | bot `HERMES` on Sloga |
| `SLOGA_SESSION_TOKEN` | not stored | only needed to create servers (`IsBot` otherwise) |
| `SLOGA_API_BASE` | same `.env` | `https://app.sloga.gg/api` |
| `SLOGA_WS_URL` | same `.env` | `wss://app.sloga.gg/ws` |
| `FORGEJO_TOKEN` | same `.env` | LAN Forgejo mirror pushes |

Never commit any of these. `.env` and `.packs/` are git-ignored.

## Known issues / blockers

- **Forgejo git-over-HTTP is ~10× slower than its API.** Measured: `/api/v1/version` 1.1 s,
  `git /info/refs` **12.1 s**. Pushes therefore time out at default settings. Workaround
  that succeeded:
  ```bash
  git -c http.postBuffer=52428800 -c http.lowSpeedLimit=0 -c http.lowSpeedTime=600 \
    push "http://familiar:$FORGEJO_TOKEN@192.168.0.190:3000/familiar/sloga-ai-skill.git" main:main
  ```
  Expect several minutes. Do not `git fetch proxmox` — it exceeds 180 s. Verify the mirror
  through the Forgejo API instead.
- **Cloudflare rejects script-looking User-Agents** with `403 error code: 1010`. Every
  request needs an explicit `User-Agent`.
- **A stale client screenshot shows an empty server.** The desktop app renders its cached
  channel list until refreshed; always confirm through the API before believing a change
  did not land.
- **Sloga publishes no terms page.** `sloga.gg/terms` 404s and the deployment's
  `legal_links` are empty strings. `#rules` says this explicitly rather than inventing one.

## Parked decisions

1. **Pronoun/role shape.** A clarify offering five options (five pronoun roles / one
   Pronouns role / staff-tier roles / a Socials role) **timed out unanswered**. The
   recommended option was taken: five pronoun roles — He/Him, She/Her, They/Them, He/They,
   She/They — each with its pack emoji as the role icon. Already applied. If the intended
   shape was different, say so and it can be reworked; nothing depends on it.

To change it:
```bash
python scripts/sloga.py roles list 01M8PPNC4ZMR2W79PBN05RB9MP
python scripts/sloga.py roles delete <server> <role_id>
```

2. **Wiki vs Pages.** Github wiki needs one manual page before it can be pushed. Recommend
   keeping Pages as the documentation surface unless a real wiki is wanted.

## Build order (for a rebuild from scratch)

1. **Server** — create it as a human (`POST /servers/create` refuses bots).
2. **Invite the bot**, then **assign it a role** with `ManageChannel`, `ManageRole`,
   `ManagePermissions`. Without this everything below is `MissingPermission`.
3. **Roles** — create, then set permissions (separate route), then ranks (separate route).
4. **Channels** — create before categories reference them.
5. **Categories** — one `PATCH /servers/{id}` replaces the whole array.
6. **Content** — post into read-only channels *before* locking them.
7. **Overrides** — grant role allows first, then the `@everyone` deny.
8. **Branding, emoji, stickers, sounds, role icons** — last; they need nothing structural.

Any other order leaves channels ungrouped, roles ranked wrong, or the bot locked out of
its own channels.
