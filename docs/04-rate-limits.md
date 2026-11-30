# Rate limits

Sloga uses a **fixed-window** limiter: each named bucket allows N calls, then rejects
with `429` until the window replenishes **10 seconds after the first request** in it.
Buckets are independent — burning the message bucket does not touch the server bucket.

## Buckets

| Method | Path pattern | Limit / 10 s |
|---|---|---:|
| any | `/users` | 20 |
| `PATCH` | `/users/:id` | 2 |
| any | `/users/:id/default_avatar` | 255 |
| any | `/bots` | 10 |
| any | `/bots/:id/commands` | 10 |
| any | `/channels` | 15 |
| `POST` | `/channels/:id/messages` | 10 |
| `POST` | `/channels/:id/interactions` | 10 |
| `POST` | `/channels/:id/interactions/autocomplete` | 40 |
| `POST` | `/channels/:id/messages/:id/interact` | 20 |
| any | `/interactions/:id/respond` | 30 |
| any | `/interactions/:id/autocomplete` | 40 |
| any | `/servers` | 5 |
| any | `/auth` | 3 |
| `DELETE` | `/auth` | 255 |
| any | `/safety` | 15 |
| any | `/safety/report` | 3 |
| any | `/swagger` | 100 |
| any | anything else | 20 |

Two of these cause most of the trouble in practice: **`POST /channels/:id/messages` is
10 per 10 s per channel**, so a bot announcing to several channels is fine while one
that streams into a single channel is not; and **`/servers` is 5 per 10 s**, which makes
bulk server creation slow by design.

## Headers

Every response carries the state of its bucket — verified present on
`GET /users/@me`:

| Header | Type | Meaning |
|---|---|---|
| `X-RateLimit-Limit` | number | calls allowed in this bucket |
| `X-RateLimit-Bucket` | string | bucket identifier |
| `X-RateLimit-Remaining` | number | calls left in the current window |
| `X-RateLimit-Reset-After` | number | **milliseconds** until replenishment |

## Handling a 429

Read `X-RateLimit-Reset-After` and sleep that many milliseconds. The header is present
on the 429 itself, so you never have to guess.

**Do not parse the 429 body.** The main API puts the wait in headers only and the body
is explicitly not part of the contract. (The file-upload service is the exception: it
also returns `{"retry_after": <ms>}`.)

The bundled client already does this, with four retries:

```python
# scripts/sloga.py, Client.call()
if exc.code == 429 and attempt <= retries:
    wait = float(detail) / 1000.0      # detail = X-RateLimit-Reset-After
    time.sleep(wait + 0.05)
    continue
```

## Designing around the limits

- **Do not poll.** Use the WebSocket ([05-events.md](05-events.md)) for change
  notification and REST only to act. A bot that polls `/channels/:id/messages` in a
  loop is fighting a 15-per-10 s channel bucket for no reason.
- **Batch reads.** `GET /servers/:id` returns channels, roles and categories in one
  call — cheaper than walking `/channels/:id` per channel.
- **Command registration is its own bucket** (`bot_commands`, 10 per 10 s), so syncing
  100 commands on boot takes about 100 seconds. Reconcile against what already exists
  and PATCH differences instead of delete-and-recreate.
- **Spread multi-channel writes.** Ten channels with one message each is fine; ten
  messages to one channel is not.

## Practical ceilings

With a 10-per-10-s message bucket, one channel sustains about **1 message per second**
before throttling. Autocomplete and interaction responses are much more generous
(40 and 30), which is why interactive bots rarely hit limits while broadcast bots do.
