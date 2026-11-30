#!/usr/bin/env python3
"""unpack_emoji_packs.py - turn emoji.gg zip packs into an import manifest.

emoji.gg hands out packs as a flat zip of files named `<id>-<slug>.png`. This
extracts each zip into its own folder and derives a legal Sloga emoji name from
each filename.

The name rules come from the backend: `^[a-zA-Z0-9_]+$`, 1-32 characters. Anything
else is `FailedValidation`, so the transformation is not cosmetic.

    python scripts/unpack_emoji_packs.py --zips <dir> --out .packs
    python scripts/import_emojis.py --server <id> --manifest .packs/manifest.json

Extracted images are third-party art. Keep them out of version control; only the
manifest and this script belong in the repo.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import zipfile

LEADING_ID = re.compile(r"^[0-9]+[-_]")


def clean_name(filename: str) -> str:
    stem = os.path.splitext(os.path.basename(filename))[0]
    stem = LEADING_ID.sub("", stem)
    stem = stem.lower()
    stem = re.sub(r"[^a-z0-9_]+", "_", stem).strip("_")
    return stem[:32] or "emoji"


def pack_slug(zip_path: str) -> str:
    base = os.path.basename(zip_path)
    base = re.sub(r"\.zip$", "", base, flags=re.I)
    base = re.sub(r"-emojigg-pack(-\d+)?$", "", base)
    base = LEADING_ID.sub("", base)
    return re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-") or "pack"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Extract emoji packs into a manifest.")
    ap.add_argument("--zips", required=True, help="directory holding the .zip files")
    ap.add_argument("--out", default=".packs")
    args = ap.parse_args(argv)

    os.makedirs(args.out, exist_ok=True)
    manifest, used = [], {}

    for entry in sorted(os.listdir(args.zips)):
        if not entry.lower().endswith(".zip"):
            continue
        zip_path = os.path.join(args.zips, entry)
        slug = pack_slug(zip_path)
        target = os.path.join(args.out, slug)
        os.makedirs(target, exist_ok=True)

        with zipfile.ZipFile(zip_path) as archive:
            members = [n for n in archive.namelist()
                       if not n.endswith("/") and not n.startswith("__MACOSX")]
            archive.extractall(target, members=members)

        count = 0
        for member in members:
            source = os.path.join(target, member)
            if not os.path.exists(source):
                continue
            name = clean_name(member)
            if name in used:
                # keep the first, disambiguate the rest by pack
                name = f"{slug}_{name}"[:32]
                suffix = 2
                while name in used:
                    name = f"{slug}_{clean_name(member)}_"[:29] + str(suffix)
                    suffix += 1
            used[name] = source
            manifest.append({"name": name, "file": source, "pack": slug})
            count += 1
        print(f"{entry}: {count} files -> {target}")

    manifest_path = os.path.join(args.out, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump({"emoji": manifest}, fh, indent=1)
    print(f"\n{len(manifest)} emoji -> {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
