# Endpoints

## REST

| What | URL |
|---|---|
| API base | `https://app.sloga.gg/api` |
| API root (capability document) | `https://app.sloga.gg/api/` — trailing slash required |
| OpenAPI 3.0 specification | `https://app.sloga.gg/api/openapi.json` |
| Events WebSocket | `wss://app.sloga.gg/ws` |
| Web app | `https://app.sloga.gg` |
| Attachment CDN (Autumn) | advertised per-deployment; upload through `POST {API_BASE}/attachments` |

Do not guess `api.sloga.gg` or `ws.sloga.gg` — neither host resolves. Sloga serves the
API on a path of the same host as the web app. Patch notes describe this as the app
"connecting through sloga.gg, so it works from anywhere".

### The root document

`GET /` is the cheapest health check and the only place several facts are published:

```json
{
  "revolt": "0.13.7",
  "ws": "wss://app.sloga.gg/ws",
  "app": "https://app.sloga.gg",
  "vapid": "BCOudThj...",
  "build": {
    "commit_sha": "bab05da1b2f0e77ec7206a25732c771d66eca6b7",
    "commit_timestamp": "2026-11-27T16:28:38Z",
    "semver": "restore/slim-m2-pre-20261113-78-gbab05da",
    "origin_url": "https://github.com/sloga-mcp/sloga-backend.git",
    "timestamp": "2026-11-29T05:26:40.435635011Z"
  },
  "features": { "...": "..." }
}
```

`build.commit_sha` is the deployed backend commit. When behaviour is unclear, this
tells you which source to read. The `features` object carries 23 flags at the time of
writing — `captcha`, `email`, `oauth_google`, `oauth_apple`, `oauth_twitch`,
`oauth_youtube`, `oauth_kick`, `import_discord`, `import_discord_stickers`,
`import_sources`, `remote_control`, `ios_call_e2ee`, `invite_only`, `autumn`,
`january`, `livekit`, `limits`, `legal_links`, `boosts`, `protected_channels`,
`e2ee`, `prot`, `passkeys`. Feature-gate your client on these rather than assuming.

**Mind the trailing slash.** `GET /api` returns a JSON 404; `GET /api/` returns the
document. The same applies to `/auth/account/`, `/auth/mfa/` and `/auth/passkey/`.

### Conventions that hold across the API

- **Identifiers are ULIDs** — 26 characters, lexicographically sortable, e.g.
  `01M8PPNC4ZMR2W79PBN05RB9MP`. No other id shape exists in v0.
- **Errors are JSON with a `type`** — `{"type":"MissingPermission","permission":"ManageChannel"}`.
  A wrong or missing credential instead produces an **HTML** 401 page. See
  [01-authentication.md](01-authentication.md).
- **Bodies are JSON**, except file upload, which is `multipart/form-data`.
- **PATCH means "change these fields"**. To clear a field, name it in the `remove`
  array; sending `null` or omitting it does nothing.
- **DELETE usually returns an empty body** (`null` after JSON decoding), not the
  deleted object.
- **Audit reasons ride in a header** — `X-Audit-Log-Reason`, percent-encoded, 512
  characters maximum. Over that the whole request is refused with
  `AuditLogReasonTooLong` *before* anything is written.

## Where the API is thin

Three things a Discord developer expects are absent or different, and each has a
skill behind it:

- **No "list my servers" route.** `GET /users/@me/servers` does not exist. The
  authoritative list of a bot's servers arrives in the `Ready` event on the WebSocket
  (see [05-events.md](05-events.md)). `GET /onboard/hello` fills the same role for
  human sessions but is not available to bots.
- **No category route.** Categories live inside the server document and are replaced
  wholesale through `PATCH /servers/{id}` with a `categories` array. Creating a
  channel never creates a category. See
  [08-gotchas.md](08-gotchas.md).
- **No "list my DMs" for bots in practice.** `GET /users/dms` exists and answers, but
  returns `[]` for a bot that has never been in a DM — which is the normal state,
  because bots cannot be silent third parties in DMs and interactions are refused
  there.

## Coverage

The endpoint index in [09-api-index.md](09-api-index.md) lists all **274 paths** by
tag. Regenerate it from the live spec rather than trusting a copied list:

```bash
python scripts/refresh_spec.py --check
python scripts/refresh_spec.py --dump spec.json   # keep the raw spec for grepping
```

For anything without a dedicated CLI verb, hit the route directly:

```bash
python scripts/sloga.py raw GET /servers/01M8PPNC4ZMR2W79PBN05RB9MP/audit_log
python scripts/sloga.py raw PATCH /channels/01ABC '{"name":"renamed"}'
```
