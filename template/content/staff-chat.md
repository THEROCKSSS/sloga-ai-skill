# Staff

Private channel. Members cannot see this or the rest of the STAFF category.

**What goes where**

- **#staff-chat** — coordination, questions, "can someone look at this"
- **#mod-log** — a plain record of what was done and why. One message per action.
- **#reports** — member reports and the follow-up thread

**Moderation order of escalation**

1. **Timeout** — default first move. Reversible, and it undoes itself.
2. **Kick** — repeat offence after a timeout.
3. **Ban** — evasion, threats, or serious harm. Not for being annoying.

**Always attach a reason.** Every kick, ban and timeout takes one, and it lands in the
server's audit log. Without it, an action six months from now is indistinguishable from a
mistake.

```bash
python scripts/sloga.py members timeout $SERVER $USER 2026-12-01T00:00:00Z --reason "spamming #general"
python scripts/sloga.py servers audit $SERVER --limit 50
```

**What we cannot do.** DMs and supported calls are end-to-end encrypted. We cannot read
them, and no amount of moderation permission changes that. Do not promise a member we
will "check the DMs" — we will not, because we cannot.
