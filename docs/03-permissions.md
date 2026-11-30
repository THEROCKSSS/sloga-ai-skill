# Permissions

Sloga's permission model is inherited from Revolt and extended. It is a **64-bit
bitfield** with separate allow and deny masks, resolved server-first, then channel.

## The complete bit table

This is the authoritative list, read from
`crates/core/permissions/src/models/channel.rs` in the deployed backend. The public
Stoat documentation table stops at `MoveMembers`; the nine rows marked **added** below
exist on Sloga but are missing from that table.

| Permission | Bit | Value | Meaning |
|---|---:|---:|---|
| `ManageChannel` | 0 | 1 | Create, edit and delete channels |
| `ManageServer` | 1 | 2 | Edit the server, its icon and settings |
| `ManagePermissions` | 2 | 4 | Change role and channel permission overrides |
| `ManageRole` | 3 | 8 | Create, edit, reorder and delete roles |
| `ManageCustomisation` | 4 | 16 | Manage emoji, stickers and soundboard |
| `KickMembers` | 6 | 64 | Kick members ranked below you |
| `BanMembers` | 7 | 128 | Ban members ranked below you |
| `TimeoutMembers` | 8 | 256 | Time out members ranked below you |
| `AssignRoles` | 9 | 512 | Assign roles to members ranked below you |
| `ChangeNickname` | 10 | 1024 | Change your own nickname |
| `ManageNicknames` | 11 | 2048 | Change others' nicknames below your rank |
| `ChangeAvatar` | 12 | 4096 | Change your own avatar |
| `RemoveAvatars` | 13 | 8192 | Reset others' avatars below your rank |
| `ViewAuditLog` | 14 | 16384 | Read the server audit log — **added**, absent from upstream docs |
| `ViewChannel` | 20 | 1048576 | See a channel |
| `ReadMessageHistory` | 21 | 2097152 | Read messages sent before you joined |
| `SendMessage` | 22 | 4194304 | Post messages |
| `ManageMessages` | 23 | 8388608 | Delete others' messages, pin |
| `ManageWebhooks` | 24 | 16777216 | Manage webhooks on a channel |
| `InviteOthers` | 25 | 33554432 | Create invites |
| `SendEmbeds` | 26 | 67108864 | Send embeds |
| `UploadFiles` | 27 | 134217728 | Send attachments |
| `Masquerade` | 28 | 268435456 | Post with a custom name and avatar |
| `React` | 29 | 536870912 | Add reactions |
| `Connect` | 30 | 1073741824 | Join a voice channel |
| `Speak` | 31 | 2147483648 | Talk in a call |
| `Video` | 32 | 4294967296 | Share video |
| `MuteMembers` | 33 | 8589934592 | Server-mute others below your rank |
| `DeafenMembers` | 34 | 17179869184 | Server-deafen others below your rank |
| `MoveMembers` | 35 | 34359738368 | Move members between voice channels |
| `Listen` | 36 | 68719476736 | Hear others in a call — **added** |
| `MentionEveryone` | 37 | 137438953472 | `@everyone` and `@online` — **added** |
| `MentionRoles` | 38 | 274877906944 | Mention roles — **added** |
| `BypassSlowmode` | 39 | 549755813888 | Post without slowmode delay — **added** |
| `UseSoundboard` | 40 | 1099511627776 | Play soundboard sounds — **added** |
| `UseRemoteControl` | 41 | 2199023255552 | Offer remote control of your desktop — **added** |
| `RecordCall` | 42 | 4398046511104 | Record a call — **added** |
| `UseWatchTogether` | 43 | 8796093022208 | Start and drive a watch party — **added** |

`GrantAllSafe` is `0x000F_FFFF_FFFF_FFFF` — every bit from 0 to 51. Server owners and
privileged accounts short-circuit to it before any other rule runs, which is why an
owner can never be locked out of their own server.

Decode any bitfield with the bundled CLI:

```bash
python scripts/sloga.py perms 9972619416576
python scripts/sloga.py perms default      # the @everyone default on a new server
```

## How a value is resolved

**Server permissions** (`calculate_server_permissions`):

1. The server owner gets `GrantAllSafe`. Stop.
2. Start from the server's `default_permissions` — the `@everyone` baseline.
3. Apply each role the member holds **in rank order, highest first**:
   `perm = (perm | role.allow) & ~role.deny`.
4. If the member is timed out, mask down to `ALLOW_IN_TIMEOUT`.

**Channel permissions** (`calculate_channel_permissions`) continue from the server
value and then apply, in this order:

1. The `@everyone` channel override (`PUT /channels/{id}/permissions/default`).
2. Each of the member's roles, again highest rank first.
3. The member's own channel override, if one exists.

Later overrides win over earlier ones, which is why a member-specific deny beats a role
allow.

**Threads own no overrides.** A thread delegates entirely to its parent (the text
channel, or the forum for a forum post). Deny `ViewChannel` on the parent and the
thread is unreadable, including for roles that could otherwise see it.

**DMs are not on this scale.** A direct message grants either
`DEFAULT_PERMISSION_DIRECT_MESSAGE` or, when the recipient has you restricted,
`DEFAULT_PERMISSION_VIEW_ONLY`. Saved Messages is `GrantAllSafe`.

## Rank, and why it blocks half of moderation

Roles carry a `rank`. **Smaller is higher.** Every mutating route compares the caller's
rank to the target's:

- Editing or deleting a role with `rank <= your rank` → `NotElevated`.
- Kicking, banning, timing out or renaming a member at or above your rank → `NotElevated`.
- Setting a permission override on a role at or above your rank → `NotElevated`.

Rank is not settable on create — `DataCreateRole.rank` is accepted and ignored, and
`DataEditRole.rank` likewise. Reorder with one call:

```http
PATCH /servers/{server}/roles/ranks
{ "ranks": ["<highest role id>", "<next>", "..."] }
```

The array is the whole ordering, top to bottom. Omit a role and it drops to the bottom.

## Setting a role's permissions

There is **no `permissions` field on create or edit role**. `DataCreateRole` accepts
only `name` (and an ignored `rank`); `DataEditRole` accepts `name`, `colour`, `hoist`,
`icon` and `remove`. Permissions are a separate route:

```http
PUT /servers/{server}/permissions/{role_id}
X-Bot-Token: ...
Content-Type: application/json

{ "permissions": { "allow": 4194304, "deny": 0 } }
```

**The write shape is `{allow, deny}` — but a role reads back as `{a, d}`.** They are two
different types (`Override` vs `OverrideField`) and sending `{a, d}` to this route is a
`422 Unprocessable Entity` with an HTML body, which looks like a broken server rather
than a bad request. This is the single most common way to lose an hour here.

It answers with the whole updated **server** object, not the role.

The caller needs `ManagePermissions` and must itself hold every permission it is
granting (`throw_permission_override`), so a moderator cannot hand out power they do
not have.

**You cannot grant a bit you do not hold in that scope**, and — the trap — you cannot
*remove a deny* on a bit you do not hold either. Denying yourself a permission in a
channel makes the deny irreversible from that account: even clearing the override asks
for the bit being restored. Set every allow first, then apply the deny, and never deny a
bit to `@everyone` that the automating account does not also hold through a role.

Same shape for a channel override, with the channel route:

```http
PUT /channels/{channel}/permissions/{role_id}
{ "permissions": { "allow": 1048576, "deny": 0 } }
```

`role_id` may be the server's `@everyone` role id to override the default for that
channel, but the dedicated route is clearer:

```http
PUT /channels/{channel}/permissions/default
{ "permissions": { "allow": 1048576, "deny": 4194304 } }
```

Same `{allow, deny}` body. Both answer with the updated channel/server document.

## Practical recipes

**A moderator role** — time out and delete messages, no admin:

```bash
python scripts/sloga.py roles create $SERVER --name Moderator
python scripts/sloga.py roles perms $SERVER $ROLE \
  --allow SendMessage,ReadMessageHistory,ManageMessages,TimeoutMembers,KickMembers,ViewAuditLog
```

**A read-only announcements channel** — deny sending for `@everyone`:

```bash
python scripts/sloga.py raw PUT /channels/$CHANNEL/permissions/default \
  '{"permissions":{"allow":1048576,"deny":4194304}}'
```

**Verifying what a member actually has** is a client-side calculation: the API never
returns an effective permission set. Compute it with the algorithm above, or trust the
server's gate and read the resulting `MissingPermission` error, which names the exact
bit that failed.

## Reading the failure

```json
{ "type": "MissingPermission", "permission": "ManageChannel" }
```

That is a 403 with a machine-readable name — better than a bare "forbidden". Two
sibling errors mean something different:

| Error | Meaning |
|---|---|
| `MissingPermission` | you lack a bit; `permission` names it |
| `NotElevated` | you have the bit, but your rank is not above the target |
| `IsBot` | the route is account-only and you authenticated as a bot |
| `CantCreateServers` | server creation is restricted to an allowlist on this deployment |
