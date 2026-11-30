---
name: sloga-moderation
description: "Kick, ban, time out and rename Sloga members, read the audit log, and handle reports with a written trail."
version: 1.0.0
---

# Moderation

Use when removing or restricting a member, investigating what happened, or handling a
report.

## The rule that governs everything

**Attach a reason.** It is sent as the `X-Audit-Log-Reason` header, percent-encoded, and
capped at 512 characters. Over the cap the request is refused with
`AuditLogReasonTooLong` *before* anything is written — a good failure, but it means your
reason text must be bounded.

The CLI does the encoding for you:

```bash
python scripts/sloga.py members kick $SERVER $USER --reason "ban evasion in #general"
```

Without `--reason` the action is still recorded, but with no explanation. Six months
later that is indistinguishable from a mistake.

## Timeout — the reversible option

```bash
python scripts/sloga.py members timeout $SERVER $USER 2026-12-01T00:00:00Z \
  --reason "cooling off after flame war"
```

A timeout is an RFC3339 timestamp, maximum **28 days** out. While timed out the member can
read along but cannot post, react or join voice. Internally their effective permissions are
masked to `ALLOW_IN_TIMEOUT`, so it is enforced by the permission engine rather than by
special cases — which is why it reliably stops everything.

Prefer timeout first. It undoes itself.

## Kick and ban

```bash
python scripts/sloga.py members kick $SERVER $USER --reason "..."
python scripts/sloga.py members ban  $SERVER $USER --reason "..."
python scripts/sloga.py members unban $SERVER $USER
python scripts/sloga.py servers bans $SERVER
```

| | Requires | Effect | Reversible |
|---|---|---|---|
| kick | `KickMembers` | removes the member, they can rejoin with an invite | re-invite |
| ban | `BanMembers` | removes and blocks rejoin | `DELETE /servers/{id}/bans/{user}` |
| timeout | `TimeoutMembers` | stays a member, cannot act | expires, or set a past time |

All three require your rank to be strictly above the target's. A moderator cannot kick
another moderator, and cannot touch the owner — `NotElevated`.

## Nicknames and roles

```bash
python scripts/sloga.py members nick  $SERVER $USER "Name (AFK)" --reason "requested"
python scripts/sloga.py members roles $SERVER $USER --roles "$ROLE_A,$ROLE_B"
```

Renaming others needs `ManageNicknames`; assigning roles needs `AssignRoles`. The `roles`
call **replaces** the member's role list — read it first if you are adding rather than
setting.

## Reading the audit log

```bash
python scripts/sloga.py servers audit $SERVER --limit 50
python scripts/sloga.py servers audit $SERVER --type MemberBanAdd --limit 20
```

```http
GET /servers/{server}/audit_log?type=MemberBanAdd&limit=50&before=<id>&user=<id>
```

Action names are CamelCase and specific: `MemberKick`, `MemberBanAdd`, `MemberBanRemove`,
`MemberTimeout`, `MemberTimeoutRemove`, `MemberRoleUpdate`, `MemberUpdate`,
`MessageDelete`, `ChannelCreate`, `ChannelUpdate`, `ChannelDelete`, `RoleCreate`,
`RoleDelete`, `ServerUpdate`. There is no `MemberBan` — it is `MemberBanAdd`.

Requires **`ViewAuditLog`** (bit 14) — a separate permission from `ManageServer`. A role
can read the log without being able to change anything, which is the point: give it to
trusted people who should see the trail but not hold admin.

Each entry carries `action`, `actor`, `target`, `reason`, a `changes` array of
old/new values, and optionally a `channel` or `count`. Filter by action type or by actor.

Actions cover the server, its roles, its channels and its members — role creation and
deletion, channel edits, kicks, bans, timeouts.

## Voice moderation

Server-mute and server-deafen are **member fields**, not a `voice` object:

```bash
python scripts/sloga.py raw PATCH /servers/$SERVER/members/$USER '{"can_publish":false}'   # mute
python scripts/sloga.py raw PATCH /servers/$SERVER/members/$USER '{"can_receive":false}'   # deafen
python scripts/sloga.py raw PATCH /servers/$SERVER/members/$USER '{"voice_channel":"<voice id>"}'  # move
```

`can_publish` needs `MuteMembers`, `can_receive` needs `DeafenMembers`, and moving needs
`MoveMembers`. Moving also has route-level rules about your standing in the source and
destination channels, and it re-syncs the affected members' voice permissions so a role
change takes effect mid-call.

The full editable member surface is `nickname`, `pronouns`, `avatar`, `roles`, `timeout`,
`can_publish`, `can_receive`, `voice_channel`, plus a `remove` array.

## Reports

Members report content with `POST /safety/report`. Handling is a separate system:

```bash
python scripts/sloga.py raw GET  /safety/reports
python scripts/sloga.py raw GET  /safety/reports/$REPORT_ID
python scripts/sloga.py raw POST /safety/reports/$REPORT_ID/status '{"status":"Resolved"}'
```

These are safety-team routes, not server-moderation routes: they need platform
privileges, not `ManageServer`. A server moderator handles reports with kick/ban/timeout
and the audit log, not with `/safety/*`.

## Working pattern

```
1. read     : GET /servers/{id}/members           who is here, roles, join dates
2. check    : rank, roles, whether they are staff
3. act      : timeout (default) -> kick (repeat) -> ban (severe)
4. record   : always with --reason
5. verify   : servers audit --type ... --limit 5
```

Do not skip step 5. An action that silently failed looks the same as one that worked.

## Traps

| Trap | Reality |
|---|---|
| timeout with no expiry format | it needs an RFC3339 timestamp, not a duration |
| timeout longer than 28 days | refused |
| reason with spaces | percent-encode it; `--reason` and the helper header do this |
| 513-character reason | whole request refused with `AuditLogReasonTooLong` |
| kicking someone your rank | `NotElevated` even with `KickMembers` |
| reading the audit log with `ManageServer` only | needs `ViewAuditLog` |
| `members roles` with one id | replaces the entire role list |
