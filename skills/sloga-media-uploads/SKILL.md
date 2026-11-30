---
name: sloga-media-uploads
description: "Upload files to Sloga, then post attachments, embeds, emoji, stickers, soundboard sounds and webhooks."
version: 1.0.0
---

# Media, uploads and customisation

Use when sending files or images, building embeds, or managing a server's emoji, stickers,
soundboard and webhooks.

## Upload, then reference

Two steps, always:

```bash
# 1. bytes -> CDN
python scripts/sloga.py upload ./screenshot.png --tag attachments
# {"id": "01H..."}

# 2. id -> message
python scripts/sloga.py messages send $CHANNEL --content "look" --attachments 01H...
```

Raw form:

```http
POST /attachments
X-Bot-Token: ...
Content-Type: multipart/form-data; boundary=...

--boundary
Content-Disposition: form-data; name="file"; filename="screenshot.png"
Content-Type: application/octet-stream

<bytes>
--boundary--
```

```json
{ "id": "01H..." }
```

Then `POST /channels/{c}/messages` with `{ "content": "...", "attachments": ["01H..."] }`.

### Tags

The tag in the path picks the bucket: `attachments` (default), `avatars`, `backgrounds`,
`icons`, `banners`, `emojis`. Uploading to the wrong tag yields an id the consuming route
rejects — the symptom looks like "invalid attachment" on the *second* call.

### Rules that matter

- **5 GB** per file, chunked and resumable — a dropped connection resumes.
- **Files 20 MB and larger are deleted 24 hours after sending.** The API never warns you.
  An archive bot that stores big files on Sloga is building on sand.
- `UploadFiles` gates attachments; `SendEmbeds` gates embeds.
- Attachment URLs come from the deployment's CDN host, not the API base.

### Rendering

A `File` object carries `_id`, `tag`, `filename`, `content_type`, `size`. Exactly two URLs
are served: the original and, where applicable, a preview that picks the best size. Do not
add query parameters. For avatars and icons, animated files take the filename:
`/{tag}/{id}/{filename}`, or `/{tag}/{id}/original` if the name is unknown.

## Embeds

```json
{
  "title": "Patch day",
  "description": "Raid at 20:00 UTC",
  "url": "https://sloga.gg/patch-notes/",
  "icon_url": "https://.../icon.png",
  "media": "01HFILE...",
  "colour": "#F97316"
}
```

`media` is an **uploaded file id**, not a URL. `colour` is a hex string. Embed text counts
against the same length cap as the message body.

```bash
python scripts/sloga.py messages send $CHANNEL \
  --content "New build" \
  --embed '{"title":"v0.73.0","description":"Settings search and app lock"}' \
  --attachments $FILE_ID
```

## Emoji

```bash
python scripts/sloga.py emoji list $SERVER
python scripts/sloga.py emoji delete $EMOJI_ID
python scripts/sloga.py raw PUT /custom/emoji/$EMOJI_ID '{
  "name":"hype",
  "parent":{"type":"Server","id":"'$SERVER'"},
  "file":{"_id":"'$FILE_ID'","tag":"emojis","filename":"hype.png","content_type":"image/png","size":1234}
}'
```

Create is **PUT with a client-chosen id** — retrying is safe, which is what you want for a
scripted import. Upload the image to the `emojis` tag first. Requires
`ManageCustomisation`.

## Stickers

```bash
python scripts/sloga.py raw GET    /custom/server/$SERVER/stickers
python scripts/sloga.py raw PUT    /custom/server/$SERVER/stickers/$STICKER_ID '{...}'
python scripts/sloga.py raw DELETE /custom/server/$SERVER/stickers/$STICKER_ID
```

Same PUT-with-chosen-id shape as emoji.

## Soundboard

```bash
python scripts/sloga.py raw GET  /custom/sounds/default
python scripts/sloga.py raw GET  /custom/server/$SERVER/sounds
python scripts/sloga.py raw PUT  /custom/server/$SERVER/sounds/$SOUND_ID '{...}'
python scripts/sloga.py raw POST /channels/$VOICE/soundboard/$SOUND_ID
```

Playing needs `UseSoundboard` and an active voice connection in that channel. Fire and
forget — nothing is stored per play.

## Webhooks

```bash
python scripts/sloga.py raw GET  /channels/$CHANNEL/webhooks
python scripts/sloga.py raw POST /channels/$CHANNEL/webhooks '{"name":"CI","avatar":"'$FILE_ID'"}'
```

Requires `ManageWebhooks`. A webhook lets an external service post without holding a bot
token — the right choice for CI notifications and RSS bridges, where a bot's event socket
would be pure overhead.

## Recipes

**Post a release with a file and an embed, timing the upload right:**

```bash
FILE_ID=$(python scripts/sloga.py upload ./build.zip --tag attachments \
          | python -c 'import json,sys;print(json.load(sys.stdin)["id"])')
python scripts/sloga.py messages send $CHANNEL \
  --content "New build" \
  --embed '{"title":"v0.73.0","description":"Settings search, app lock"}' \
  --attachments "$FILE_ID"
```

**Bulk-import emoji** — upload each image to `emojis`, generate a ULID per emoji, PUT each.
Because create is idempotent per id, a failed run can simply be repeated.

**Warn about the 20 MB rule.** If a bot accepts uploads from users, tell them in the same
message that anything over 20 MB disappears after a day. No API field surfaces this, so
the message is the only place it can live.

## Checks

```bash
python scripts/sloga.py emoji list $SERVER
python scripts/sloga.py raw GET /channels/$CHANNEL/webhooks
python scripts/sloga.py messages list $CHANNEL --limit 5
```

If an attachment uploads but the message is rejected, suspect the **tag** first and the
permission second (`UploadFiles` / `SendEmbeds`).
