## Why

Each coding agent writes its own log in its own form, some delete it after a month, and none can be read beside another. We want one record of what every agent did, in a standard form, that stays ours (ARCHITECTURE D2, D3).

## What Changes

- A library and a command, `traces`, that read the logs of Pi, Claude Code and Codex and store them as OpenTelemetry traces.
- A report over the stored traces.
- An export of chosen traces to any OpenTelemetry backend, off until asked for.

Not in this change: receiving traces live from a running agent, scoring answers, a trace viewer, and logs of chat apps.

## Capabilities

### New Capabilities

- `agent-traces`: turning agents' session logs into OpenTelemetry traces, keeping them, reporting on them and exporting them.

## Impact

- The repo's first code (`traces/`) and tests (`tests/`).
