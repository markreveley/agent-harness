## Context

ARCHITECTURE D2 and D3 are accepted: the library is ours, and its traces are OpenTelemetry. The operator accepted decisions 1, 2, 4 and 5; 3 is the agent's, since it can be changed later without loss. A prototype outside this repo already reads the three agents' logs into tables of its own; its readers and their tests are the starting point.

## Goals / Non-Goals

**Goals:** one form for every agent; a record that survives the agents' clean-up; a way out to any OpenTelemetry backend.

**Non-Goals:** watching agents live (Rex does), scoring, a web page.

## Decisions

1. **Read the logs; don't ask the agents to export.** Accepted: ARCHITECTURE D6.
2. **SQLite, one row per span.** Accepted: ARCHITECTURE D7.
3. **The convention's names in one place.** One module maps the library's terms to GenAI conventions v0.1.0. Every name in that release is still marked Development. When a release renames something, that module changes and the store is rebuilt.
4. **Python, standard library only.** Accepted: ARCHITECTURE D4.
5. **IDs from content.** Accepted: ARCHITECTURE D5.

## Risks / Trade-offs

- The logs' forms are not documented and change without notice. Each reader is kept apart, is tested on a log recorded from the real program with a scripted model, and reports what it can't read.
- A log may lack the time a response started. The span then starts when the step before it ended, and says that the time was worked out.

## Settled while building

- **A subagent's run is in its parent's trace, under the call that started it.** The logs name that call: Claude Code in a small file beside the subagent's log, and Codex in the result of `spawn_agent`. Pi has no subagents of its own.
- **The session is not part of an ID.** A fork by Claude Code gives the prompts it copies a new session ID and a new prompt ID; only each record's own ID stays. ARCHITECTURE D5 says so.
- **Content is kept apart from the rest of a span,** in a column of its own, so an export without content leaves it out whole. The working folder and the branch count as content.
