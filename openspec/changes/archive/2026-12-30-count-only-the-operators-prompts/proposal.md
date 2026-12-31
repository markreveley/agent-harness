## Why

The first report over the operator's own logs counted things he never asked for as his prompts: commands Claude Code handles itself, its notes to the model, and Codex's reviews of its own work. It also showed `agy` with more cached tokens than input.

## What Changes

- What an agent's program wrote in the operator's place is not a run unless the agent answered it, and is left out of a prompt's text.
- Sessions Codex starts for itself count as subagents.
- `agy`'s input count includes its cached tokens, as for every agent.
- A transcript's runs show only their day.

## Capabilities

### Modified Capabilities

- `agent-traces`: what counts as a prompt.

## Impact

- The readers, the view `runs` (a new column, `subagent`) and the report.
