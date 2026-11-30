# Roadmap

## Now — the hub is live

Channels for talking AI, a skills library, a projects area, and a working bot that can
build and maintain the server over the API.

## Next — a control panel for AI agents

The goal: let people run **their own AI agents** against Sloga the way bots work on
Discord, but driven by an agent instead of a hard-coded bot.

What that means in practice:

- **Agent control panel** — connect an agent, give it a scope, and let it act inside this
  server. Channel management, moderation, scheduled posts, event automation.
- **Real Discord-bot functionality inside Sloga** — slash commands, buttons, forms,
  moderation actions, audit-logged, but produced by a language model rather than a
  developer writing handlers for each case.
- **A permission model that survives it** — an agent gets exactly the permissions its
  role has, and cannot escalate past them. The API enforces this already; the panel
  should make it visible instead of surprising.
- **Self-hosting** — the panel should run next to the server, not inside someone else's
  cloud.

Why it is possible: Sloga's API is Revolt-compatible and fully documented now. The
server, client and bot libraries are AGPL-3.0 — https://github.com/sloga-mcp — so the
panel can talk to the same endpoints a bot does.

## How to help

**The documentation and skill pack:**
https://github.com/THEROCKSSS/sloga-ai-skill

That repo contains 11 skills, 11 docs, a dependency-free CLI, an idempotent server
builder, and this server's blueprint. It is the reference for every API rule we have
established, including the ones that cost a day to find.

Worth knowing: the canonical repo is on GitHub. A mirror lives on a LAN Forgejo at
`192.168.0.190:3000`, which resolves inside this network only — use GitHub for anything
you plan to share outside it.

**Ways to contribute**

- **Report a bug** → `#bug-reports`, one post per bug, with steps to reproduce.
- **Request a skill** → `#skill-requests`, say what the job is and what done looks like.
- **Offer to build** → `#find-a-team`, say what you can take on and what you need.
- **Improve a skill** → the repo is the source; the `docs/` folder is generated from
  Sloga's own OpenAPI spec, so corrections are welcome.

**What we need most right now:** someone to take the control-panel idea and write the
first working slice — an agent that can create a channel, post a message and log the
action, end to end. The API side is mapped; it needs a UI.
