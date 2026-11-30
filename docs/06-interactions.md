# Interactions: slash commands, buttons and forms

An interaction is one exchange: a user runs a command, clicks a button or submits a
form, and the bot answers **once**.

```
1. user acts in a channel the bot is in
2. server creates the interaction, sends InteractionCreate to that bot only
3. bot answers by id, within the window, exactly once
```

## Registering a command

```http
POST /bots/{bot_id}/commands
X-Bot-Token: ...
Content-Type: application/json

{
  "name": "8ball",
  "description": "Ask the magic 8-ball a question",
  "options": [
    { "name": "question", "description": "Your yes/no question",
      "kind": "String", "required": true }
  ]
}
```

Register with the bot's **own** token on startup and reconcile against
`GET /bots/{bot_id}/commands`. Re-registering an existing name is an error — list,
then `PATCH` the differences.

| Field | Rule |
|---|---|
| `name` | 1–32 chars, `^[a-z0-9_-]+$` |
| `description` | 1–100 chars |
| `server` | optional; omit for global, set for one-server scope |
| `options` | up to 10 |

Option fields: `name` (same charset, unique within the command), `description` (1–100),
`kind` (`String`, `Integer`, `Boolean`, `User`, `Channel`), `required`, `choices`
(≤ 25, `String`/`Integer` only), `autocomplete` (boolean).

Values arrive as **strings** regardless of kind, but the server validates them first —
an `Integer` really is an integer, a `Boolean` is `"true"`/`"false"`, `User` and
`Channel` are ids.

An option cannot use both `choices` and `autocomplete`.

## Receiving

```json
{
  "type": "InteractionCreate",
  "interaction": {
    "_id": "01ABC...",
    "kind": "Command",
    "channel_id": "01ABC...",
    "user_id": "01ABC...",
    "bot_id": "01ABC...",
    "command_id": "01ABC...",
    "command_name": "8ball",
    "options": { "question": "will it work" },
    "token": "..."
  }
}
```

On the EventV1 envelope the interaction is nested under `interaction` — read
`event["interaction"]`, not the event itself.

| Field | Present for |
|---|---|
| `kind` | always: `Command`, `Component`, `Autocomplete`, `ModalSubmit` |
| `options` | Command, ModalSubmit |
| `custom_id` | Component, ModalSubmit |
| `values` | Component (dropdowns) |
| `message_id` | Component |
| `focused_option` | Autocomplete |

## Responding

```http
POST /interactions/{interaction_id}/respond
X-Bot-Token: ...

{ "token": "the token from the event", "content": "Signs point to yes." }
```

**Both credentials are required.** The header proves which bot you are; the body token
proves you are answering *this* interaction. The response returns the created message,
which is how you learn your own message id.

Three hard rules:

- **15 minutes**, then the interaction expires and the token is dead.
- **Once.** The slot is claimed atomically; a second attempt fails with
  `InteractionAlreadyResponded`, including when two of your workers race.
- **Permissions are re-checked at response time.** A bot kicked mid-exchange cannot post.

### Private replies

```json
{ "token": "...", "content": "Only you can see this.", "ephemeral": true }
```

Ephemeral replies are never stored — delivered to that user's client and gone on
reload. They cannot be combined with `edit` or with components.

## Buttons and dropdowns

```json
{
  "token": "...",
  "content": "Are you sure?",
  "components": [
    { "components": [
        { "type": "Button", "custom_id": "yes", "label": "Yes", "style": "Danger" },
        { "type": "Button", "custom_id": "no",  "label": "No",  "style": "Secondary" }
    ]}
  ]
}
```

Button styles: `Primary`, `Secondary`, `Success`, `Danger`.

Dropdown — must be alone in its row:

```json
{ "type": "StringSelect", "custom_id": "pick_colour", "placeholder": "Choose a colour",
  "options": [ { "label": "Red", "value": "r" }, { "label": "Blue", "value": "b" } ] }
```

| Limit | Value |
|---|---:|
| rows per message | 5 |
| buttons per row | 5 |
| dropdowns per row | 1 |
| options per dropdown | 25 |
| `custom_id` length | 64 |
| button label length | 80 |

`custom_id` must be unique across the whole message. **Only bots may attach
components** — the ordinary send route rejects them.

### Retiring a one-shot flow

Answer a `Component` interaction with `edit: true` to rewrite the message the component
lives on:

```json
{ "token": "...", "content": "Confirmed.", "components": [], "edit": true }
```

An empty `components` array removes the buttons. This is the **only** way to change a
message's components — the ordinary message edit route handles content and embeds only.

## Autocomplete

Options registered with `autocomplete: true` get suggestions requested while the user
types. The values in `options` are **partial by definition** and are not type-validated
— expect half-written words and a lone `-` in a number field.

```http
POST /interactions/{interaction_id}/autocomplete
{ "token": "...", "choices": [ { "name": "Blue Monday", "value": "track_1" } ] }
```

At most 25 choices; an empty list is a valid "nothing matched". Autocomplete
interactions expire after **one minute**, not fifteen.

## Forms (modals)

```http
POST /interactions/{interaction_id}/modal
{
  "token": "...",
  "modal": {
    "custom_id": "report",
    "title": "Report a problem",
    "inputs": [
      { "custom_id": "summary", "label": "What happened?", "style": "Short",
        "required": true, "max_length": 100 },
      { "custom_id": "detail", "label": "Any details", "style": "Paragraph",
        "placeholder": "Optional" }
    ]
  }
}
```

Input styles `Short` and `Paragraph`; up to 5 inputs with optional `required`,
`min_length`, `max_length`, `placeholder`, `value`.

Opening a form **uses up** the interaction's single response — it is an alternative to
replying, not an addition.

The call returns `{"interaction_id": "01XYZ..."}`, the id the completed submission will
arrive under. When the user submits:

```json
{ "type": "InteractionCreate", "interaction": {
  "_id": "01XYZ...", "kind": "ModalSubmit", "custom_id": "report",
  "options": { "summary": "the button did nothing", "detail": "" },
  "token": "..." } }
```

Every declared field is present; a blank one arrives as `""`. **The original command's
options do not carry over** — a submission holds the form's fields and nothing else.
Keep what you need keyed by the id the modal call returned.

A form cannot be opened from a form submission. For multi-step flows, post a message
with a button and let the user choose to continue.

## Where interactions do not work

Direct messages, saved messages and forum containers. This is structural: a bot can
never be a silent third party to a private conversation, and conversations that may be
end-to-end encrypted have no usable interaction path. The client hides the `/` picker
there and the server refuses regardless.

In servers and groups the bot must actually be present.

## Errors

| Error | Meaning |
|---|---|
| `BotOffline` | the bot has no live socket, so nothing would answer |
| `InteractionExpired` | past the window |
| `InteractionAlreadyResponded` | the single response slot is used |
| `IsNotBot` | only bots respond to interactions |
| `NotFound` | unknown interaction, or one addressed to a different bot |
| `InvalidOperation` | wrong kind of response for this interaction |
| `FailedValidation` | payload broke one of the limits above |

`BotOffline` is the one that surprises people: **invoking a command requires a live
WebSocket connection**, because the interaction is delivered over it. A bot that only
makes REST calls cannot receive commands.

## Limits

| Limit | Value |
|---|---:|
| bots per account | 5 (2 while new) |
| global commands per bot | 100 |
| commands per bot per server | 100 |
| time to respond | 15 min (1 min autocomplete) |
| responses per interaction | 1 |
