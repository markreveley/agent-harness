---
type: handoff
updated: 2026-12-30
---

# State

> What is true now, and nothing else: no history (git has it) and no next steps (`next.md`). `/end` rewrites this file (repo-template R30).

## Now

- Nothing is built. The repo holds the architecture, the plan for setting up Rex and Pi, and one open OpenSpec change, `add-agent-traces-library`.
- Accepted: Rex with Pi, and a traces library of our own based on OpenTelemetry ([ARCHITECTURE](md/governance/ARCHITECTURE.md) D1 to D3), written in Python with no dependencies (D4), with trace IDs taken from the log (D5). Decisions 1 and 2 of the change's design are proposed, not accepted.
- Pi, Rex and `rex-pack` have not been run together. Whether work on music uses this harness is not decided.

## Environment facts

- Checked by running Pi 1.12.0: in a terminal it reports its status by OSC 7501, the protocol Rex reads. In RPC mode it reports nothing, so an agent to be seen in Rex runs in a pane of its own.
- Pi does not ask before it runs a command. Its example extensions `permission-gate.ts` and `git-checkpoint.ts` are starting points.
- Pi, Claude Code and Codex each write a log of every session to disk. Claude Code deletes its own after 30 days by default (`cleanupPeriodDays`).
- The OpenTelemetry GenAI conventions are at v0.1.0, status Development: names still change between releases. In v0.1.0 `gen_ai.usage.input_tokens` includes cached tokens, and the cache-write count is `gen_ai.usage.cache_write.input_tokens`.
- Claude Code and Codex can export OpenTelemetry themselves (Claude Code's traces are in beta). Their span names are their own and only partly follow the GenAI conventions.
- `rex-pack` 1.2.0 needs Node 26.15.1 or later and officially supports Apple Silicon Macs only.
