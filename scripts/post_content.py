#!/usr/bin/env python3
"""post_content.py - seed the hub's informational channels from markdown files.

Each file in template/content/ is posted once into the channel of the same name.
A channel that already has messages is left alone, so re-running is safe.

Forum channels are different: a forum holds *posts*, not messages, so a forum file is
created as a single post with the file's first heading as its title.

    python scripts/post_content.py --server <id> --content template/content
    python scripts/post_content.py --server <id> --dry-run
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sloga import ApiError, Client  # noqa: E402

# file stem -> channel name, where they differ
CHANNEL_FOR = {
    "find-a-team": "find-a-team",
    "staff-chat": "staff-chat",
    "skill-library": "skill-library",
    "how-to-use": "how-to-use",
    "roadmap": "roadmap",
    "projects": "projects",
    "welcome": "welcome",
    "rules": "rules",
}

MAX_CONTENT = 3800  # the server caps message length; leave room for safety


def split_long(text: str, limit: int = MAX_CONTENT) -> list[str]:
    """Split on blank lines so markdown blocks stay intact."""
    if len(text) <= limit:
        return [text]
    chunks, current = [], ""
    for block in text.split("\n\n"):
        candidate = (current + "\n\n" + block).strip()
        if len(candidate) > limit and current:
            chunks.append(current.strip())
            current = block
        else:
            current = candidate
    if current.strip():
        chunks.append(current.strip())
    return chunks


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Seed hub channels from markdown.")
    ap.add_argument("--server", required=True)
    ap.add_argument("--content", default="template/content")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    client = Client()
    if not client.token:
        raise SystemExit("set SLOGA_BOT_TOKEN")

    srv = client.get(f"/servers/{args.server}")
    by_name = {}
    for cid in srv.get("channels") or []:
        try:
            channel = client.get(f"/channels/{cid}")
        except ApiError as exc:
            print(f"  skip unreadable channel {cid} ({exc.body})")
            continue
        by_name[channel.get("name")] = channel

    posted = skipped = 0
    for filename in sorted(os.listdir(args.content)):
        if not filename.endswith(".md"):
            continue
        stem = filename[:-3]
        channel_name = CHANNEL_FOR.get(stem, stem)
        channel = by_name.get(channel_name)
        if not channel:
            print(f"  skip {stem}: no channel called #{channel_name}")
            continue

        text = open(os.path.join(args.content, filename), encoding="utf-8").read().strip()
        if not text:
            continue

        is_forum = channel.get("channel_type") == "Forum"
        if is_forum:
            existing = client.get(f"/channels/{channel['_id']}/posts")
            if existing:
                print(f"  skip {stem}: forum already has posts")
                skipped += 1
                continue
        else:
            existing = client.get(f"/channels/{channel['_id']}/messages?limit=5")
            if existing:
                print(f"  skip {stem}: #{channel_name} already has messages")
                skipped += 1
                continue

        if args.dry_run:
            print(f"  plan {stem} -> #{channel_name} ({len(text)} chars)")
            posted += 1
            continue

        try:
            if is_forum:
                title = text.splitlines()[0].lstrip("# ").strip() or channel_name
                client.post(f"/channels/{channel['_id']}/posts",
                            {"title": title[:100], "message": {"content": text[:MAX_CONTENT]}})
                print(f"  post {stem} -> #{channel_name} (forum post)")
            else:
                for chunk in split_long(text):
                    client.post(f"/channels/{channel['_id']}/messages", {"content": chunk})
                print(f"  post {stem} -> #{channel_name} ({len(text)} chars)")
            posted += 1
        except ApiError as exc:
            print(f"  FAIL {stem} -> #{channel_name}: {exc.body}")

    print(f"\n{posted} posted, {skipped} skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
