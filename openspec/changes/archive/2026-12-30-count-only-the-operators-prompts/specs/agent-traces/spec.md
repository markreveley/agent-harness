## ADDED Requirements

### Requirement: [TRACES-10] Only the operator's prompts are his
The report SHALL count as the operator's runs only what he asked an agent to do, and SHALL show a prompt as he typed it.

#### Scenario: [TRACES-10.1] A command the agent's program handles itself
- **WHEN** the operator runs a shell command from Claude Code's prompt, or one of its commands that the model never sees
- **THEN** there is no run for it
- **Test:** `tests/test_prompts.py`

#### Scenario: [TRACES-10.2] A command the model answers
- **WHEN** he runs a command such as `/end` that the model carries out
- **THEN** there is a run, and its prompt reads as he typed it
- **Test:** `tests/test_prompts.py`

#### Scenario: [TRACES-10.3] Notes from the agent's program
- **WHEN** Claude Code puts a note to the model in front of the operator's prompt
- **THEN** the prompt is stored without the note
- **Test:** `tests/test_prompts.py`

#### Scenario: [TRACES-10.4] An agent that reviews its own work
- **WHEN** Codex starts a session of its own to review what it is about to do
- **THEN** its runs count as subagents' and the session is not listed as one without a transcript
- **Test:** `tests/test_prompts.py`

## MODIFIED Requirements

### Requirement: [TRACES-9] Antigravity's command line
The library SHALL read the logs of `agy` as it reads the others.

#### Scenario: [TRACES-9.1] A run with a failed command
- **WHEN** a log of `agy` has a prompt, a response that runs a command, and the command's error
- **THEN** there is a run with a response and a failed tool call, with the times the log gives
- **Test:** `tests/test_imports.py`

#### Scenario: [TRACES-9.2] Cached tokens
- **WHEN** a log of `agy` gives cached tokens beside the input tokens
- **THEN** the input count stored is the sum of both
- **Test:** `tests/test_prompts.py`
