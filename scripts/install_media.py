#!/usr/bin/env python3
"""install_media.py - install stickers, soundboard sounds and role icons.

All three follow the same shape as emoji: upload the bytes to the file service under
the right tag, then PUT to a route whose **path id is that uploaded file id**. The
create bodies are small and carry no file reference:

    stickers : PUT /custom/server/{server}/stickers/{file_id}  { name, description? }
    sounds   : PUT /custom/server/{server}/sounds/{file_id}    { name, emoji? }
    role icon: PATCH /servers/{server}/roles/{role_id}          { icon: file_id }

Tags are not guessable: stickers use `stickers`, sounds use `soundboard`, role icons
use `icons`. The wrong tag passes upload and fails the create with NotFound.

    python scripts/install_media.py --server <id> --template template
    python scripts/install_media.py --server <id> --template template --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sloga import ApiError, Client  # noqa: E402

CONTENT_TYPES = {
    ".png": "image/png",
    ".gif": "image/gif",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".ogg": "audio/ogg",
}

# role name -> file in template/role-icons
ROLE_ICONS = {
    "Admin": "crown.png",
    "Moderator": "shield.png",
    "Contributor": "star.png",
    "Member": "user.png",
    "Bots": "bot.png",
    "BOT": "settings.png",
}

STICKER_TEXT = {
    "hype": "Let's go",
    "bruh": "Bruh",
    "dead": "I'm dead",
    "thinking": "Thinking",
    "yes": "Yes",
    "no": "No",
    "party": "Party",
}

SOUND_EMOJI = {
    "ding": "🔔",
    "boing": "🤸",
    "buzzer": "❌",
    "pop": "🫧",
    "tada": "🎉",
    "whoosh": "💨",
    "airhorn": "📢",
    "sad": "😢",
}


def upload(client: Client, media: str, tag: str, path: str) -> str:
    data = open(path, "rb").read()
    ext = os.path.splitext(path)[1].lower()
    ctype = CONTENT_TYPES.get(ext, "application/octet-stream")
    filename = os.path.basename(path)
    boundary = f"----slogamedia{int(time.time()*1000)}"
    head = (f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: {ctype}\r\n\r\n").encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    result = client.call("POST", f"{media.rstrip('/')}/{tag}",
                         raw_body=head + data + tail,
                         content_type=f"multipart/form-data; boundary={boundary}")
    return result["id"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Install stickers, sounds and role icons.")
    ap.add_argument("--server", required=True)
    ap.add_argument("--template", default="template")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--skip", default="", help="comma list of stickers,sounds,roles")
    args = ap.parse_args(argv)

    skip = {s.strip() for s in args.skip.split(",") if s.strip()}
    client = Client()
    if not client.token:
        raise SystemExit("set SLOGA_BOT_TOKEN")

    root = client.get("/")
    media = ((root.get("features") or {}).get("autumn") or {}).get("url")
    if not media:
        raise SystemExit("no file service advertised")

    srv = client.get(f"/servers/{args.server}")
    ok = fail = 0

    # ---- stickers -----------------------------------------------------
    if "stickers" not in skip:
        sticker_dir = os.path.join(args.template, "stickers")
        try:
            existing = {s.get("name") for s in client.get(
                f"/custom/server/{args.server}/stickers")}
        except ApiError as exc:
            existing = set()
            print(f"  warn: cannot list stickers ({exc.body})")
        for name in STICKER_TEXT:
            path = os.path.join(sticker_dir, f"{name}.png")
            if not os.path.exists(path):
                continue
            if name in existing:
                print(f"  skip sticker {name}")
                continue
            if args.dry_run:
                print(f"  plan sticker {name}")
                continue
            try:
                file_id = upload(client, media, "stickers", path)
                client.put(f"/custom/server/{args.server}/stickers/{file_id}",
                           {"name": name, "description": STICKER_TEXT.get(name, "")})
                print(f"  add sticker {name}")
                ok += 1
            except ApiError as exc:
                print(f"  FAIL sticker {name}: {exc.body}")
                fail += 1

    # ---- soundboard ---------------------------------------------------
    if "sounds" not in skip:
        sound_dir = os.path.join(args.template, "sounds")
        try:
            existing = {s.get("name") for s in client.get(
                f"/custom/server/{args.server}/sounds")}
        except ApiError as exc:
            existing = set()
            print(f"  warn: cannot list sounds ({exc.body})")
        for name in SOUND_EMOJI:
            path = os.path.join(sound_dir, f"{name}.wav")
            if not os.path.exists(path):
                continue
            if name in existing:
                print(f"  skip sound {name}")
                continue
            if args.dry_run:
                print(f"  plan sound {name}")
                continue
            try:
                file_id = upload(client, media, "soundboard", path)
                client.put(f"/custom/server/{args.server}/sounds/{file_id}",
                           {"name": name, "emoji": SOUND_EMOJI.get(name, "")})
                print(f"  add sound {name}")
                ok += 1
            except ApiError as exc:
                print(f"  FAIL sound {name}: {exc.body}")
                fail += 1

    # ---- role icons ---------------------------------------------------
    if "roles" not in skip:
        roles = srv.get("roles") or {}
        if isinstance(roles, dict):
            roles = list(roles.values())
        by_name = {r.get("name"): r for r in roles}
        icon_dir = os.path.join(args.template, "role-icons")
        for role_name, filename in ROLE_ICONS.items():
            role = by_name.get(role_name)
            if not role:
                continue
            if role.get("icon"):
                print(f"  skip role icon {role_name} (already set)")
                continue
            path = os.path.join(icon_dir, filename)
            if not os.path.exists(path):
                print(f"  warn: missing {path}")
                continue
            if args.dry_run:
                print(f"  plan role icon {role_name} <- {filename}")
                continue
            try:
                file_id = upload(client, media, "icons", path)
                client.patch(f"/servers/{args.server}/roles/{role['_id']}",
                             {"icon": file_id})
                print(f"  add role icon {role_name} <- {filename}")
                ok += 1
            except ApiError as exc:
                print(f"  FAIL role icon {role_name}: {exc.body}")
                fail += 1

    print(f"\n{ok} installed, {fail} failed")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
