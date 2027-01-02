---
type: handoff
updated: 2027-01-01
---

# State

> What is true now, and nothing else: no history (git has it) and no next steps (repo-template R30). `/end` rewrites this file (repo-template R30).

## Now

- The traces library is built ([spec](openspec/specs/agent-traces/spec.md), [guide](md/docs/traces.md)): it reads the logs of Claude Code, Codex, Pi and `agy`, ChatGPT and Claude data exports, and transcripts, and its tests pass. Every decision in [ARCHITECTURE](md/governance/ARCHITECTURE.md) is accepted.
- Rex, Pi and the traces command work together on the operator's Mac ([report](md/tested/2026-12-30-2220-setup.md)). They have not been used for a day's work.
- Checked by hand: an export with content to the OpenTelemetry Collector 0.167.0 arrived complete and unchanged. The report over all the operator's logs (Claude Code, Codex, Pi and `agy`) was read through with him, and what it counted wrongly is fixed. Not checked: a real data export of ChatGPT or the Claude app, and a trace viewer.
- `rex-pack` has not been run. Whether work on music uses this harness is not decided.

## Environment facts

- Checked by running Pi 1.12.0: in a terminal it reports its status by OSC 7501, the protocol Rex reads. In RPC mode it reports nothing, so an agent to be seen in Rex runs in a pane of its own.
- Pi does not ask before it runs a command. Its example extension `permission-gate.ts`, copied to `~/.pi/agent/extensions/`, was seen to stop `rm -rf`. It knows only `rm -r`, `sudo` and `chmod`/`chown 777`.
- Pi, Claude Code and Codex each write a log of every session to disk. Claude Code deletes its own after 30 days by default (`cleanupPeriodDays`).
- The OpenTelemetry GenAI conventions are at v0.1.0, status Development: names still change between releases. In v0.1.0 `gen_ai.usage.input_tokens` includes cached tokens, and the cache-write count is `gen_ai.usage.cache_write.input_tokens`.
- Claude Code and Codex can export OpenTelemetry themselves (Claude Code's traces are in beta). Their span names are their own and only partly follow the GenAI conventions.
- `rex-pack` 1.2.0 needs Node 26.15.1 or later and officially supports Apple Silicon Macs only.
