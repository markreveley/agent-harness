## Context

ARCHITECTURE D2 and D3 are accepted: the library is ours, and its traces are OpenTelemetry. The decisions below are **proposed** and wait for the operator. A prototype outside this repo already reads the three agents' logs into tables of its own; its readers and their tests are the starting point.

## Goals / Non-Goals

**Goals:** one form for every agent; a record that survives the agents' clean-up; a way out to any OpenTelemetry backend.

**Non-Goals:** watching agents live (Rex does), scoring, a web page.

## Decisions

1. **Read the logs; don't ask the agents to export.** Claude Code and Codex can export OpenTelemetry themselves, but under names of their own, only while an exporter is set up, and with content off by default. A log is there for every session, set up or not, and can be read again later. Receiving live spans can be added as a change of its own.
2. **SQLite, one row per span.** One file, nothing to run, and easy to query. Alternative: a self-hosted backend, which means running several services for one person. The export covers wanting one later.
3. **The convention's names in one place.** One module maps the library's terms to GenAI conventions v0.1.0. Every name in that release is still marked Development. When a release renames something, that module changes and the store is rebuilt.
4. **Python, standard library only.** It runs anywhere without an install step, and the prototype is in it. Exporting then means writing OTLP as JSON over HTTP ourselves, a small and stable format. Alternative: the OpenTelemetry SDK, which is made for a program recording itself as it runs, and not for past runs with IDs of our choosing.
5. **IDs from content.** A trace ID is a hash of the agent, the session and the prompt's own ID in the log; a span ID adds the response's or tool call's ID.

## Risks / Trade-offs

- The logs' forms are not documented and change without notice. Each reader is kept apart, is tested on a log recorded from the real program with a scripted model, and reports what it can't read.
- A log may lack the time a response started. The span then starts when the step before it ended, and says that the time was worked out.

## Open Questions

- Should a subagent's run be a child of the call that started it, or a trace linked to it? It depends on whether each agent's log names that call; to be checked in the logs when the work starts.
