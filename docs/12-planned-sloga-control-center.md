# Planned: Sloga Control Center

> **Status: planned, not started.** No code exists yet. This page records what it is for
> so the design does not have to be rediscovered later, and so anyone who wants to help
> knows what they would be joining.

A separate repository — **`sloga-control-center`** — planned for the future. It is a
control plane for bots on Sloga, and it is the natural next step after this skill pack:
this repo establishes what the API can do, that one makes it something you operate
rather than write.

## The idea

Today a Sloga bot is a process you write and host. That is fine for one bot on one server.
It falls apart when you want:

- **several bots**, each with a different job;
- **one bot present in many servers**, behaving differently in each;
- **the same bot joined to one server more than once in effect** — one instance per
  community, with its own settings;
- **agents rather than scripts** — a language model deciding what to do, not a switch
  statement.

Sloga Control Center is the thing that runs all of that.

## Main features

**Multiple bots, isolated.**
Run several bots from one installation. Each gets its own token, its own identity, its own
event socket, and its own scope. A moderation bot in three servers and a music bot in one
should not need three deployments.

**One bot, many servers — configured per server.**
The same bot instance can serve many servers with different settings: different command
sets, different channels, different thresholds. Per-server configuration is the default,
not an afterthought.

**Plugins.**
A bot's behaviour is composed of plugins rather than a monolith. Each plugin declares what
it needs — permissions, event types, configuration — and the runtime only enables it where
that is satisfied. Turning a feature on for one server means enabling one plugin for one
guild, not redeploying.

**Agent-driven.**
The reason this is worth building: a plugin can be a tool an LLM calls, so a bot can do
things nobody wrote a command for. The permission system already constrains what it can
reach — an agent inherits exactly its role's bits, and cannot escalate past them.

**Visible permissions.**
The API already refuses what a token cannot do. The control center's job is to make that
legible *before* an agent tries: show what each bot can do in each server, and what it
would need to do more.

**Self-hosted.**
Runs next to the server, not in someone else's cloud. Same shape as this repo: no
dependency on a hosted service.

## Why it is feasible

- The API is Revolt-compatible and now **fully documented** — see
  [the endpoint index](09-api-index.md), 274 routes.
- Bots authenticate with a token and hold one WebSocket. Multi-tenancy is a matter of
  holding several sockets and routing events by `bot_id` and server.
- The server, client and bot libraries are AGPL-3.0 at
  [github.com/sloga-mcp](https://github.com/sloga-mcp), so behaviour can be verified rather
  than guessed.
- The permission model is enforced server-side, so a control plane cannot accidentally
  grant more than it holds.

## What it is not

- Not a Discord bot host. It talks to Sloga's API.
- Not a fork of the Sloga server.
- Not a requirement for running a bot — a single bot is still one file, as in
  [Build your own bot](11-build-your-own-bot.md).

## How to help

The first useful slice is small: **an agent that creates a channel, posts a message, and
records the action, end to end**, with the permission check visible in a UI. The API side
is fully mapped in this repository; what is missing is the panel.

If you want to take that on, open an issue on
[the repo](https://github.com/THEROCKSSS/sloga-ai-skill) or post in `#find-a-team` on the
hub.

## Related reading

- [Build your own bot](11-build-your-own-bot.md) — the single-bot baseline
- [Interactions](06-interactions.md) — what a bot actually receives
- [Permissions](03-permissions.md) — the constraint the control center must surface
- [Gotchas](08-gotchas.md) — the failure modes any runtime will meet
