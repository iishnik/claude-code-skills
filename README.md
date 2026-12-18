# claude-code-skills

Two [Claude Code skills](https://docs.claude.com/en/docs/claude-code/skills) for running AI agents unattended without waking up to a mess. They come from running a fleet of scheduled agents in production: every rule here exists because something broke without it.

| Skill | Use it when | What it prevents |
|---|---|---|
| [`autonomous-loop-check`](skills/autonomous-loop-check/SKILL.md) | before you put any agent or daemon on a schedule | infinite retries, bursts, duplicate daemons, "stopped" loops that keep acting |
| [`approval-ledger`](skills/approval-ledger/SKILL.md) | anything leaves the system: posts, messages, orders | the same post going out three times; sending a text nobody approved |

## The problem

Agents that run while you sleep fail differently from agents you watch. There is nobody to notice the second identical post, the 40 messages in a minute, or the test an agent deleted to make the build green. Prompts alone do not fix this: the guarantees have to live in code and in checklists the agent runs before it starts.

## How they work

Each skill is a `SKILL.md` with a trigger description (Claude loads it when the task matches) and a short, concrete procedure. `approval-ledger` ships tested reference code you can copy:

- [`approval-ledger/ledger.py`](skills/approval-ledger/ledger.py): approval bound to the text hash, an atomic SQLite claim so each approved version is sent at most once even with racing senders, and an `unknown` state that is never retried automatically.

The two skills work as a pair: a loop that posts needs `autonomous-loop-check` for limits and `approval-ledger` for idempotency.

## Quickstart (1 minute)

```bash
git clone https://github.com/iishnik/claude-code-skills
mkdir -p ~/.claude/skills
cp -R claude-code-skills/skills/* ~/.claude/skills/
```

Start Claude Code and ask, for example, "check this loop before I put it on cron". The `autonomous-loop-check` skill loads and returns an eight-row yes/no table.

## Tests

From the directory where you ran the clone command, run the suite in a virtual environment. The tests use local files and SQLite. They do not send messages.

```bash
cd claude-code-skills
python3 -m venv .venv
.venv/bin/python -m pip install "pytest>=8"
.venv/bin/python -m pytest -q
```

Tests check every skill's frontmatter, that all text is English and every Python block parses, and run the reference code (including an eight-thread race on the send claim).

## License

MIT
