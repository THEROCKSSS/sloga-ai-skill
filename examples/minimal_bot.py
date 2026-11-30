#!/usr/bin/env python3
"""minimal_bot.py - a complete Sloga bot in one file.

What it demonstrates, in the order a bot needs it:

1. register a slash command with the bot's own token (idempotent)
2. hold the events socket open with the keepalive the server requires
3. answer a command with a message containing buttons
4. answer the button click by rewriting the original message
5. answer a second command with an ephemeral (private) reply

Run it, then use /ping and /secret in any channel the bot can see.

    export SLOGA_BOT_TOKEN=...
    python examples/minimal_bot.py --register

Requires nothing outside the standard library.
"""

from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

from sloga import ApiError, Client  # noqa: E402
from sloga_ws import WebSocket  # noqa: E402

COMMANDS = [
    {
        "name": "ping",
        "description": "Check the bot is alive, with buttons",
        "options": [],
    },
    {
        "name": "secret",
        "description": "Reply privately to whoever ran this",
        "options": [],
    },
]


def register(client: Client, bot_id: str) -> None:
    """Create or update the command list. Safe to run on every boot."""
    existing = {c["name"]: c for c in client.get(f"/bots/{bot_id}/commands")}
    for command in COMMANDS:
        current = existing.get(command["name"])
        if current:
            client.patch(f"/bots/{bot_id}/commands/{current['_id']}",
                         {"description": command["description"],
                          "options": command["options"]})
            print(f"updated /{command['name']}")
        else:
            client.post(f"/bots/{bot_id}/commands", command)
            print(f"registered /{command['name']}")


def respond(client: Client, interaction: dict, payload: dict) -> dict | None:
    """Answer an interaction exactly once."""
    body = {"token": interaction["token"], **payload}
    try:
        return client.post(f"/interactions/{interaction['_id']}/respond", body)
    except ApiError as exc:
        # A duplicate delivery, or a click that raced a rewrite. Not fatal.
        print(f"  respond failed: {exc.status} {exc.body}")
        return None


def handle(client: Client, interaction: dict) -> None:
    kind = interaction.get("kind")

    if kind == "Command":
        name = interaction.get("command_name")
        if name == "ping":
            respond(client, interaction, {
                "content": "pong - and here are some buttons",
                "components": [{
                    "components": [
                        {"type": "Button", "custom_id": "ack", "label": "Acknowledge",
                         "style": "Success"},
                        {"type": "Button", "custom_id": "dismiss", "label": "Dismiss",
                         "style": "Secondary"},
                    ]
                }],
            })
        elif name == "secret":
            # Ephemeral: only the caller sees it, and it is never stored.
            respond(client, interaction, {
                "content": "Only you can see this, and it is not stored.",
                "ephemeral": True,
            })
        return

    if kind == "Component":
        custom_id = interaction.get("custom_id")
        if custom_id == "ack":
            # edit:true rewrites the message the button lives on.
            # An empty components array is the only way to remove buttons.
            respond(client, interaction, {
                "content": "Acknowledged.",
                "components": [],
                "edit": True,
            })
        elif custom_id == "dismiss":
            respond(client, interaction, {
                "content": "Dismissed.",
                "components": [],
                "edit": True,
            })


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="A minimal Sloga bot.")
    ap.add_argument("--register", action="store_true", help="register commands, then exit")
    ap.add_argument("--seconds", type=float, help="stop after N seconds")
    args = ap.parse_args(argv)

    client = Client()
    if not client.token:
        raise SystemExit("set SLOGA_BOT_TOKEN")

    me = client.get("/users/@me")
    bot_id = me["_id"]
    print(f"bot: {me['username']}#{me.get('discriminator')} ({bot_id})")

    if args.register:
        register(client, bot_id)
        return 0

    ws = WebSocket(os.environ.get("SLOGA_WS_URL", "wss://app.sloga.gg/ws"))
    deadline = time.monotonic() + args.seconds if args.seconds else None
    try:
        ws.send_json({"type": "Authenticate", "token": client.token})
        print("listening for interactions (ctrl-c to stop)")
        for event in ws.events(deadline):
            kind = event.get("type")
            if kind == "Ready":
                print(f"ready: {len(event.get('servers') or [])} servers")
                continue
            if kind != "InteractionCreate":
                continue
            interaction = event["interaction"]
            if interaction.get("bot_id") != bot_id:
                continue          # addressed to one of our other bots
            print(f"interaction: {interaction.get('kind')} {interaction.get('command_name') or interaction.get('custom_id')}")
            handle(client, interaction)
    except KeyboardInterrupt:
        pass
    finally:
        ws.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
