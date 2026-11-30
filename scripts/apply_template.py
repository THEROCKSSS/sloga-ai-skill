#!/usr/bin/env python3
"""apply_template.py - build a fully structured Sloga server from a blueprint.

Sloga has no server-template feature (Discord's template links do not exist here),
and three of the things a well-organised server needs are unusually awkward:

* **categories** are a field on the server document, replaced wholesale
* **role permissions** are a separate route from role creation
* **role order** is a separate route again

This script does all of that in the right order and is idempotent: run it twice and
the second run creates nothing. It matches roles and channels by name, so renaming
something in Sloga and re-running will create a new one rather than edit yours.

    python scripts/apply_template.py --server <id> --dry-run     # show the plan
    python scripts/apply_template.py --server <id>               # apply it

Requires `ManageChannel`, `ManageRole` and `ManagePermissions` on the server. A bot
with only `@everyone` defaults cannot do this - grant it a role first.

Order of operations, and why:

1. roles              - channels reference writers by role name
2. channels           - categories can only reference channels that exist
3. categories         - one PATCH replaces the whole array
4. rank order         - needs every role id
5. channel overrides  - needs every channel id
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sloga import Client, PERMISSIONS, bits  # noqa: E402

CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def ulid() -> str:
    """A ULID: 48-bit millisecond timestamp + 80 bits of randomness, base32."""
    value = (int(time.time() * 1000) << 80) | random.getrandbits(80)
    out = []
    for _ in range(26):
        out.append(CROCKFORD[value & 0x1F])
        value >>= 5
    return "".join(reversed(out))


def norm(name: str) -> str:
    return (name or "").strip().lower()


class Plan:
    def __init__(self, dry_run: bool):
        self.dry_run = dry_run
        self.actions: list[str] = []

    def note(self, text: str) -> None:
        self.actions.append(text)
        print(("  plan: " if self.dry_run else "  " ) + text)


def channel_kind(channel: dict) -> str:
    """Normalise a channel object to 'voice' | 'text' | 'forum' | other.

    Channel objects carry `channel_type` in its stored form (`TextChannel`), while the
    create route takes the legacy form (`Text`, `Voice`, `Forum`). Both must collapse to
    the same key or an existing channel is created twice.
    """
    if channel.get("voice"):
        return "voice"
    raw = (channel.get("channel_type") or channel.get("type") or "text").lower()
    return {"textchannel": "text", "voicechannel": "voice"}.get(raw, raw)


def channel_key(name: str, kind: str) -> str:
    return f"{norm(name)}|{norm(kind)}"


def load_channels(client: Client, server_doc: dict) -> dict[str, dict]:
    """Map 'name|kind' -> channel object, so text #general and voice General coexist."""
    out: dict[str, dict] = {}
    for channel_id in server_doc.get("channels") or []:
        channel = client.get(f"/channels/{channel_id}")
        out[channel_key(channel.get("name", ""), channel_kind(channel))] = channel
    return out


def ensure_roles(client: Client, server: str, spec: list[dict], plan: Plan) -> dict[str, str]:
    server_doc = client.get(f"/servers/{server}")
    existing = {norm(r.get("name")): r for r in (server_doc.get("roles") or {}).values()
                if isinstance(server_doc.get("roles"), dict)}
    if not isinstance(server_doc.get("roles"), dict):
        existing = {norm(r.get("name")): r for r in (server_doc.get("roles") or [])}

    ids: dict[str, str] = {}
    for role in spec:
        key = norm(role["name"])
        if key in existing:
            role_id = existing[key]["_id"]
            plan.note(f"role exists: {role['name']} ({role_id})")
        else:
            if plan.dry_run:
                role_id = "NEW"
                plan.note(f"create role: {role['name']}")
            else:
                body = {"name": role["name"]}
                if role.get("colour"):
                    body["colour"] = role["colour"]
                if role.get("hoist"):
                    body["hoist"] = True
                created = client.post(f"/servers/{server}/roles", body)
                role_id = created["id"] if "id" in created else created["role"]["_id"]
                plan.note(f"created role: {role['name']} ({role_id})")
        ids[role["name"]] = role_id

        allow = bits(",".join(role.get("allow") or []))
        deny = bits(",".join(role.get("deny") or []))
        if plan.dry_run:
            plan.note(f"set {role['name']} permissions a={allow} d={deny}")
        elif allow or deny:
            client.put(f"/servers/{server}/permissions/{role_id}",
                       {"permissions": {"a": allow, "d": deny}})
            plan.note(f"set {role['name']} permissions a={allow} d={deny}")
    return ids


def ensure_channels(client: Client, server: str, spec: dict,
                    existing: dict[str, dict], plan: Plan) -> dict[str, str]:
    ids: dict[str, str] = {}
    for category in spec["categories"]:
        for channel in category["channels"]:
            key = channel_key(channel["name"], channel["type"])
            if key in existing:
                ids[key] = existing[key]["_id"]
                plan.note(f"channel exists: {channel['type']} #{channel['name']}")
                continue
            if plan.dry_run:
                ids[key] = "NEW"
                plan.note(f"create channel: {channel['type']} #{channel['name']}")
                continue
            body = {"type": channel["type"], "name": channel["name"]}
            if channel.get("topic"):
                body["description"] = channel["topic"]
            for flag in ("nsfw", "spoiler", "announcement", "afk"):
                if channel.get(flag):
                    body[flag] = True
            if channel.get("afk_timeout"):
                body["afk_timeout"] = channel["afk_timeout"]
            created = client.post(f"/servers/{server}/channels", body)
            ids[key] = created["_id"]
            plan.note(f"created channel: #{channel['name']} ({created['_id']})")
    return ids


def apply_categories(client: Client, server: str, spec: dict,
                     channel_ids: dict[str, str], plan: Plan) -> None:
    server_doc = client.get(f"/servers/{server}")
    existing = {norm(c.get("title")): c for c in server_doc.get("categories") or []}

    categories = []
    for category in spec["categories"]:
        key = norm(category["title"])
        cat_id = existing[key]["id"] if key in existing else ulid()
        members = [channel_ids[channel_key(ch["name"], ch["type"])] for ch in category["channels"]]
        categories.append({"id": cat_id, "title": category["title"], "channels": members})

    if plan.dry_run:
        for category in categories:
            plan.note(f"categorise {category['title']}: {len(category['channels'])} channels")
        return

    client.patch(f"/servers/{server}", {"categories": categories})
    for category in categories:
        plan.note(f"categorised {category['title']}: {len(category['channels'])} channels")


def apply_ranks(client: Client, server: str, spec: list[dict],
                role_ids: dict[str, str], plan: Plan) -> None:
    """Highest first. Roles not in the template keep their order below."""
    ordered = [role_ids[r["name"]] for r in spec if role_ids.get(r["name"]) not in (None, "NEW")]
    server_doc = client.get(f"/servers/{server}")
    roles = server_doc.get("roles") or {}
    if isinstance(roles, dict):
        roles = list(roles.values())
    known = set(ordered)
    rest = [r["_id"] for r in sorted(roles, key=lambda r: r.get("rank") or 0)
            if r["_id"] not in known]
    order = ordered + rest
    if plan.dry_run:
        plan.note(f"rank order: {len(order)} roles")
        return
    client.patch(f"/servers/{server}/roles/ranks", {"ranks": order})
    plan.note(f"ranked {len(order)} roles")


def apply_overrides(client: Client, server: str, spec: dict,
                    channel_ids: dict[str, str], role_ids: dict[str, str],
                    plan: Plan) -> None:
    writers = spec.get("read_only_writers") or []
    allow_read = PERMISSIONS["ViewChannel"] | PERMISSIONS["ReadMessageHistory"]
    deny_send = PERMISSIONS["SendMessage"] | PERMISSIONS["MentionEveryone"]

    for category in spec["categories"]:
        for channel in category["channels"]:
            if not channel.get("read_only"):
                continue
            channel_id = channel_ids[channel_key(channel["name"], channel["type"])]
            if plan.dry_run:
                plan.note(f"read-only #{channel['name']} (+{', '.join(writers)})")
                continue
            client.put(f"/channels/{channel_id}/permissions/default",
                       {"permissions": {"a": allow_read, "d": deny_send}})
            for writer in writers:
                role_id = role_ids.get(writer)
                if role_id and role_id != "NEW":
                    client.put(f"/channels/{channel_id}/permissions/{role_id}",
                               {"permissions": {"a": PERMISSIONS["SendMessage"],
                                                "d": PERMISSIONS["MentionEveryone"]}})
            plan.note(f"read-only #{channel['name']} (+{', '.join(writers)})")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Apply a server blueprint to Sloga.")
    ap.add_argument("--server", required=True, help="server id to build in")
    ap.add_argument("--template", default=os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "template", "ai-hub.json"))
    ap.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    args = ap.parse_args(argv)

    with open(args.template, encoding="utf-8") as fh:
        spec = json.load(fh)

    client = Client()
    if not client.token:
        raise SystemExit("set SLOGA_BOT_TOKEN or SLOGA_SESSION_TOKEN")

    plan = Plan(args.dry_run)
    print(f"template: {args.template}")
    print(f"server:   {args.server}")
    print("dry run - nothing will be written\n" if args.dry_run else "")

    server_doc = client.get(f"/servers/{args.server}")
    print(f"target is {server_doc.get('name')!r}\n")

    print("1. roles")
    role_ids = ensure_roles(client, args.server, spec["roles"], plan)

    print("\n2. channels")
    existing = load_channels(client, server_doc)
    channel_ids = ensure_channels(client, args.server, spec, existing, plan)

    print("\n3. categories")
    apply_categories(client, args.server, spec, channel_ids, plan)

    print("\n4. role order")
    apply_ranks(client, args.server, spec["roles"], role_ids, plan)

    print("\n5. channel overrides")
    apply_overrides(client, args.server, spec, channel_ids, role_ids, plan)

    print(f"\n{'planned' if args.dry_run else 'applied'} {len(plan.actions)} actions")
    if args.dry_run:
        print("re-run without --dry-run to apply")
    return 0


if __name__ == "__main__":
    sys.exit(main())
