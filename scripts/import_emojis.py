#!/usr/bin/env python3
"""import_emojis.py - download an emoji pack and install it on a Sloga server.

Sloga's emoji routes are awkward in two specific ways:

* creating an emoji is a **PUT to a client-chosen id**, so the caller supplies the ULID
  (which makes retries idempotent) — the file is uploaded to the CDN first and only its
  id is referenced;
* the file must live under the `emojis` tag or the create call rejects it.

This script reads a plain JSON manifest so the pack stays reviewable in git:

    [
      { "name": "bot",   "url": "https://cdn3.emoji.gg/emojis/107681-fev-bot.png" },
      { "name": "check", "url": "https://cdn3.emoji.gg/emojis/32480-fev-check.png" }
    ]

    python scripts/import_emojis.py --server <id> --manifest template/emoji/fableev.json
    python scripts/import_emojis.py --server <id> --manifest ... --dry-run

Requires `ManageCustomisation`. Already-present names are skipped, so re-running is safe.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sloga import ApiError, Client  # noqa: E402

CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
UA = "sloga-ai-skill/1.0 (emoji import)"


def ulid() -> str:
    value = (int(time.time() * 1000) << 80) | random.getrandbits(80)
    out = []
    for _ in range(26):
        out.append(CROCKFORD[value & 0x1F])
        value >>= 5
    return "".join(reversed(out))


def download(url: str, timeout: int = 45) -> tuple[bytes, str]:
    req = urllib.request.Request(url)
    req.add_header("User-Agent", UA)
    req.add_header("Referer", "https://emoji.gg/")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
        ctype = resp.headers.get("Content-Type", "image/png").split(";")[0]
    return data, ctype


def read_source(entry: dict) -> tuple[bytes, str]:
    """A manifest entry carries either `url` (remote) or `file` (local path)."""
    if entry.get("file"):
        path = entry["file"]
        with open(path, "rb") as fh:
            data = fh.read()
        ext = os.path.splitext(path)[1].lower()
        ctype = {".png": "image/png", ".gif": "image/gif",
                 ".jpg": "image/jpeg", ".webp": "image/webp"}.get(
                     ext, "application/octet-stream")
        return data, ctype
    return download(entry["url"])


def safe_name(raw: str) -> str:
    return "".join(ch for ch in raw.lower() if ch.isalnum() or ch == "_")[:32]


def upload_file(client: Client, media: str, filename: str, data: bytes,
                content_type: str, tag: str = "emojis") -> str:
    boundary = f"----slogaemoji{int(time.time()*1000)}{random.randint(100,999)}"
    head = (f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n").encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    # The tag is part of the contract, not a hint: an emoji uploaded to `icons` cannot be
    # created as an emoji, and a role icon uploaded to `emojis` fails the role edit with
    # NotFound. Default stays `emojis` so existing callers are unaffected.
    result = client.call("POST", f"{media.rstrip('/')}/{tag}",
                         raw_body=head + data + tail,
                         content_type=f"multipart/form-data; boundary={boundary}")
    return result["id"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Install an emoji pack into a Sloga server.")
    ap.add_argument("--server", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, help="install at most N emoji")
    args = ap.parse_args(argv)

    client = Client()
    if not client.token:
        raise SystemExit("set SLOGA_BOT_TOKEN")

    with open(args.manifest, encoding="utf-8") as fh:
        manifest = json.load(fh)
    if isinstance(manifest, dict):
        manifest = manifest.get("emoji") or manifest.get("emojis") or []
    if not manifest:
        raise SystemExit(f"{args.manifest} has no emoji entries")

    root = client.get("/")
    media = ((root.get("features") or {}).get("autumn") or {}).get("url")
    if not media:
        raise SystemExit("deployment advertises no file service (features.autumn.url)")

    existing = {}
    try:
        for emoji in client.get(f"/servers/{args.server}/emojis"):
            existing[emoji.get("name")] = emoji.get("_id")
    except ApiError as exc:
        raise SystemExit(f"cannot list emoji ({exc.body}); ManageCustomisation is required") from None

    installed, skipped, failed = 0, 0, 0
    for entry in manifest:
        if args.limit and installed >= args.limit:
            break
        name = safe_name(entry["name"])
        if name in existing:
            print(f"  skip  {name} (already present)")
            skipped += 1
            continue
        if args.dry_run:
            print(f"  plan  {name} <- {entry['url']}")
            installed += 1
            continue
        try:
            data, ctype = read_source(entry)
            file_id = upload_file(client, media, f"{name}{os.path.splitext(entry.get('file','.png'))[1] or '.png'}", data, ctype)
            # The route path id IS the uploaded file id: the handler does
            # File::use_emoji(db, &emoji_id, &emoji_id, &user.id) and derives the
            # emoji id from it. There is no `file` field in DataCreateEmoji, and a
            # client-generated id returns NotFound.
            client.put(f"/custom/emoji/{file_id}", {
                "name": name,
                "parent": {"type": "Server", "id": args.server},
            })
            print(f"  add   {name} ({len(data)} bytes)")
            installed += 1
        except (ApiError, OSError) as exc:
            detail = exc.body if isinstance(exc, ApiError) else exc
            print(f"  FAIL  {name}: {detail}")
            failed += 1
        time.sleep(0.2)

    print(f"\n{installed} installed, {skipped} skipped, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
