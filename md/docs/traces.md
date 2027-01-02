# Using `traces`

`traces` keeps what Pi, Claude Code, Codex and `agy` did on this machine, as OpenTelemetry traces, and answers questions about it. It needs Python 3.9 or later and nothing else.

```bash
bin/traces update              # copy new logs and rebuild the traces
bin/traces report              # the last 7 days: runs, tokens, failures, slowest calls
bin/traces report --days 30
bin/traces show 816a2620       # one run, step by step; `report` lists the IDs
```

To run it from anywhere, link it into a folder on your path: `ln -s "$PWD/bin/traces" ~/.local/bin/traces`.

Claude Code deletes its logs after 30 days by default, so run `update` more often than that.

## Chats and transcripts

Work that leaves no log on this machine can be added:

```bash
bin/traces import ~/Downloads/export.zip   # the data export of ChatGPT or the Claude app, as you got it
bin/traces import ~/notes/transcripts      # a folder of transcripts in Markdown, its subfolders included
```

- **A transcript** starts with `# <title>: Conversation Transcript` or with `type: thread` in its frontmatter, and has a heading such as `## User` or `## Claude` for each turn. Only the day of a turn is taken from it.
- A line `- session: <ID>` ties it to that session. If the session's log is here too, the log is used and nothing is there twice.
- Once a folder was imported, `report` also lists the sessions that have no transcript. Import the folder again to bring it up to date.

## Where things are kept

In `~/.agent-traces`, or the folder in `$AGENT_TRACES`, or the one given before the command with `--store`:

- `raw/`: the logs, exactly as the agents wrote them, and what was imported. **This is what to back up.** It holds whole prompts and tool output, secrets included, so keep it private.
- `traces.db`: the traces, rebuilt from `raw/` each time. Delete it freely. Keys in common forms are masked in it; other secrets are not recognised.

## Asking your own questions

`traces.db` is SQLite, with a view for each kind of span: `runs`, `responses` and `calls`. For the tools that fail most:

```bash
sqlite3 ~/.agent-traces/traces.db "SELECT agent, tool, COUNT(*), SUM(failed) FROM calls GROUP BY 1, 2 ORDER BY 4 DESC"
```

The table `spans` has every span with its attributes under OpenTelemetry's names, and `problems` lists what couldn't be read.

## Sending traces to a viewer

Any backend that takes OTLP as JSON over HTTP will do. Nothing is sent unless you run this:

```bash
bin/traces export --endpoint http://localhost:4318 --days 7
```

Choose what to send with `--day 2026-12-30`, `--days N` or `--run ID`. A key goes in the environment, not on the command line: `OTEL_EXPORTER_OTLP_HEADERS="Authorization=Bearer%20..."`.

Without `--content`, only names, times, models, token counts, prices and IDs are sent. With it, prompts, replies, tool input and output, folders and branches are sent too, with common forms of keys masked.

## Limits

- A log doesn't always say when a response started. Its start is then the end of the step before, and the span has `agent_traces.start_estimated`.
- A tool call's time includes waiting for your approval, except in Pi, which logs how long the tool itself ran. A call you refuse counts as failed in every agent, and in Pi its time is then how long you took to answer.
- A run in Claude Code that left work in the background lasts until the answer to the last notice about it, the wait included.
- Only Pi logs a price, and chats and transcripts have no token counts.
- `agy`'s reader was written without a real log to try it on, and has since read two.
- A command that starts something long, or a laptop that sleeps, makes a tool call look slow: the time is the clock's.
- When an agent changes the form of its log, `update` names the logs it couldn't read. A smaller change can pass unnoticed.

## When the conventions change

The OpenTelemetry names are all in `traces/conventions.py`, taken from the GenAI conventions v0.1.0. To move to a later release, change that file and run `bin/traces build`.
