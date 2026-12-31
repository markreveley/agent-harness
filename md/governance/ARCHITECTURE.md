# agent-harness: architecture

> Status: draft v1 · 2026-12-30 · the target; the traces library is built, and Rex and Pi are set up but not used for a day's work

## 1. Thesis

A harness for one developer, made of tools that already exist wherever they do, with our own code only where owning it matters: the record of what the agents did.

## 2. Parts

| part | does | whose |
|---|---|---|
| Rex | shows every agent, says which one needs the operator, and lets him type into any of them; keeps them running when no window is open | Superlogical, closed source |
| Pi | runs the main agent: the model loop, the tools, the session | Earendil, MIT |
| `rex-pack` (optional) | lets the main agent hand work to Claude Code, Codex or Pi in panes of their own | independent, open source |
| Traces library | turns the logs the agents write into OpenTelemetry spans, keeps them, and answers questions about them | ours, [`traces/`](../../traces/); what it does is in [its spec](../../openspec/specs/agent-traces/spec.md) |

## 3. Flow

1. The operator works with Pi in a Rex pane. Pi reports its state (working, blocked, done) to Rex.
2. Pi starts other panes for tests, servers and other agents, and reads them through the `rex` command.
3. Each agent writes its own session log to disk, as it does already.
4. The traces library copies the logs, turns them into spans and stores them. Reports read the store.
5. If the operator wants a trace viewer, the same spans are sent to one, such as Langfuse.

## 4. Boundaries and invariants

- **Rex holds no history and the traces library holds no live state.** Rex says who needs the operator now; the library says what happened.
- **The agents' logs are the source.** The spans are derived from them and can be thrown away and rebuilt.
- **Nothing leaves the machine unless the operator sends it.**
- **An agent never depends on tracing.** If the library is broken or absent, the agents work as before.

## 5. Decisions

### D1. Rex to watch and steer, Pi to run the agents
*accepted · 2026-12-30*

Pi reports its state to Rex by itself, resumes its session when Rex restarts, works with many model providers, and is changed through extensions rather than by forking it. Considered: LangGraph (for workflows with fixed steps; it needs a bridge of our own to Rex), a harness on Jido (an agent runtime we would have to build), and T3 Code in place of Rex (better for reviewing diffs and for phones; less scriptable, and it can still run Pi, so the choice can be undone cheaply).

### D2. A traces library of our own
*built · 2026-12-30*

It covers every agent we use in one form, keeps private logs on the operator's machine, and is small, because the agents already write complete logs. Considered: Langfuse and LangSmith. They add scoring, comparisons and sharing, which one person does not need yet; D3 leaves the way to them open.

### D3. Traces are OpenTelemetry
*built · 2026-12-30*

The library's traces are OpenTelemetry spans, named by its GenAI conventions, and not a format of our own. Any OpenTelemetry backend can then take them, and other tools' spans can be read beside them. The cost is that the conventions are not stable; because spans are rebuilt from the logs, a rename means a rebuild and not a migration.

### D4. The traces library is Python, standard library only
*built · 2026-12-30*

It runs on any machine with Python and has nothing to install or keep up to date. Exporting then means writing OTLP as JSON over HTTP ourselves, a small and stable format. Considered: the OpenTelemetry SDK, which is made for a program recording itself as it runs, and not for past runs with IDs of our choosing.

### D5. Trace IDs come from the log
*built · 2026-12-30*

A trace ID is a hash of the agent and the ID the log gives the prompt's own record; a span ID uses the response's or tool call's ID. The same log then always gives the same IDs, so rebuilding or reading a log twice never doubles anything. The session is left out, because a fork copies earlier prompts under a new session ID, and they would be counted again. Considered: random IDs, the usual way, which would make every rebuild a new set of traces.

### D6. The library reads the logs the agents write
*built · 2026-12-30*

A log is there for every session, set up or not, and can be read again later. Considered: having each agent export OpenTelemetry as it runs, which Claude Code and Codex can. They do it under names of their own, only while an exporter is set up, and without content unless told. It can be added later beside the logs.

### D7. Traces are kept in SQLite, and the logs as files
*built · 2026-12-30*

One file with a row for each span, nothing to run, and quick to query. It is made from the copied logs and never edited or committed. Considered: git alone, as for transcripts, where every question means reading every log again; and a self-hosted backend, which means running several services for one person.
