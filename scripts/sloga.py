#!/usr/bin/env python3
"""sloga.py - a dependency-free CLI for the Sloga API.

Sloga (https://sloga.gg) is a Discord-alternative chat platform built on the
Revolt/Stoat backend lineage. Its public REST API speaks Revolt API v0
(server reports "revolt": "0.13.7").

This CLI exists so an AI agent (or a human) can operate a Sloga account or bot
without writing raw HTTP by hand, and so every documented operation in
``skills/`` has a runnable command behind it.

Authentication
--------------
Set ONE of these environment variables:

    SLOGA_BOT_TOKEN      bot token, sent as ``X-Bot-Token``
    SLOGA_SESSION_TOKEN  user session token, sent as ``X-Session-Token``

Optional:

    SLOGA_API_BASE       default ``https://app.sloga.gg/api``
    SLOGA_USER_AGENT     default ``sloga-ai-skill/1.0``

The User-Agent matters: the API sits behind Cloudflare and returns
``403 error code: 1010`` to clients that send Python's default urllib agent.

Usage
-----
    sloga.py me
    sloga.py servers get <server_id>
    sloga.py channels create <server_id> --type Text --name general
    sloga.py roles perms <server_id> <role_id> --allow ManageChannel,SendMessage
    sloga.py messages send <channel_id> --content "hello"
    sloga.py raw GET /servers/<id>            # any of the 274 documented routes

Every command prints JSON. Add ``--compact`` for one-line output.

Exit codes: 0 ok, 1 API error, 2 usage/config error.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_API_BASE = "https://app.sloga.gg/api"
DEFAULT_USER_AGENT = "sloga-ai-skill/1.0"
MAX_RETRIES = 4

# ---------------------------------------------------------------------------
# Permissions (authoritative: crates/core/permissions/src/models/channel.rs)
# ---------------------------------------------------------------------------

PERMISSIONS: dict[str, int] = {
    # generic
    "ManageChannel": 1 << 0,
    "ManageServer": 1 << 1,
    "ManagePermissions": 1 << 2,
    "ManageRole": 1 << 3,
    "ManageCustomisation": 1 << 4,
    # members
    "KickMembers": 1 << 6,
    "BanMembers": 1 << 7,
    "TimeoutMembers": 1 << 8,
    "AssignRoles": 1 << 9,
    "ChangeNickname": 1 << 10,
    "ManageNicknames": 1 << 11,
    "ChangeAvatar": 1 << 12,
    "RemoveAvatars": 1 << 13,
    "ViewAuditLog": 1 << 14,
    # channel
    "ViewChannel": 1 << 20,
    "ReadMessageHistory": 1 << 21,
    "SendMessage": 1 << 22,
    "ManageMessages": 1 << 23,
    "ManageWebhooks": 1 << 24,
    "InviteOthers": 1 << 25,
    "SendEmbeds": 1 << 26,
    "UploadFiles": 1 << 27,
    "Masquerade": 1 << 28,
    "React": 1 << 29,
    # voice
    "Connect": 1 << 30,
    "Speak": 1 << 31,
    "Video": 1 << 32,
    "MuteMembers": 1 << 33,
    "DeafenMembers": 1 << 34,
    "MoveMembers": 1 << 35,
    "Listen": 1 << 36,
    "MentionEveryone": 1 << 37,
    "MentionRoles": 1 << 38,
    "BypassSlowmode": 1 << 39,
    "UseSoundboard": 1 << 40,
    "UseRemoteControl": 1 << 41,
    "RecordCall": 1 << 42,
    "UseWatchTogether": 1 << 43,
}

#: Everything a normal @everyone member gets on a freshly created server.
DEFAULT_PERMISSIONS = 9972619416576


def bits(names: str | None) -> int:
    """Turn ``"SendMessage,React"`` into an integer bitfield."""
    if not names:
        return 0
    total = 0
    for raw in names.replace(" ", "").split(","):
        if not raw:
            continue
        if raw.isdigit():
            total |= int(raw)
            continue
        try:
            total |= PERMISSIONS[raw]
        except KeyError:
            raise SystemExit(
                f"unknown permission {raw!r}\n"
                f"known: {', '.join(sorted(PERMISSIONS))}"
            )
    return total


def bit_names(value: int) -> list[str]:
    return sorted(name for name, bit in PERMISSIONS.items() if value & bit)


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------


class ApiError(Exception):
    def __init__(self, status: int, body):
        self.status = status
        self.body = body
        super().__init__(f"HTTP {status}: {body}")


class Client:
    def __init__(self, base: str | None = None, token: str | None = None,
                 kind: str | None = None):
        base = (base or os.environ.get("SLOGA_API_BASE") or DEFAULT_API_BASE).rstrip("/")
        self.base = base
        self.ua = os.environ.get("SLOGA_USER_AGENT", DEFAULT_USER_AGENT)

        if token is None:
            bot = os.environ.get("SLOGA_BOT_TOKEN")
            session = os.environ.get("SLOGA_SESSION_TOKEN")
            if bot:
                token, kind = bot, "bot"
            elif session:
                token, kind = session, "session"
        self.token = token
        self.kind = kind or "bot"
        self.header = "X-Bot-Token" if self.kind == "bot" else "X-Session-Token"

    # -- internals ---------------------------------------------------------

    def _request(self, method: str, path: str, body=None, headers=None,
                 raw_body: bytes | None = None, content_type: str | None = None):
        url = path if path.startswith("http") else self.base + path
        data = raw_body
        if body is not None and data is None:
            data = json.dumps(body).encode("utf-8")

        req = urllib.request.Request(url, data=data, method=method.upper())
        req.add_header("User-Agent", self.ua)
        req.add_header("Accept", "application/json")
        if self.token:
            req.add_header(self.header, self.token)
        if data is not None:
            req.add_header("Content-Type", content_type or "application/json")
        for key, value in (headers or {}).items():
            if value is not None:
                req.add_header(key, value)

        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, resp.headers, resp.read()

    def call(self, method: str, path: str, body=None, headers=None,
             raw_body: bytes | None = None, content_type: str | None = None,
             retries: int = MAX_RETRIES):
        """Perform a request, honouring ``X-RateLimit-Reset-After`` on 429."""
        attempt = 0
        while True:
            attempt += 1
            try:
                status, resp_headers, payload = self._request(
                    method, path, body, headers, raw_body, content_type)
            except urllib.error.HTTPError as exc:
                detail = exc.headers.get("X-RateLimit-Reset-After") if exc.headers else None
                raw = exc.read()
                if exc.code == 429 and attempt <= retries:
                    wait = (float(detail) / 1000.0) if detail else 1.0 * attempt
                    time.sleep(wait + 0.05)
                    continue
                raise ApiError(exc.code, _decode(raw)) from None

            if status == 429 and attempt <= retries:
                wait = float(resp_headers.get("X-RateLimit-Reset-After", 1000)) / 1000.0
                time.sleep(wait + 0.05)
                continue
            return _decode(payload)

    # -- convenience -------------------------------------------------------

    def get(self, path, **kw):
        return self.call("GET", path, **kw)

    def post(self, path, body=None, **kw):
        return self.call("POST", path, body=body, **kw)

    def put(self, path, body=None, **kw):
        return self.call("PUT", path, body=body, **kw)

    def patch(self, path, body=None, **kw):
        return self.call("PATCH", path, body=body, **kw)

    def delete(self, path, body=None, **kw):
        return self.call("DELETE", path, body=body, **kw)


def _decode(raw: bytes):
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return raw.decode("utf-8", "replace")


def reason_header(reason: str | None) -> dict:
    """``X-Audit-Log-Reason`` is percent-encoded and capped at 512 chars."""
    if not reason:
        return {}
    if len(reason) > 512:
        raise SystemExit("audit log reason must be 512 characters or fewer")
    return {"X-Audit-Log-Reason": urllib.parse.quote(reason, safe="")}


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------


def emit(value, compact: bool = False) -> None:
    print(json.dumps(value, indent=None if compact else 2, ensure_ascii=False,
                     sort_keys=False, separators=(",", ":") if compact else None))


def summarize_server(server: dict) -> dict:
    roles = server.get("roles") or {}
    if isinstance(roles, dict):
        roles = list(roles.values())
    return {
        "id": server.get("_id"),
        "name": server.get("name"),
        "owner": server.get("owner"),
        "default_permissions": server.get("default_permissions"),
        "channels": server.get("channels") or [],
        "categories": [{"id": c["id"], "title": c["title"]} for c in server.get("categories") or []],
        "roles": [{"id": r["_id"], "name": r.get("name"), "rank": r.get("rank"),
                   "allow": (r.get("permissions") or {}).get("a"),
                   "deny": (r.get("permissions") or {}).get("d")}
                  for r in roles],
    }


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def _base_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="sloga.py",
        description="Operate the Sloga API from the shell.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    ap.add_argument("--api-base", help="override SLOGA_API_BASE")
    ap.add_argument("--compact", action="store_true", help="one-line JSON output")
    sub = ap.add_subparsers(dest="command", required=True)

    # me ---------------------------------------------------------------
    sub.add_parser("me", help="show the authenticated account or bot")

    # raw --------------------------------------------------------------
    p = sub.add_parser("raw", help="call any documented route directly")
    p.add_argument("method")
    p.add_argument("path")
    p.add_argument("body", nargs="?", help="JSON body")
    p.add_argument("--reason", help="X-Audit-Log-Reason")

    # servers ----------------------------------------------------------
    s = sub.add_parser("servers", help="server operations")
    ss = s.add_subparsers(dest="action", required=True)
    ss.add_parser("get")
    ss.add_parser("create")
    ss.add_parser("edit")
    ss.add_parser("delete")
    ss.add_parser("members")
    ss.add_parser("roles")
    ss.add_parser("invites")
    ss.add_parser("bans")
    ss.add_parser("audit")

    # channels ---------------------------------------------------------
    c = sub.add_parser("channels", help="channel operations")
    cs = c.add_subparsers(dest="action", required=True)
    cs.add_parser("get")
    cs.add_parser("create")
    cs.add_parser("edit")
    cs.add_parser("delete")
    cs.add_parser("messages")
    cs.add_parser("members")

    # roles ------------------------------------------------------------
    r = sub.add_parser("roles", help="role and permission operations")
    rs = r.add_subparsers(dest="action", required=True)
    rs.add_parser("list")
    rs.add_parser("get")
    rs.add_parser("create")
    rs.add_parser("edit")
    rs.add_parser("delete")
    rs.add_parser("perms")
    rs.add_parser("ranks")

    # members ----------------------------------------------------------
    m = sub.add_parser("members", help="member moderation")
    ms = m.add_subparsers(dest="action", required=True)
    ms.add_parser("get")
    ms.add_parser("kick")
    ms.add_parser("ban")
    ms.add_parser("unban")
    ms.add_parser("timeout")
    ms.add_parser("nick")
    ms.add_parser("roles")

    # messages ---------------------------------------------------------
    g = sub.add_parser("messages", help="message operations")
    gs = g.add_subparsers(dest="action", required=True)
    gs.add_parser("send")
    gs.add_parser("list")
    gs.add_parser("get")
    gs.add_parser("edit")
    gs.add_parser("delete")
    gs.add_parser("react")
    gs.add_parser("pin")
    gs.add_parser("unpin")
    gs.add_parser("search")

    # invites ----------------------------------------------------------
    i = sub.add_parser("invites", help="invite operations")
    ins = i.add_subparsers(dest="action", required=True)
    ins.add_parser("create")
    ins.add_parser("get")
    ins.add_parser("delete")

    # commands ---------------------------------------------------------
    b = sub.add_parser("commands", help="bot slash-command registration")
    bs = b.add_subparsers(dest="action", required=True)
    bs.add_parser("list")
    bs.add_parser("create")
    bs.add_parser("delete")
    bs.add_parser("available")

    # events -----------------------------------------------------------
    e = sub.add_parser("events", help="calendar events")
    es = e.add_subparsers(dest="action", required=True)
    es.add_parser("upcoming")
    es.add_parser("list")
    es.add_parser("create")
    es.add_parser("delete")

    # emoji ------------------------------------------------------------
    em = sub.add_parser("emoji", help="server emoji")
    ems = em.add_subparsers(dest="action", required=True)
    ems.add_parser("list")
    ems.add_parser("delete")

    # upload -----------------------------------------------------------
    u = sub.add_parser("upload", help="upload a file to Autumn (the CDN)")
    u.add_argument("file")
    u.add_argument("--tag", default="attachments")

    # perms ------------------------------------------------------------
    p = sub.add_parser("perms", help="decode or encode a permission bitfield")
    p.add_argument("value", help="integer bitfield, or 'default'")

    return ap


def make_client(args) -> Client:
    client = Client(base=args.api_base)
    if not client.token:
        raise SystemExit(
            "no credentials: set SLOGA_BOT_TOKEN or SLOGA_SESSION_TOKEN "
            "(see docs/01-authentication.md)")
    return client


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # Accept --compact anywhere on the command line.
    compact = False
    if "--compact" in argv:
        argv = [a for a in argv if a != "--compact"]
        compact = True
    args = build_parser().parse_args(argv)
    compact = compact or getattr(args, "compact", False)

    if args.command == "perms":
        value = DEFAULT_PERMISSIONS if args.value == "default" else int(args.value, 0)
        emit({"value": value, "granted": bit_names(value),
              "count": len(bit_names(value))}, compact)
        return 0

    client = make_client(args)
    out = dispatch(client, args)
    emit(out, compact)
    return 0


def dispatch(client: Client, args):
    cmd, action = args.command, getattr(args, "action", None)

    if cmd == "me":
        return client.get("/users/@me")

    if cmd == "raw":
        body = json.loads(args.body) if args.body else None
        return client.call(args.method, args.path, body=body,
                           headers=reason_header(args.reason))

    # ---- servers -----------------------------------------------------
    if cmd == "servers":
        if action == "get":
            return summarize_server(client.get(f"/servers/{args.server}"))
        if action == "create":
            return client.post("/servers/create",
                               {"name": args.name, "description": args.description})
        if action == "edit":
            body = {}
            for field in ("name", "description", "icon", "banner", "owner"):
                value = getattr(args, field, None)
                if value is not None:
                    body[field] = value
            if args.remove:
                body["remove"] = args.remove.split(",")
            if args.categories_json:
                body["categories"] = json.loads(args.categories_json)
            if args.discoverable is not None:
                body["discoverable"] = args.discoverable
            return client.patch(f"/servers/{args.server}", body,
                                headers=reason_header(args.reason))
        if action == "delete":
            return client.delete(f"/servers/{args.server}",
                                 headers=reason_header(args.reason))
        if action == "members":
            return client.get(f"/servers/{args.server}/members?exclude_offline=false")
        if action == "roles":
            server = client.get(f"/servers/{args.server}")
            return server.get("roles")
        if action == "invites":
            return client.get(f"/servers/{args.server}/invites")
        if action == "bans":
            return client.get(f"/servers/{args.server}/bans")
        if action == "audit":
            query = []
            if args.type:
                query.append(f"type={args.type}")
            if args.limit:
                query.append(f"limit={args.limit}")
            suffix = "?" + "&".join(query) if query else ""
            return client.get(f"/servers/{args.server}/audit_log{suffix}")

    # ---- channels ----------------------------------------------------
    if cmd == "channels":
        if action == "get":
            return client.get(f"/channels/{args.channel}")
        if action == "create":
            body = {"type": args.type, "name": args.name}
            if args.description is not None:
                body["description"] = args.description
            if args.nsfw:
                body["nsfw"] = True
            if args.spoiler:
                body["spoiler"] = True
            if args.announcement:
                body["announcement"] = True
            return client.post(f"/servers/{args.server}/channels", body,
                               headers=reason_header(args.reason))
        if action == "edit":
            body = {}
            for field in ("name", "description", "owner", "icon"):
                value = getattr(args, field, None)
                if value is not None:
                    body[field] = value
            if args.nsfw is not None:
                body["nsfw"] = args.nsfw
            if args.spoiler is not None:
                body["spoiler"] = args.spoiler
            if args.remove:
                body["remove"] = args.remove.split(",")
            return client.patch(f"/channels/{args.channel}", body,
                                headers=reason_header(args.reason))
        if action == "delete":
            return client.delete(f"/channels/{args.channel}",
                                 headers=reason_header(args.reason))
        if action == "messages":
            return client.get(f"/channels/{args.channel}/messages?limit={args.limit}")
        if action == "members":
            return client.get(f"/channels/{args.channel}/members")

    # ---- roles -------------------------------------------------------
    if cmd == "roles":
        if action == "list":
            return client.get(f"/servers/{args.server}").get("roles")
        if action == "get":
            return client.get(f"/servers/{args.server}/roles/{args.role}")
        if action == "create":
            body = {"name": args.name}
            if args.colour:
                body["colour"] = args.colour
            if args.hoist:
                body["hoist"] = True
            return client.post(f"/servers/{args.server}/roles", body,
                               headers=reason_header(args.reason))
        if action == "edit":
            body = {}
            if args.name is not None:
                body["name"] = args.name
            if args.colour is not None:
                body["colour"] = args.colour
            if args.hoist is not None:
                body["hoist"] = args.hoist
            if args.remove:
                body["remove"] = args.remove.split(",")
            return client.patch(f"/servers/{args.server}/roles/{args.role}", body,
                                headers=reason_header(args.reason))
        if action == "delete":
            return client.delete(f"/servers/{args.server}/roles/{args.role}",
                                 headers=reason_header(args.reason))
        if action == "perms":
            allow = bits(args.allow)
            deny = bits(args.deny)
            if args.admin:
                allow = PERMISSIONS["ManageChannel"] | PERMISSIONS["ManageServer"] | \
                        PERMISSIONS["ManagePermissions"] | PERMISSIONS["ManageRole"]
            # The wire type for WRITING is Override {allow, deny}; reading a role
            # back gives OverrideField {a, d}. Sending {a, d} here is a 422.
            body = {"permissions": {"allow": allow, "deny": deny}}
            return client.put(f"/servers/{args.server}/permissions/{args.role}", body,
                              headers=reason_header(args.reason))
        if action == "ranks":
            return client.patch(f"/servers/{args.server}/roles/ranks",
                                {"ranks": args.order.split(",")})

    # ---- members -----------------------------------------------------
    if cmd == "members":
        mid = args.member
        if action == "get":
            return client.get(f"/servers/{args.server}/members/{mid}")
        if action == "kick":
            return client.delete(f"/servers/{args.server}/members/{mid}",
                                 headers=reason_header(args.reason))
        if action == "ban":
            return client.put(f"/servers/{args.server}/bans/{mid}", {},
                              headers=reason_header(args.reason))
        if action == "unban":
            return client.delete(f"/servers/{args.server}/bans/{mid}")
        if action == "timeout":
            return client.patch(f"/servers/{args.server}/members/{mid}",
                                {"timeout": args.until},
                                headers=reason_header(args.reason))
        if action == "nick":
            return client.patch(f"/servers/{args.server}/members/{mid}",
                                {"nickname": args.nickname},
                                headers=reason_header(args.reason))
        if action == "roles":
            return client.patch(f"/servers/{args.server}/members/{mid}",
                                {"roles": args.roles.split(",") if args.roles else []},
                                headers=reason_header(args.reason))

    # ---- messages ----------------------------------------------------
    if cmd == "messages":
        ch = args.channel
        if action == "send":
            body = {}
            if args.content is not None:
                body["content"] = args.content
            if args.embed:
                body["embeds"] = [json.loads(args.embed)]
            if args.reply:
                body["replies"] = [{"id": args.reply, "mention": args.mention}]
            if args.attachments:
                body["attachments"] = args.attachments.split(",")
            return client.post(f"/channels/{ch}/messages", body)
        if action == "list":
            return client.get(f"/channels/{ch}/messages?limit={args.limit}")
        if action == "get":
            return client.get(f"/channels/{ch}/messages/{args.message}")
        if action == "edit":
            return client.patch(f"/channels/{ch}/messages/{args.message}",
                                {"content": args.content})
        if action == "delete":
            return client.delete(f"/channels/{ch}/messages/{args.message}")
        if action == "react":
            emoji = urllib.parse.quote(args.emoji, safe="")
            return client.put(f"/channels/{ch}/messages/{args.message}/reactions/{emoji}")
        if action == "pin":
            return client.post(f"/channels/{ch}/messages/{args.message}/pin")
        if action == "unpin":
            return client.delete(f"/channels/{ch}/messages/{args.message}/pin")
        if action == "search":
            return client.post(f"/channels/{ch}/search", {"query": args.query})

    # ---- invites -----------------------------------------------------
    if cmd == "invites":
        if action == "create":
            return client.post(f"/channels/{args.channel}/invites")
        if action == "get":
            return client.get(f"/invites/{args.code}")
        if action == "delete":
            return client.delete(f"/invites/{args.code}")

    # ---- commands ----------------------------------------------------
    if cmd == "commands":
        if action == "available":
            return client.get(f"/channels/{args.channel}/commands")
        if action == "list":
            return client.get(f"/bots/{args.bot}/commands")
        if action == "create":
            body = {"name": args.name, "description": args.description}
            if args.options:
                body["options"] = json.loads(args.options)
            if args.server:
                body["server"] = args.server
            return client.post(f"/bots/{args.bot}/commands", body)
        if action == "delete":
            return client.delete(f"/bots/{args.bot}/commands/{args.command_id}")

    # ---- events ------------------------------------------------------
    if cmd == "events":
        if action == "upcoming":
            return client.get("/events/@me/upcoming")
        if action == "list":
            return client.get(f"/events/server/{args.server}")
        if action == "create":
            return client.post(f"/events/server/{args.server}", json.loads(args.body))
        if action == "delete":
            return client.delete(f"/events/event/{args.event}")

    # ---- emoji -------------------------------------------------------
    if cmd == "emoji":
        if action == "list":
            return client.get(f"/servers/{args.server}/emojis")
        if action == "delete":
            return client.delete(f"/custom/emoji/{args.emoji}")

    # ---- upload ------------------------------------------------------
    if cmd == "upload":
        with open(args.file, "rb") as fh:
            payload = fh.read()
        # Uploads go to the deployment's file service, not the API host. The root
        # document publishes it as features.autumn.url (e.g. .../media).
        root = client.get("/")
        media = ((root.get("features") or {}).get("autumn") or {}).get("url") \
            or client.base + "/media"
        boundary = "----slogaaiskill" + str(int(time.time() * 1000))
        filename = os.path.basename(args.file)
        head = (f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                f"Content-Type: application/octet-stream\r\n\r\n").encode()
        tail = f"\r\n--{boundary}--\r\n".encode()
        return client.call("POST", f"{media.rstrip('/')}/{args.tag}",
                           raw_body=head + payload + tail,
                           content_type=f"multipart/form-data; boundary={boundary}")

    raise SystemExit(f"unsupported command: {cmd} {action}")


# ---------------------------------------------------------------------------
# Argument wiring
# ---------------------------------------------------------------------------


def _wire(ap: argparse.ArgumentParser) -> None:
    """Attach per-subcommand arguments (kept separate for readability)."""
    subs = ap._subparsers._group_actions[0].choices
    subs["me"].set_defaults()

    # servers
    ss = subs["servers"]._subparsers._group_actions[0].choices
    ss["get"].add_argument("server")
    ss["create"].add_argument("name")
    ss["create"].add_argument("--description")
    ss["edit"].add_argument("server")
    ss["edit"].add_argument("--name")
    ss["edit"].add_argument("--description")
    ss["edit"].add_argument("--icon")
    ss["edit"].add_argument("--banner")
    ss["edit"].add_argument("--owner")
    ss["edit"].add_argument("--remove", help="comma list of FieldsServer values")
    ss["edit"].add_argument("--categories-json", help="full categories array (replaces)")
    ss["edit"].add_argument("--discoverable", type=lambda v: v.lower() == "true")
    ss["edit"].add_argument("--reason")
    ss["delete"].add_argument("server")
    ss["delete"].add_argument("--reason")
    ss["members"].add_argument("server")
    ss["roles"].add_argument("server")
    ss["invites"].add_argument("server")
    ss["bans"].add_argument("server")
    ss["audit"].add_argument("server")
    ss["audit"].add_argument("--type")
    ss["audit"].add_argument("--limit", type=int, default=50)

    # channels
    cs = subs["channels"]._subparsers._group_actions[0].choices
    cs["get"].add_argument("channel")
    cs["create"].add_argument("server")
    cs["create"].add_argument("--type", default="Text", choices=["Text", "Voice", "Forum"])
    cs["create"].add_argument("--name", required=True)
    cs["create"].add_argument("--description")
    cs["create"].add_argument("--nsfw", action="store_true")
    cs["create"].add_argument("--spoiler", action="store_true")
    cs["create"].add_argument("--announcement", action="store_true")
    cs["create"].add_argument("--reason")
    cs["edit"].add_argument("channel")
    cs["edit"].add_argument("--name")
    cs["edit"].add_argument("--description")
    cs["edit"].add_argument("--owner")
    cs["edit"].add_argument("--icon")
    cs["edit"].add_argument("--nsfw", type=lambda v: v.lower() == "true")
    cs["edit"].add_argument("--spoiler", type=lambda v: v.lower() == "true")
    cs["edit"].add_argument("--remove")
    cs["edit"].add_argument("--reason")
    cs["delete"].add_argument("channel")
    cs["delete"].add_argument("--reason")
    cs["messages"].add_argument("channel")
    cs["messages"].add_argument("--limit", type=int, default=50)
    cs["members"].add_argument("channel")

    # roles
    rs = subs["roles"]._subparsers._group_actions[0].choices
    rs["list"].add_argument("server")
    rs["get"].add_argument("server")
    rs["get"].add_argument("role")
    rs["create"].add_argument("server")
    rs["create"].add_argument("--name", required=True)
    rs["create"].add_argument("--colour")
    rs["create"].add_argument("--hoist", action="store_true")
    rs["create"].add_argument("--reason")
    rs["edit"].add_argument("server")
    rs["edit"].add_argument("role")
    rs["edit"].add_argument("--name")
    rs["edit"].add_argument("--colour")
    rs["edit"].add_argument("--hoist", type=lambda v: v.lower() == "true")
    rs["edit"].add_argument("--remove")
    rs["edit"].add_argument("--reason")
    rs["delete"].add_argument("server")
    rs["delete"].add_argument("role")
    rs["delete"].add_argument("--reason")
    rs["perms"].add_argument("server")
    rs["perms"].add_argument("role")
    rs["perms"].add_argument("--allow")
    rs["perms"].add_argument("--deny")
    rs["perms"].add_argument("--admin", action="store_true",
                             help="grant the four manage permissions")
    rs["perms"].add_argument("--reason")
    rs["ranks"].add_argument("server")
    rs["ranks"].add_argument("order", help="comma-separated role ids, highest first")

    # members
    ms = subs["members"]._subparsers._group_actions[0].choices
    for name in ("get", "kick", "ban", "unban", "timeout", "nick", "roles"):
        ms[name].add_argument("server")
        ms[name].add_argument("member")
        if name in ("kick", "ban", "timeout", "nick", "roles"):
            ms[name].add_argument("--reason")
    ms["timeout"].add_argument("until", help="RFC3339 timestamp")
    ms["nick"].add_argument("nickname")
    ms["roles"].add_argument("--roles", help="comma list of role ids")

    # messages
    gs = subs["messages"]._subparsers._group_actions[0].choices
    gs["send"].add_argument("channel")
    gs["send"].add_argument("--content")
    gs["send"].add_argument("--embed", help="JSON object for one embed")
    gs["send"].add_argument("--reply", help="message id to reply to")
    gs["send"].add_argument("--mention", action="store_true")
    gs["send"].add_argument("--attachments", help="comma list of file ids")
    gs["list"].add_argument("channel")
    gs["list"].add_argument("--limit", type=int, default=50)
    gs["get"].add_argument("channel")
    gs["get"].add_argument("message")
    gs["edit"].add_argument("channel")
    gs["edit"].add_argument("message")
    gs["edit"].add_argument("--content", required=True)
    gs["delete"].add_argument("channel")
    gs["delete"].add_argument("message")
    gs["react"].add_argument("channel")
    gs["react"].add_argument("message")
    gs["react"].add_argument("emoji")
    gs["pin"].add_argument("channel")
    gs["pin"].add_argument("message")
    gs["unpin"].add_argument("channel")
    gs["unpin"].add_argument("message")
    gs["search"].add_argument("channel")
    gs["search"].add_argument("query")

    # invites
    ins = subs["invites"]._subparsers._group_actions[0].choices
    ins["create"].add_argument("channel")
    ins["get"].add_argument("code")
    ins["delete"].add_argument("code")

    # commands
    bs = subs["commands"]._subparsers._group_actions[0].choices
    bs["list"].add_argument("bot")
    bs["create"].add_argument("bot")
    bs["create"].add_argument("--name", required=True)
    bs["create"].add_argument("--description", required=True)
    bs["create"].add_argument("--options", help="JSON array of options")
    bs["create"].add_argument("--server", help="scope to one server id")
    bs["delete"].add_argument("bot")
    bs["delete"].add_argument("command_id")
    bs["available"].add_argument("channel")

    # events
    es = subs["events"]._subparsers._group_actions[0].choices
    es["upcoming"].set_defaults()
    es["list"].add_argument("server")
    es["create"].add_argument("server")
    es["create"].add_argument("body", help="JSON event body")
    es["delete"].add_argument("event")

    # emoji
    ems = subs["emoji"]._subparsers._group_actions[0].choices
    ems["list"].add_argument("server")
    ems["delete"].add_argument("emoji")


def build_parser() -> argparse.ArgumentParser:
    ap = _base_parser()
    _wire(ap)
    return ap


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ApiError as exc:
        body = exc.body
        if isinstance(body, dict) and "type" in body:
            sys.stderr.write(f"API error {exc.status}: {body['type']}")
            extra = {k: v for k, v in body.items() if k != "type"}
            if extra:
                sys.stderr.write(f" {json.dumps(extra)}")
            sys.stderr.write("\n")
        else:
            sys.stderr.write(f"API error {exc.status}: {body}\n")
        sys.exit(1)
