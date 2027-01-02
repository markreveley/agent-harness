## Why

The reader of Claude Code's logs left out prompts the operator sent while it was at work, and counted its notices that background work had ended as prompts of his.

## What Changes

- A prompt sent while Claude Code is at work is added to the prompt of the run that is going on, as it is for Codex.
- A notice that background work has ended starts no run: the answer to it belongs to the run before.

## Capabilities

### Modified Capabilities

- `agent-traces`: what counts as a prompt.

## Impact

- The Claude Code reader. Reports show fewer runs, and a run with background work lasts until the answer to its last notice. `bin/traces build` applies this to logs already collected.
