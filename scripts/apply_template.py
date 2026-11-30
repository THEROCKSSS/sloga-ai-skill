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

from sloga import ApiError, Client, PERMISSIONS, bits  # noqa: E402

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
        self.warnings: list[str] = []

    def note(self, text: str) -> None:
        self.actions.append(text)
        print(("  plan: " if self.dry_run else "  " ) + text)

    def warn(self, text: str) -> None:
        self.warnings.append(text)
        print(f"  WARN: {text}")


def channel_kind(channel: dict) -> str:
    """Normalise a channel object to 'voice' | 'text' | 'forum' | other.

    Channel objects carry `channel_type` in its stored form (`TextChannel`), while the
    create route takes the legacy form (`Text`, `Voice`, `Forum`). Both must collapse to
    the same key or an existing channel is created twice.

    Voice is a *presence* test, not a truthiness test: a voice channel with no
    `max_users` serialises as `"voice": {}`, which is falsy. Testing
    `if channel.get("voice")` classified every voice channel as text and the template
    applier re-created all of them on every run.
    """
    voice = channel.get("voice")
    if voice is not None and not (isinstance(voice, dict) and voice.get("disabled")):
        return "voice"
    raw = (channel.get("channel_type") or channel.get("type") or "text").lower()
    return {"textchannel": "text", "voicechannel": "voice"}.get(raw, raw)


def channel_key(name: str, kind: str) -> str:
    return f"{norm(name)}|{norm(kind)}"


def load_channels(client: Client, server_doc: dict,
                  plan: Plan | None = None) -> dict[str, dict]:
    """Map 'name|kind' -> channel object, so text #general and voice General coexist.

    A channel the caller cannot view (a private channel it is not in) raises
    MissingPermission; skip it rather than crashing the whole run.
    """
    out: dict[str, dict] = {}
    for channel_id in server_doc.get("channels") or []:
        try:
            channel = client.get(f"/channels/{channel_id}")
        except ApiError as exc:
            if plan is not None:
                plan.warn(f"cannot read channel {channel_id} ({exc.body}); skipped")
            continue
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
            try:
                client.put(f"/servers/{server}/permissions/{role_id}",
                           {"permissions": {"allow": allow, "deny": deny}})
                plan.note(f"set {role['name']} permissions a={allow} d={deny}")
            except ApiError as exc:
                plan.warn(f"could not set {role['name']} permissions: {exc.body}")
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
    """Highest first, but never move a role at or above the caller's own rank.

    `PATCH /servers/{id}/roles/ranks` requires the array to contain every role and
    refuses (NotElevated) if any role at or above the caller changes position. So the
    caller's own roles stay pinned at the top and the template order applies below them.
    """
    server_doc = client.get(f"/servers/{server}")
    roles = server_doc.get("roles") or {}
    if isinstance(roles, dict):
        roles = list(roles.values())
    by_id = {r["_id"]: r for r in roles}

    member_rank = None
    me = client.get("/users/@me")
    try:
        member = client.get(f"/servers/{server}/members/{me['_id']}")
        held = [by_id[r] for r in (member.get("roles") or []) if r in by_id]
        if held:
            member_rank = min(r.get("rank") or 0 for r in held)
    except ApiError:
        pass

    locked = sorted((r for r in roles
                     if member_rank is not None and (r.get("rank") or 0) <= member_rank),
                    key=lambda r: r.get("rank") or 0)

    template_order = [role_ids[r["name"]] for r in spec
                      if role_ids.get(r["name"]) not in (None, "NEW")]
    locked_ids = {r["_id"] for r in locked}
    known = locked_ids | set(template_order)
    rest = [r["_id"] for r in sorted(roles, key=lambda r: r.get("rank") or 0)
            if r["_id"] not in known]
    order = [r["_id"] for r in locked] + [i for i in template_order if i not in locked_ids] + rest

    if len(order) != len(roles):
        plan.warn(f"rank order skipped: {len(order)} ids for {len(roles)} roles")
        return
    if plan.dry_run:
        plan.note(f"rank order: {len(order)} roles (pinned {len(locked)})")
        return
    try:
        client.patch(f"/servers/{server}/roles/ranks", {"ranks": order})
        plan.note(f"ranked {len(order)} roles (pinned {len(locked)})")
    except ApiError as exc:
        plan.warn(f"could not set rank order: {exc.body}")


def apply_overrides(client: Client, server: str, spec: dict,
                    channel_ids: dict[str, str], role_ids: dict[str, str],
                    plan: Plan) -> None:
    writers = spec.get("read_only_writers") or []
    readers = spec.get("private_readers") or []
    # Resolve the caller's own roles once; they must survive every deny we write.
    caller_role_ids: list[str] = []
    try:
        me = client.get("/users/@me")
        member = client.get(f"/servers/{server}/members/{me['_id']}")
        caller_role_ids = list(member.get("roles") or [])
    except ApiError:
        plan.warn("could not read own membership; private channels may lock the bot out")
    allow_read = PERMISSIONS["ViewChannel"] | PERMISSIONS["ReadMessageHistory"]
    # Deny SendMessage AND MentionEveryone. Denying both is what makes this write
    # safe for a caller that lacks MentionEveryone: throw_permission_override only
    # demands the bits whose deny state *changes*, so leaving this set alone across
    # runs needs nothing beyond ViewChannel/ReadMessageHistory. Narrowing the deny
    # later would demand the caller hold MentionEveryone (it is being un-denied).
    deny_send = PERMISSIONS["SendMessage"] | PERMISSIONS["MentionEveryone"]

    for category in spec["categories"]:
        for channel in category["channels"]:
            read_only = bool(channel.get("read_only"))
            private = bool(channel.get("private"))
            if not (read_only or private):
                continue
            channel_id = channel_ids[channel_key(channel["name"], channel["type"])]

            grants = set()
            if read_only:
                grants |= set(writers)
            if private:
                grants |= set(readers)

            # Only roles named in the blueprint get a grant. The caller's own role is
            # deliberately excluded: a role cannot write a permission override for a
            # role at its own rank (NotElevated), so attempting it fails the whole
            # channel. Consequence: the automating account loses access to a channel it
            # just locked. Post first, lock second -- see --skip-overrides.
            role_grant_ids = set()
            for role in sorted(grants):
                role_id = role_ids.get(role)
                if role_id and role_id != "NEW":
                    role_grant_ids.add(role_id)

            allow_mask = allow_read if read_only else 0
            deny_mask = deny_send if read_only else 0
            if private:
                deny_mask |= PERMISSIONS["ViewChannel"]

            label = ("private " if private else "") + ("read-only " if read_only else "")
            if plan.dry_run:
                plan.note(f"{label.strip()} #{channel['name']} "
                          f"(+{len(role_grant_ids)} roles)")
                continue
            try:
                # Order matters. Grants first: once a channel denies a bit to
                # @everyone, the caller loses it there and cannot hand it back.
                for role_id in sorted(role_grant_ids):
                    role_allow = allow_read
                    if read_only:
                        role_allow |= PERMISSIONS["SendMessage"]
                    client.put(f"/channels/{channel_id}/permissions/{role_id}",
                               {"permissions": {"allow": role_allow, "deny": 0}})
                client.put(f"/channels/{channel_id}/permissions/default",
                           {"permissions": {"allow": allow_mask, "deny": deny_mask}})
                plan.note(f"{label.strip()} #{channel['name']} "
                          f"(+{len(role_grant_ids)} roles)")
            except ApiError as exc:
                plan.warn(f"could not set #{channel['name']} overrides: {exc.body}")


def apply_branding(client: Client, server: str, spec: dict, template_dir: str,
                   plan: Plan) -> None:
    """Upload the icon and banner named in the blueprint and attach them.

    Uploads go to the deployment's file service (features.autumn.url), not the API host.
    Skipped when the server already has both, so a re-run does not churn file ids.
    """
    branding = spec.get("branding") or {}
    if not branding:
        return
    current = client.get(f"/servers/{server}")
    missing = {field: name for field, name in branding.items()
               if not current.get(field) and name}
    if not missing:
        plan.note("icon and banner already set")
        return

    root = client.get("/")
    media = ((root.get("features") or {}).get("autumn") or {}).get("url")
    if not media:
        plan.warn("no file service advertised; skipped branding")
        return

    body = {}
    for field, filename in missing.items():
        path = os.path.join(template_dir, filename)
        if not os.path.exists(path):
            plan.warn(f"branding file missing: {path}")
            continue
        tag = {"icon": "icons", "banner": "banners"}.get(field, "attachments")
        boundary = f"----slogaaiskill{int(time.time()*1000)}"
        payload = open(path, "rb").read()
        head = (f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                f"Content-Type: application/octet-stream\r\n\r\n").encode()
        tail = f"\r\n--{boundary}--\r\n".encode()
        if plan.dry_run:
            plan.note(f"upload {filename} -> {field}")
            continue
        uploaded = client.call("POST", f"{media.rstrip('/')}/{tag}",
                               raw_body=head + payload + tail,
                               content_type=f"multipart/form-data; boundary={boundary}")
        body[field] = uploaded["id"]
        plan.note(f"uploaded {filename} -> {field}")

    if body and not plan.dry_run:
        client.patch(f"/servers/{server}", body)
        plan.note("attached " + ", ".join(sorted(body)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Apply a server blueprint to Sloga.")
    ap.add_argument("--server", required=True, help="server id to build in")
    ap.add_argument("--template", default=os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "template", "ai-hub.json"))
    ap.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    ap.add_argument("--skip-overrides", action="store_true",
                    help="build channels but leave permission overrides alone "
                         "(use to seed channel content before locking them)")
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
    existing = load_channels(client, server_doc, plan)
    channel_ids = ensure_channels(client, args.server, spec, existing, plan)

    print("\n3. categories")
    apply_categories(client, args.server, spec, channel_ids, plan)

    print("\n4. role order")
    apply_ranks(client, args.server, spec["roles"], role_ids, plan)

    print("\n5. channel overrides")
    if args.skip_overrides:
        print("  skipped (--skip-overrides)")
    else:
        apply_overrides(client, args.server, spec, channel_ids, role_ids, plan)

    print("\n6. branding")
    apply_branding(client, args.server, spec, os.path.dirname(args.template), plan)

    print(f"\n{'planned' if args.dry_run else 'applied'} {len(plan.actions)} actions")
    if plan.warnings:
        print(f"{len(plan.warnings)} warning(s):")
        for warning in plan.warnings:
            print(f"  - {warning}")
    if args.dry_run:
        print("re-run without --dry-run to apply")
    return 0


if __name__ == "__main__":
    sys.exit(main())
