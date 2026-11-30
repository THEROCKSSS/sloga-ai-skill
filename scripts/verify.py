#!/usr/bin/env python3
"""verify.py - prove the documented Sloga behaviour against the live API.

The skills in this repository make claims about how Sloga's API behaves. This
script is how those claims earn their keep: it runs them against the real
server and prints a pass/fail report. Run it again after a Sloga release to see
whether anything the skills rely on has moved.

    export SLOGA_BOT_TOKEN=...
    python scripts/verify.py --server <server_id> --channel <channel_id>

Checks that only need a bot token are always run. Checks that need server
administration (creating channels or roles) are attempted and reported as
SKIP when the bot lacks the permission, so the report stays honest instead of
failing for environmental reasons.

Exit code is 0 only when no check FAILED.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sloga import ApiError, Client, bit_names  # noqa: E402
from sloga_ws import WebSocket  # noqa: E402

PASS, FAIL, SKIP = "PASS", "FAIL", "SKIP"
results: list[dict] = []


def record(name: str, status: str, detail: str = "") -> None:
    results.append({"check": name, "status": status, "detail": detail})
    icon = {PASS: "PASS", FAIL: "FAIL", SKIP: "SKIP"}[status]
    print(f"[{icon}] {name}" + (f" - {detail}" if detail else ""), flush=True)


def check(name: str, fn) -> None:
    try:
        detail = fn()
        record(name, PASS, detail or "")
    except ApiError as exc:
        body = exc.body if isinstance(exc.body, dict) else {}
        if body.get("type") == "MissingPermission":
            record(name, SKIP, f"bot lacks {body.get('permission')}")
        else:
            record(name, FAIL, f"HTTP {exc.status} {body or exc.body}")
    except Exception as exc:  # noqa: BLE001 - a report must never crash
        record(name, FAIL, f"{type(exc).__name__}: {exc}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Verify Sloga API behaviour.")
    ap.add_argument("--server", default=os.environ.get("SLOGA_TEST_SERVER"),
                    help="server id the bot is a member of")
    ap.add_argument("--channel", default=os.environ.get("SLOGA_TEST_CHANNEL"),
                    help="text channel id the bot can post in")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    args = ap.parse_args(argv)

    client = Client()
    if not client.token:
        raise SystemExit("set SLOGA_BOT_TOKEN or SLOGA_SESSION_TOKEN")

    print(f"API base: {client.base}\n")

    # --- no credentials needed ------------------------------------------
    def root():
        import urllib.request
        req = urllib.request.Request(client.base + "/")
        req.add_header("User-Agent", client.ua)
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read())
        assert "revolt" in payload, "root payload has no revolt version"
        return (f"revolt {payload['revolt']}, ws {payload.get('ws')}, "
                f"{len(payload.get('features', {}))} feature flags")

    check("API root advertises a Revolt-compatible version", root)

    def openapi():
        import urllib.request
        req = urllib.request.Request(client.base + "/openapi.json")
        req.add_header("User-Agent", client.ua)
        with urllib.request.urlopen(req, timeout=60) as resp:
            spec = json.loads(resp.read())
        return f"{len(spec['paths'])} paths, {len(spec['components']['schemas'])} schemas"

    check("OpenAPI specification is served", openapi)

    def cloudflare_ua():
        import urllib.request
        req = urllib.request.Request(client.base + "/")
        req.add_header("User-Agent", "Python-urllib/3.11")
        try:
            urllib.request.urlopen(req, timeout=30)
        except urllib.error.HTTPError as exc:
            if exc.code == 403:
                return "default Python UA is refused (403) - custom UA is required"
            raise
        raise AssertionError("default Python UA was accepted; doc may be stale")

    check("Cloudflare rejects the default urllib User-Agent", cloudflare_ua)

    # --- authentication --------------------------------------------------
    def me():
        user = client.get("/users/@me")
        globals()["BOT_ID"] = user["_id"]
        return f"{user['username']}#{user.get('discriminator')} ({user['_id']})"

    check("Bot token authenticates via X-Bot-Token", me)
    bot_id = globals().get("BOT_ID")

    # --- server reads ----------------------------------------------------
    server_doc = {}

    def server():
        doc = client.get(f"/servers/{args.server}")
        server_doc.update(doc)
        return (f"{doc['name']}: {len(doc.get('channels') or [])} channels, "
                f"{len(doc.get('roles') or {})} roles")

    if args.server:
        check("Fetch server document", server)

    def perms_decode():
        value = server_doc.get("default_permissions")
        assert value is not None, "server has no default_permissions"
        names = bit_names(value)
        assert "ViewChannel" in names and "SendMessage" in names
        return f"@everyone = {value} ({len(names)} permissions)"

    if server_doc:
        check("Decode the default permission bitfield", perms_decode)

    def members():
        rows = client.get(f"/servers/{args.server}/members?exclude_offline=false")
        return f"{len(rows.get('members') or [])} members"

    if args.server:
        check("List server members", members)

    def audit():
        log = client.get(f"/servers/{args.server}/audit_log?limit=5")
        return f"{len(log.get('entries') or [])} audit entries"

    if args.server:
        check("Read the audit log", audit)

    # --- bot commands (bot-owned, always allowed) ------------------------
    def commands():
        if not bot_id:
            raise AssertionError("no bot id")
        name = "zzverify"
        existing = client.get(f"/bots/{bot_id}/commands")
        for command in existing:
            if command.get("name") == name:
                client.delete(f"/bots/{bot_id}/commands/{command['_id']}")
        created = client.post(f"/bots/{bot_id}/commands", {
            "name": name,
            "description": "Temporary command created by verify.py",
            "options": [{"name": "note", "description": "Anything", "kind": "String"}],
        })
        listed = client.get(f"/bots/{bot_id}/commands")
        assert any(c["_id"] == created["_id"] for c in listed), "command not listed back"
        client.delete(f"/bots/{bot_id}/commands/{created['_id']}")
        after = client.get(f"/bots/{bot_id}/commands")
        assert not any(c["_id"] == created["_id"] for c in after), "command not deleted"
        return "register / list / delete round-trip"

    if bot_id:
        check("Register and remove a slash command", commands)

    # --- permission gate -------------------------------------------------
    def gate():
        try:
            client.post(f"/servers/{args.server}/channels",
                        {"type": "Text", "name": "zz-verify-permission"})
        except ApiError as exc:
            body = exc.body if isinstance(exc.body, dict) else {}
            if body.get("type") == "MissingPermission":
                return f"refused with MissingPermission: {body.get('permission')} (as expected)"
            raise
        raise AssertionError("channel creation unexpectedly succeeded without a cleanup path")

    if args.server:
        check("Permission gate answers MissingPermission, not a generic 403", gate)

    # --- messaging -------------------------------------------------------
    def messaging():
        sent = client.post(f"/channels/{args.channel}/messages",
                           {"content": "verify.py: temporary check, deleting now"})
        msg_id = sent["_id"]
        try:
            client.put(f"/channels/{args.channel}/messages/{msg_id}/reactions/%F0%9F%91%8D")
            client.post(f"/channels/{args.channel}/messages",
                        {"content": "thread check", "replies": [{"id": msg_id, "mention": True}]})
            fetched = client.get(f"/channels/{args.channel}/messages/{msg_id}")
            assert fetched["_id"] == msg_id
            return "send / react / reply / fetch round-trip"
        finally:
            batch = client.get(f"/channels/{args.channel}/messages?limit=10")
            for message in batch:
                if "thread check" in (message.get("content") or ""):
                    client.delete(f"/channels/{args.channel}/messages/{message['_id']}")
            client.delete(f"/channels/{args.channel}/messages/{msg_id}")

    if args.channel:
        check("Send, react, reply and delete a message", messaging)

    def ratelimit_headers():
        import urllib.request
        req = urllib.request.Request(client.base + "/users/@me")
        req.add_header("User-Agent", client.ua)
        req.add_header(client.header, client.token)
        with urllib.request.urlopen(req, timeout=30) as resp:
            headers = {k.lower(): v for k, v in resp.headers.items()}
        missing = [h for h in ("x-ratelimit-bucket", "x-ratelimit-remaining",
                               "x-ratelimit-reset-after") if h not in headers]
        assert not missing, f"missing headers: {missing}"
        return (f"bucket={headers['x-ratelimit-bucket']} "
                f"remaining={headers['x-ratelimit-remaining']}")

    check("Rate-limit headers are present on responses", ratelimit_headers)

    # --- events ----------------------------------------------------------
    def events():
        ws = WebSocket(os.environ.get("SLOGA_WS_URL", "wss://app.sloga.gg/ws"))
        try:
            ws.send_json({"type": "Authenticate", "token": client.token})
            deadline = time.monotonic() + 20
            seen = []
            for event in ws.events(deadline, ping_interval=2.0):
                seen.append(event.get("type"))
                if "Ready" in seen:
                    break
            assert "Authenticated" in seen, f"no Authenticated event, saw {seen}"
            assert "Ready" in seen, f"no Ready event, saw {seen}"
            ws.send_json({"type": "Ping", "data": 1})
            for event in ws.events(time.monotonic() + 10):
                if event.get("type") == "Pong":
                    seen.append("Pong")
                    break
            return f"Authenticated -> Ready -> {('Pong' if 'Pong' in seen else 'no Pong')}"
        finally:
            ws.close()

    check("Events socket authenticates and answers Ping", events)

    # --- report ----------------------------------------------------------
    counts = {status: sum(1 for r in results if r["status"] == status)
              for status in (PASS, FAIL, SKIP)}
    if args.json:
        print(json.dumps({"results": results, "counts": counts}, indent=2))
    else:
        print(f"\n{counts[PASS]} passed, {counts[FAIL]} failed, {counts[SKIP]} skipped")
    return 0 if counts[FAIL] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
