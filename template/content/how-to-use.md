# How to use this hub

Copy-paste examples that were actually run. If something here stops working, post in
`#bug-reports` — the `#roadmap` links to the repo where every rule is written down.

## Ask a question

Post in `#general`, but make it answerable. Include:

- what you are trying to do
- what you already tried
- the error you got, verbatim

"I asked for a workflow and it produced nonsense" gets a shrug. "Llama 3.3 70B through
Ollama returns empty content on a 3-message conversation but works on a 1-message one"
gets an answer.

## Share a prompt that works

`#prompting`, with the prompt in a code block and one line on what it is for. Strip your
API keys and personal data first.

## Start a project or find contributors

`#find-a-team` — three lines:

```
What I am building: one sentence
What I need:         the specific role or skill
What I bring:        what you can offer in return
```

"Looking for a developer" is not a request. "Looking for someone to take the API layer of
a Sloga control panel, I have the data model and the UI mocked" is.

## Report a bug

`#bug-reports`, one post per bug:

```
Expected: what should happen
Actual:   what happened
Steps:    1. 2. 3.
```

A screenshot helps. A screenshot without steps usually does not.

## Run the skill pack yourself

The whole toolchain is standard library — no install step:

```bash
git clone http://192.168.0.190:3000/familiar/sloga-ai-skill
cd sloga-ai-skill
export SLOGA_BOT_TOKEN=...

python scripts/sloga.py me
python scripts/sloga.py servers get <server_id>
python scripts/verify.py --server <id> --channel <id>
```

`scripts/sloga.py --help` lists every verb. If a verb is missing, `raw` covers all 274
routes:

```bash
python scripts/sloga.py raw GET /servers/<id>/audit_log
```

## Build a bot

Start from `examples/minimal_bot.py` — a working bot in about 90 lines: it registers a
slash command, holds the event socket with the keepalive Sloga requires, and answers with
buttons.

The two things that catch everyone:

1. **The server never pings you.** Send a `Ping` every 10–30 seconds or your bot looks
   online with nothing listening.
2. **A bot needs a live socket to receive commands.** REST alone can post, but it will
   never see an interaction.

## Use the emoji and stickers

Type `:` in the composer. The utility set is by FableEV (emoji.gg), CC BY 4.0.

Sounds are on the soundboard in any voice channel — double-click a voice channel to join,
then open the soundboard.
