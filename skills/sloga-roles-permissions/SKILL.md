---
name: sloga-roles-permissions
description: "Create Sloga roles, grant and deny permission bits, order ranks, and debug MissingPermission or NotElevated."
version: 1.0.0
---

# Roles and permissions

Use when creating roles, granting or revoking capabilities, reordering the hierarchy, or
when a permission you granted is not taking effect.

## Three calls, not one

This is the single biggest difference from Discord:

```bash
# 1. create the role (name only — permissions are NOT part of create)
python scripts/sloga.py roles create $SERVER --name Moderator --colour "#38BDF8" --hoist

# 2. set its permissions (returns the whole updated server object)
python scripts/sloga.py roles perms $SERVER $ROLE --allow ManageMessages,TimeoutMembers

# 3. set its position (whole ordering, highest first)
python scripts/sloga.py roles ranks $SERVER "$ADMIN,$MODERATOR,$MEMBER"
```

`DataCreateRole` takes `name` and a **`rank` that is accepted and ignored**. `DataEditRole`
takes `name`, `colour`, `hoist`, `icon`, `remove` — and no permissions. Both facts are
documented in the model source as deliberate.

## The bits

37 permissions, bits 0–43. The ones you will actually reach for:

| Need | Bits |
|---|---|
| run the server | `ManageChannel` `ManageServer` `ManagePermissions` `ManageRole` |
| moderate people | `KickMembers` `BanMembers` `TimeoutMembers` `ManageNicknames` |
| moderate content | `ManageMessages` `ManageWebhooks` |
| see the paper trail | `ViewAuditLog` |
| post in a channel | `ViewChannel` `ReadMessageHistory` `SendMessage` `SendEmbeds` `UploadFiles` |
| voice | `Connect` `Speak` `Video` `Listen` |
| voice moderation | `MuteMembers` `DeafenMembers` `MoveMembers` |

Full table with values in `docs/03-permissions.md`. Decode anything:

```bash
python scripts/sloga.py perms 9972619416576
python scripts/sloga.py perms default
```

## Allow and deny are separate masks

```http
PUT /servers/{server}/permissions/{role_id}
{ "permissions": { "allow": 4194304, "deny": 137438953472 } }
```

- `allow` — allow mask
- `deny` — deny mask

**Write with `{allow, deny}`. Read back with `{a, d}`.** Sending `{a, d}` to the write
route returns a 422 with an HTML body — it parses as a different type and fails before
reaching the API error layer. This single mismatch costs an afternoon if you meet it
blind.

Resolution order, server-level: `default_permissions`, then each role the member holds
**in rank order highest first**, `perm = (perm | allow) & ~deny`. Later roles win.
Channel-level then applies `@everyone` override, roles again, then the member's own
override.

Practical consequence: **a deny on a higher-ranked role beats an allow on a lower one**,
and a member-specific deny beats everything.

### The grant rule, and the trap under it

You can only hand out bits you hold (`throw_permission_override`). The trap: un-denying
a bit counts as granting it, so **you cannot remove a deny on something you do not
hold**. Deny `SendMessage` to `@everyone` in a channel and the bot doing it can never
take that deny back — even `PATCH /channels/{id}` with `remove: ["DefaultPermissions"]`
asks for the bit being restored.

Two rules follow:

1. Apply every allow **before** the deny.
2. Never deny, at `@everyone`, a bit the automating account only holds through that same
   default. Give it a role with the bit first.

A channel that has already locked out its own bot has to be recreated, or fixed by the
owner in the client.

## Rank

`rank` is an integer where **smaller is higher**. Every mutating route compares ranks and
refuses with `NotElevated` when you are not strictly above the target — even if you hold
the permission bit. The server owner is exempt (they short-circuit to `GrantAllSafe`).

```bash
# full ordering, highest first; omitted roles drop to the bottom
python scripts/sloga.py roles ranks $SERVER "$ADMIN,$MOD,$MEMBER,$BOTS"
```

## Debugging a refusal

Read the error, not the intent:

```json
{ "type": "MissingPermission", "permission": "ManageChannel" }
```

| Error | Means | Fix |
|---|---|---|
| `MissingPermission` | you lack that exact bit | grant it to your role, or use a role that has it |
| `NotElevated` | you have the bit but your rank is not above the target | move your role up, or target something lower |
| `IsBot` | the route is account-only | use a session token |
| `NotFound` | the role id is wrong, or not in that server | re-read `GET /servers/{id}` |

`MissingPermission` names the bit — that is the whole diagnosis. Do not guess.

Common traps:

- **Granting a bit you do not hold.** `throw_permission_override` refuses it, so a
  moderator cannot escalate. The error is still `MissingPermission`, naming the bit you
  tried to grant.
- **Editing a role at or above your own rank.** `NotElevated`, even as the role's author.
- **Expecting `permissions` on the created role.** It comes back empty until you call the
  permissions route.
- **Assuming `ViewAuditLog` comes with `ManageServer`.** It does not; it is bit 14 and
  separate. Verified against the live server.

## Recipes

**Moderator** — can enforce, cannot restructure:

```bash
python scripts/sloga.py roles create $SERVER --name Moderator --colour "#38BDF8" --hoist
python scripts/sloga.py roles perms $SERVER $ROLE \
  --allow KickMembers,TimeoutMembers,ManageNicknames,ViewAuditLog,ManageMessages
```

**Read-only lurker** — sees everything, posts nowhere:

```bash
python scripts/sloga.py roles perms $SERVER $ROLE \
  --deny SendMessage,SendEmbeds,UploadFiles,React
```

**Bot role** — automation without administration:

```bash
python scripts/sloga.py roles perms $SERVER $ROLE \
  --allow SendEmbeds,UploadFiles,React,ManageMessages,ReadMessageHistory
```

**Lock a channel to one role**: deny `ViewChannel` for `@everyone` on the channel, allow
it for the role — see `sloga-channels`.

## Verify

```bash
python scripts/sloga.py roles list $SERVER        # every role with allow/deny
python scripts/sloga.py roles get  $SERVER $ROLE
```

`roles list` prints ids, names, ranks and both masks. If a mask looks wrong, decode it
with `perms` rather than eyeballing an integer.

The API never returns an *effective* permission set for a member — you either compute it
with the algorithm above or infer it from a `MissingPermission` refusal. Do not claim a
member "has" a permission without one of those two.
