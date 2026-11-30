# Gotchas

Every item here cost real time to discover. Most were confirmed against the running
server; where a claim comes from the backend source it says so. Read this before
debugging something that "should" work.

## Hosting and transport

**`api.sloga.gg` and `ws.sloga.gg` do not resolve.** The API lives on a path of the web
app's host:

```
https://app.sloga.gg/api          REST
wss://app.sloga.gg/ws             events
```

**The API base needs a trailing slash for its root.** `GET /api` → JSON 404;
`GET /api/` → the capability document. Same for `/auth/account/`, `/auth/mfa/`,
`/auth/passkey/`.

**Cloudflare rejects script-looking User-Agents.** Python's default agent gets
`403 error code: 1010` — an HTML Cloudflare page, not an API error. Always send an
explicit `User-Agent`. Verified by `scripts/verify.py`.

**A 401 is HTML, not JSON.** Rocket's catcher fires before the API error layer, so a
missing or wrong-kind credential returns an HTML page titled `401 Unauthorized`. A JSON
`{"type": ...}` body always means the request reached the API.

## Identity

**Bots cannot create servers.** `POST /servers/create` answers
`{"type":"IsBot"}` for any bot token — confirmed in `server_create.rs`, which checks
`user.bot.is_some()` before anything else. Only a session token can create a server.

**There is no "list my servers" route.** `GET /users/@me/servers` 404s. A bot's server
list comes from the `Ready` event on the WebSocket. `GET /onboard/hello` serves human
sessions but refuses bots.

**`GET /bots/{bot_id}` refuses the bot's own token** with `{"type":"IsBot"}` — it is an
owner route. `GET /bots/@me` from a bot token answers with that bot's *own* bots
(`{"bots":[],"users":[]}`), which is almost never what you wanted. Your identity is
`GET /users/@me`; your commands are `GET /bots/{your_id}/commands`.

**Bots cannot use `/auth/*`, `/onboard/*`, `/safety/*` or `/takedown/*`.** Those are
account routes. They answer the HTML 401 above.

**`GET /users/@me/profile` is not a thing.** Profile routes are
`GET /users/{target}/profile` and `GET /users/{target}/flags`.

## Channels and categories

**There is no category route.** Categories are a field on the **server document**:

```json
"categories": [ { "id": "01J...", "title": "START HERE", "channels": ["01J...", "01J..."] } ]
```

Create or reorder them by sending the **entire** array to `PATCH /servers/{id}` — it
replaces what is there. Omit a category and it is gone (its channels survive, ungrouped).
Omit a channel from every category and it renders ungrouped.

**Creating a channel never creates a category.** `Channel::create_server_channel` has
exactly three arms — `Text`, `Voice`, `Forum` — and none of them touches
`server.categories`. A new channel lands ungrouped until you patch the array.

**Channel `type` on create is `Text` / `Voice` / `Forum`** (the `LegacyServerChannelType`
enum), not the `TextChannel` / `VoiceChannel` you read back from the channel object. A
"voice channel" is a `TextChannel` carrying `voice: {max_users, disabled}` — there is no
separate voice type in storage.

**`announcement` is silently dropped on a `Voice` create.** Only the `Text` arm reads it.

**`afk: true` needs `ManageServer` on top of `ManageChannel`**, because the designation
lives on the server (`Server.afk_channel_id`). And a gated channel — age, spoiler or
password — cannot be the AFK channel; the create is refused with `InvalidProperty`
before anything is written.

**A password channel is a marker in the description**, not a field. The client writes
`CHANNEL_PASSWORD_PREFIX` + hash + `CHANNEL_PASSWORD_SUFFIX` on the last line of the
description. Do not hand-craft it; use the client.

## Roles and permissions

**`DataCreateRole` has no `permissions` field.** It accepts `name` and an ignored
`rank`. Setting permissions is a separate route:

```http
PUT /servers/{server}/permissions/{role_id}
{ "permissions": { "allow": <allow>, "deny": <deny> } }
```

which answers with the whole **server** object, not the role.

**Write `{allow, deny}`; read `{a, d}`.** Two different types (`Override` vs
`OverrideField`). Sending `{a, d}` to the write routes produces `422 Unprocessable
Entity` with an **HTML** body — it fails at Rocket's deserialiser, before the API error
layer, so it looks like a broken server rather than a bad payload. Verified against the
live API on both the role route and the channel route.

**A deny you set on yourself is permanent for you.** `throw_permission_override` asks for
the bits you are granting, and *un-denying* a bit counts as granting it. So a bot that
denies `SendMessage` to `@everyone` in a channel can never take it back — not even with
`PATCH /channels/{id}` and `remove: ["DefaultPermissions"]`, which needs the bit being
restored. Grant every allow first, then apply the deny. This cost a full channel rebuild
to recover from.

**A channel deny also applies to the account that set it**, because channel permissions
are `server perms → @everyone channel override → role overrides → member override`. A
bot with an admin role is still silenced by an `@everyone` channel deny until a *role
channel override* re-allows it.

**`rank` on create and edit is accepted and ignored.** The doc comment in the model says
so outright: *"Removed - no effect, use the edit server role positions route"*. Reorder
through `PATCH /servers/{server}/roles/ranks` with the complete id list, highest first.

**The ranks array must contain every role.** A short array is `InvalidOperation`, and a
role at or above your own rank that changes position is `NotElevated`. Automate
"keep my own roles pinned, reorder the rest".

**Smaller rank is higher.** Comparable operations (`rank <= caller_rank`) refuse with
`NotElevated` — even when the caller holds the permission bit. Owner is exempt because
owners short-circuit to `GrantAllSafe`.

**Sloga has nine permission bits the public table omits:** `ViewAuditLog` (14),
`Listen` (36), `MentionEveryone` (37), `MentionRoles` (38), `BypassSlowmode` (39),
`UseSoundboard` (40), `UseRemoteControl` (41), `RecordCall` (42), `UseWatchTogether` (43).
Full table in [03-permissions.md](03-permissions.md).

**`RecordCall` is deliberately excluded from defaults**, because a recording outlives
the call. `UseWatchTogether` is included. Do not assume the two voice bits behave alike.

**Threads own no overrides.** They delegate entirely to the parent channel (or the
forum, for forum posts). Deny `ViewChannel` on the parent and the thread is unreadable.

## Messages

**Only bots may attach components.** The ordinary send route rejects `components`;
use an interaction response.

**`edit: true` on an interaction response is the only way to change components.** The
ordinary message edit route handles content and embeds only — a button set cannot be
retired by PATCHing the message.

**Ephemeral cannot combine with `edit` or `components`.** It is a one-shot private
message, never stored.

**Reply intents are objects.** `"replies": [{"id": "...", "mention": true}]`, not a bare
id string.

**`nonce` is deprecated** in favour of the `Idempotency-Key` header.

**Attachments over 20 MB are deleted 24 hours after sending**, even though the limit is
5 GB. The API will not warn you.

## Audit log

**The reason goes in `X-Audit-Log-Reason`, percent-encoded, ≤ 512 characters.** Over
the limit the request fails with `AuditLogReasonTooLong` *before* anything is written —
which is the good failure mode, and why create routes validate it first.

**`ViewAuditLog` is a separate bit from `ManageServer`.** Verified: a bot holding only
`@everyone` defaults is refused on `GET /servers/{id}/audit_log` with
`{"type":"MissingPermission","permission":"ViewAuditLog"}`, despite being able to post
in the server.

## Media and customisation

**Uploads go to a different host.** `POST {API_BASE}/attachments` is a 404. The file
service is published in the root document at `features.autumn.url`
(`https://app.sloga.gg/media`), and you post to `{that}/{tag}`.

**Upload ids are not always ULIDs.** `icon`/`banner` uploads return URL-safe base64 ids;
`emojis` uploads return ULIDs. Do not validate upload ids as ULIDs.

**Stickers, sounds and role icons all work like emoji: the path id IS the uploaded file
id, and the bodies carry no file reference.**

| Thing | Tag | Route | Body |
|---|---|---|---|
| emoji | `emojis` | `PUT /custom/emoji/{file_id}` | `{name, parent, nsfw?}` |
| sticker | `stickers` | `PUT /custom/server/{s}/stickers/{file_id}` | `{name, description?, nsfw?}` |
| sound | `soundboard` | `PUT /custom/server/{s}/sounds/{file_id}` | `{name, emoji?}` |
| role icon | `icons` | `PATCH /servers/{s}/roles/{role}` | `{icon: file_id}` |

The tags are not guessable and not interchangeable: upload to the wrong one and the
create fails `NotFound`. A client-generated id fails the same way.

Sticker formats are detected from the content type — `image/gif`, `image/apng`,
`application/json` (Lottie), anything else is treated as PNG.

## Locking a channel

**A role cannot write a permission override for a role at its own rank.** The attempt is
`NotElevated`, and it aborts the whole channel, not just that grant. The practical
consequence is that an automation account cannot grant *itself* a permission — so it
cannot both lock a channel and keep access to it.

Order therefore matters: **post your content first, then lock the channel.** In this
repository that is `apply_template.py --skip-overrides` → `post_content.py` →
`apply_template.py`.

A `private` channel (deny `ViewChannel` to `@everyone`) likewise disappears from the
automating account unless that account's role is granted explicitly — and it cannot grant
itself. Create the grant from the owner's account once, or accept that the bot goes blind
to that category.

**An emoji's id is its uploaded file id.** `PUT /custom/emoji/{id}` takes the id of a
file already uploaded to the `emojis` tag, and the body is only `{name, parent, nsfw}` —
there is no `file` field. Generate your own ULID and you get `NotFound`.

## The event socket

**The server never pings you.** Send `Ping` every 10–30 s or your bot is "online" with
no listener. This is the most expensive gotcha on the list.

**`Bulk` envelopes exist.** After a reconnect, missed events arrive inside
`{"type":"Bulk","v":[...]}`. Unwrap them or lose events silently.

**Interactions arrive nested.** The `InteractionCreate` payload puts everything under
`event["interaction"]`, not at the top level of the event.

**Invoking a slash command requires a live socket.** The interaction is delivered over
the WebSocket, so a REST-only bot yields `BotOffline`.

**`Subscribe` does nothing for bots.** And subscriptions expire after 15 minutes for
sessions.

## Rate limits

**Read `X-RateLimit-Reset-After`, not the body.** The main API's 429 body is explicitly
outside the contract; only the upload service returns `{"retry_after": …}`.

**The message bucket is per channel**, 10 per 10 s. Multi-channel broadcasting is fine;
single-channel streaming throttles at ~1/s.

## Encryption and Prot

**Protected channels cannot be un-protected.** `PUT /channels/{id}/protect` is one-way;
protection "can't be turned off later" per Sloga's own page. When Prot runs out the
server freezes for 25 days and is then deleted — it does not fall back to plaintext.

**E2EE routes are client-key territory.** `/mls/*` and `/e2ee/*` move opaque key
material. Building a bot against them means implementing MLS (OpenMLS for calls) or Olm
(vodozemac for DMs) — not a header you can add to a REST call.

**Interactions are unavailable in DMs** precisely because a bot must never be a silent
third party to an encrypted conversation.

## Things that look broken but are not

| Symptom | Reality |
|---|---|
| `GET /servers/@me` → 404 | route does not exist; use `Ready` |
| `GET /channels/{id}/members` → `400 InvalidOperation` | that route is for **groups**; use `/servers/{id}/members` |
| roles come back as an object, not an array | `Server.roles` is a map keyed by role id |
| `permissions` absent from a role | role has no overrides set; read `permissions.a` / `.d` if present |
| editing a channel with `null` does nothing | PATCH ignores nulls; use the `remove` array |
| delete returns empty | expected; v0 DELETE has no body |
