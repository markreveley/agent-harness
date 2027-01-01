## MODIFIED Requirements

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

#### Scenario: [TRACES-10.5] A prompt sent while Claude Code is at work
- **WHEN** the operator sends Claude Code a prompt before it has finished with the one before
- **THEN** the text is added to the prompt of the run that is going on
- **Test:** `tests/test_prompts.py`

#### Scenario: [TRACES-10.6] Background work that ends
- **WHEN** Claude Code tells the model that work in the background has ended, and the model answers
- **THEN** the answer belongs to the run before it, the notice is not a prompt, and the wait is not part of the answer's time
- **Test:** `tests/test_prompts.py`
