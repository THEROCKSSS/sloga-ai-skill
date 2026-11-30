# Authentication

Sloga has two kinds of credential. They are not interchangeable, and mixing them up is
the most common source of a confusing 401.

| | Bot token | Session token |
|---|---|---|
| Header | `X-Bot-Token` | `X-Session-Token` |
| Represents | one bot account | one human account, one device |
| Created by | Settings → My Bots → Create Bot, or `POST /bots/create` | signing in (`POST /auth/session/login`) |
| Can create servers | no (`IsBot`) | yes |
| Can own servers, be a member | yes | yes |
| Can use `/auth/*`, `/onboard/*`, `/safety/*` | no | yes |
| Typical use | automation, slash commands | scripting an account, admin tooling |

If both are present in a request, the server reads whichever guard matches the route.
Send exactly one.

## Getting a bot token

In the client: **Settings → My Bots → Create Bot**. The response contains the bot's
`_id` and its `token`. That token is shown once; anything holding it can act as the bot.

Over the API, as yourself:

```http
POST /bots/create
X-Session-Token: <your session token>
Content-Type: application/json

{ "name": "my-bot" }
```

Bots get a user account of their own. That account is what appears in a member list,
and its id is the `bot_id` you compare against on incoming interactions.

Limits worth knowing immediately: **5 bots per account** (2 while the account is new),
100 global commands per bot, 100 commands per bot per server.

## Using a token

```bash
curl -s https://app.sloga.gg/api/users/@me \
  -H "X-Bot-Token: $SLOGA_BOT_TOKEN" \
  -H "User-Agent: sloga-ai-skill/1.0"
```

The `User-Agent` header is not optional in practice. The API is fronted by Cloudflare,
which answers **`403 error code: 1010`** to Python's default `Python-urllib/3.x` agent
and other clients that look like a script. Any explicit, honest User-Agent works —
this repository uses `sloga-ai-skill/1.0`. See [08-gotchas.md](08-gotchas.md).

A successful identity check returns a user object:

```json
{
  "_id": "01M8PPFTZ0X2FN90QX4WS890NF",
  "username": "HERMES",
  "discriminator": "6742",
  "bot": { "owner": "01M8PP9M4ZH720VKVM9VGR3797" },
  "relationship": "User",
  "online": false
}
```

`"bot": { "owner": ... }` present means you authenticated as a bot. `online` reflects
whether that bot currently holds a live events connection — see
[05-events.md](05-events.md).

## Session tokens

A session token is issued by signing in and is tied to one device (Sloga lists them
under Settings → Sessions; `GET /auth/session/all`). Use it when the task genuinely
requires a human account: creating servers, account settings, anything under `/auth`,
`/onboard`, `/safety` or `/takedown`.

Do not put a session token in a bot, a repository, or a shared machine. A session
token is a logged-in account.

## Where the credentials live

Never in the repository. This project reads them from the environment:

```bash
export SLOGA_BOT_TOKEN=...        # preferred
export SLOGA_SESSION_TOKEN=...    # when a human account is required
export SLOGA_API_BASE=https://app.sloga.gg/api
```

Keep them in a private env file that is git-ignored, or a secret store. `.gitignore`
in this repository already excludes `.env`.

## Token hygiene

- **Rotate on leak.** Reset the token from the same settings page; the old token stops
  working immediately.
- **The token goes in a header, never a query string.** Query strings land in logs,
  proxies and referrers.
- **Interaction tokens are not credentials.** The `token` inside an
  `InteractionCreate` event is single-use, per-interaction, and expires (15 minutes,
  1 minute for autocomplete). Never log or forward it.
- **A bot's permissions are re-checked when it answers.** A bot kicked mid-interaction
  cannot post the reply. Plan for `MissingPermission` on response, not just on invoke.

## Diagnosing a 401

The server answers 401 with an **HTML page**, not JSON, when the credential is missing
or of the wrong kind:

```html
<title>401 Unauthorized</title>
<p>The request requires user authentication.</p>
```

That HTML body is itself the signal: Rocket's catcher fired because no guard accepted
the request. Check, in order:

1. Is the header name right for the credential? (`X-Bot-Token` vs `X-Session-Token`)
2. Is the route one that bots cannot use? (`/auth/*`, `/onboard/*` → use a session)
3. Is the token still valid? (`GET /users/@me` is the cheapest probe)

A `403` with a JSON body is a different thing — that is a real API answer such as
`{"type":"MissingPermission","permission":"ManageChannel"}`. See
[03-permissions.md](03-permissions.md).
