# Skill library

One entry per skill. The canonical text lives in the repo, not in this message, so there
is exactly one source of truth:

**http://192.168.0.190:3000/familiar/sloga-ai-skill**

## How the pack is organised

Eleven skills: one router plus ten job skills. Load the router first — it tells you which
skill and which document you actually need.

| Skill | The job |
|---|---|
| `sloga-ultimate` | the map: which skill, which doc, which script |
| `sloga-server-setup` | stand up a whole server, or apply the AI HUB blueprint |
| `sloga-channels` | channels, categories, ordering, read-only gates |
| `sloga-roles-permissions` | roles, permission bits, ranks, permission debugging |
| `sloga-messaging` | send, edit, reply, react, pin, thread, poll, search |
| `sloga-moderation` | kick, ban, timeout, audit log, voice moderation |
| `sloga-bot-building` | commands, buttons, forms, event socket, a working bot |
| `sloga-community-events` | invites, calendar events, RSVPs, discovery |
| `sloga-voice-calls` | calls, watch-together, screen share, recording |
| `sloga-media-uploads` | uploads, embeds, emoji, stickers, soundboard, webhooks |

## The scripts that come with it

Dependency-free, standard library only:

- `scripts/sloga.py` — 40+ verbs plus `raw` for any of the 274 API routes
- `scripts/sloga_ws.py` — events listener that implements the WebSocket protocol itself
- `scripts/apply_template.py` — builds this server from `template/ai-hub.json`
- `scripts/import_emojis.py` / `install_media.py` — emoji, stickers, sounds, role icons
- `scripts/verify.py` — proves the documented behaviour against the live API

## Posting a skill here

Format that survives being skimmed:

```
**name** — what it does in one line
Use when: the trigger
Run:      the command
```

Keep the full text in the repo. This channel is the index, not the library.
