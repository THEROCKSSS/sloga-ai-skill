# Uploads, emoji, stickers and attachments

## How uploads work

Two steps: send the bytes to the **file service**, then reference the returned id from a
message.

The file service is **not the API host**. Read its address from the root document:

```json
"features": { "autumn": { "enabled": true, "url": "https://app.sloga.gg/media" } }
```

That is Autumn. `POST {autumn.url}/{tag}` — posting to `{API_BASE}/attachments` instead
returns a plain 404, which reads like a missing route rather than a wrong host.

```http
POST https://app.sloga.gg/media/attachments
X-Bot-Token: ...
Content-Type: multipart/form-data; boundary=...

--boundary
Content-Disposition: form-data; name="file"; filename="screenshot.png"
Content-Type: application/octet-stream

<bytes>
--boundary--
```

```json
{ "id": "8jO5cmVKMwUt-Knz22K104xvXprRWFYY7jY8EZkeRU" }
```

**Upload ids are not ULIDs.** They are URL-safe base64 strings, unlike every other
identifier in the API. Do not validate them as 26-character ULIDs.

Then reference it from a message:

```http
POST /channels/{channel}/messages
{ "content": "look at this", "attachments": ["8jO5cmVKMwUt-Knz22K104xvXprRWFYY7jY8EZkeRU"] }
```

The `tag` in the upload path selects the bucket: `attachments` is the default;
`avatars`, `backgrounds`, `icons`, `banners` and `emojis` are the others. Uploading to
the wrong tag produces an id that the consuming route rejects.

### Doing it from the CLI

```bash
python scripts/sloga.py upload ./screenshot.png --tag attachments
# -> {"id": "01H..."}
python scripts/sloga.py messages send $CHANNEL --content "look" --attachments 01H...
```

The CLI builds the multipart body by hand, so it needs nothing beyond the standard
library.

### Rules worth knowing

- **5 GB** per file, chunked and resumable — a dropped connection resumes rather than
  restarting.
- **Anything 20 MB or larger is deleted 24 hours after it is sent.** Tell users to
  download what they want to keep. Build bots accordingly: an archive bot that stores
  big files on Sloga is building on sand.
- The **`UploadFiles`** permission gates attachments on a channel; **`SendEmbeds`**
  gates embeds.
- Attachment URLs are served from an Autumn/CDN host published per-deployment, not
  from the API base.

### Rendering an attachment

The `File` object carries `_id`, `tag`, `filename`, `content_type`, `size`. Only two
URLs are served per file: the original and, where applicable, a preview that picks the
best size automatically. Do not add query parameters.

Animated files have two forms for avatars and icons:

```
/{tag}/{file_id}                 # non-animated
/{tag}/{file_id}/{file_name}     # animated, or .../original if the name is unknown
```

## Embeds

An embed is a `SendableEmbed`:

```json
{
  "title": "Patch day",
  "description": "Raid at 20:00 UTC",
  "url": "https://sloga.gg/patch-notes/",
  "icon_url": "https://.../icon.png",
  "media": "01H...",
  "colour": "#F97316"
}
```

`media` is an uploaded file id, not a URL. `colour` is a hex string. Text embed content
counts against the same content length cap as the message body.

## Emoji

| Action | Route |
|---|---|
| list | `GET /servers/{server}/emojis` |
| create | `PUT /custom/emoji/{file_id}` |
| fetch | `GET /custom/emoji/{emoji_id}` |
| rename | `PATCH /custom/emoji/{emoji_id}` |
| delete | `DELETE /custom/emoji/{emoji_id}` |

**The create route's path id is the uploaded file id.** Upload the image to the `emojis`
tag first, then PUT to that id:

```bash
FILE=$(python scripts/sloga.py upload ./crown.png --tag emojis | python -c 'import json,sys;print(json.load(sys.stdin)["id"])')
python scripts/sloga.py raw PUT "/custom/emoji/$FILE" \
  '{"name":"crown","parent":{"type":"Server","id":"<server id>"}}'
```

The body is only `{name, parent, nsfw}` — there is **no `file` field**
(`DataCreateEmoji` has none). The handler resolves the file from the path id
(`File::use_emoji(db, &emoji_id, &emoji_id, &user.id)`). A client-chosen id that was
never uploaded returns `NotFound`, which reads like a missing route.

Because the id is the file's, the create is idempotent per upload: a retry with the same
file id is a duplicate-name conflict rather than a duplicate emoji.

Requires `ManageCustomisation`. There is a per-server emoji cap
(`TooManyEmoji { max }`) which boost tiers can raise.

Import a whole pack from a JSON manifest with `scripts/import_emojis.py`; the bundled
`template/emoji/fableev.json` is 34 CC BY 4.0 utility icons by FableEV.

## Stickers

| Action | Route |
|---|---|
| list | `GET /custom/server/{server}/stickers` |
| create | `PUT /custom/server/{server}/stickers/{sticker_id}` |
| rename | `PATCH /custom/server/{server}/stickers/{sticker_id}` |
| delete | `DELETE /custom/server/{server}/stickers/{sticker_id}` |
| fetch one | `GET /custom/stickers/{sticker_id}` |

Same PUT-with-chosen-id shape as emoji.

## Soundboard

| Action | Route |
|---|---|
| list defaults | `GET /custom/sounds/default` |
| list server sounds | `GET /custom/server/{server}/sounds` |
| add | `PUT /custom/server/{server}/sounds/{sound_id}` |
| rename | `PATCH /custom/server/{server}/sounds/{sound_id}` |
| delete | `DELETE /custom/server/{server}/sounds/{sound_id}` |
| **play** | `POST /channels/{channel}/soundboard/{sound_id}` |

Playing requires `UseSoundboard` and an active voice connection in that channel. It is a
fire-and-forget call — the sound plays for the call, nothing is stored.

## Webhooks

| Action | Route |
|---|---|
| list | `GET /channels/{channel}/webhooks` |
| create | `POST /channels/{channel}/webhooks` |

Requires `ManageWebhooks`. A webhook lets an external service post into a channel
without holding a bot token.

## Practical recipes

**Post a changelog with an embed and a build artifact:**

```bash
ID=$(python scripts/sloga.py upload ./build.zip --tag attachments | python -c 'import json,sys;print(json.load(sys.stdin)["id"])')
python scripts/sloga.py messages send $CHANNEL \
  --content "New build" \
  --embed "{\"title\":\"v0.73.0\",\"description\":\"Settings search and app lock\"}" \
  --attachments "$ID"
```

**Upload an emoji** — choose the id yourself so a retry is idempotent:

```bash
python scripts/sloga.py raw PUT /custom/emoji/01J0EMOJI0000000000000000 \
  '{"name":"hype","parent":{"type":"Server","id":"'$SERVER'"},"file":{"_id":"<upload id>","tag":"emojis","filename":"hype.png","content_type":"image/png","size":1234}}'
```

**Tell people about the 24-hour rule.** The 20 MB deletion window is the single most
common support question about attachments, and no API field warns about it.
