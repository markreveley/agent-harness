# agent-traces Specification

## Purpose
Each coding agent writes a log in its own form, and some delete it. This keeps one record of what every agent did, as OpenTelemetry traces, on the operator's machine and in his hands.

## Requirements

### Requirement: [TRACES-1] A prompt is a trace
For each prompt an agent was given, the library SHALL store one trace: an `invoke_agent` span for the whole run, with a child span for each model response and each tool call in it.

#### Scenario: [TRACES-1.1] A run with one tool call
- **WHEN** a Pi log has one prompt, a response that calls a tool, the result, and a final response
- **THEN** there is one trace with an `invoke_agent` span, two `chat` spans and one `execute_tool` span, each with its start and end time
- **Test:** `tests/test_traces.py`

#### Scenario: [TRACES-1.2] A tool call that failed
- **WHEN** the log marks a tool result as an error
- **THEN** its span has the status Error and an `error.type`, and the run around it is not marked as failed
- **Test:** `tests/test_traces.py`

#### Scenario: [TRACES-1.3] A run cut off
- **WHEN** the log ends before a tool call has a result
- **THEN** the trace holds what the log holds, and the unfinished span is marked as unfinished
- **Test:** `tests/test_traces.py`

#### Scenario: [TRACES-1.4] A subagent
- **WHEN** an agent starts a subagent through a tool call, and the subagent has a log of its own
- **THEN** the subagent's run is in the same trace, under that tool call
- **Test:** `tests/test_traces.py`

### Requirement: [TRACES-2] Every agent reads the same way
Spans SHALL use the names and meanings of one stated release of the OpenTelemetry GenAI conventions, whichever agent wrote the log, and each trace SHALL say which release.

#### Scenario: [TRACES-2.1] Two agents, one query
- **WHEN** Pi and Claude Code each ran a tool that failed
- **THEN** one query on the convention's names finds both
- **Test:** `tests/test_traces.py`

#### Scenario: [TRACES-2.2] Cached tokens
- **WHEN** one agent logs cached tokens apart from input tokens and another counts them in
- **THEN** both have an input count that includes cached tokens, and the cached count beside it
- **Test:** `tests/test_traces.py`

#### Scenario: [TRACES-2.3] Something the conventions have no name for
- **WHEN** a log gives the price of a response
- **THEN** it is stored under a name of the library's own, outside `gen_ai`
- **Test:** `tests/test_traces.py`

### Requirement: [TRACES-3] Rebuilding gives the same traces
The store SHALL be rebuildable from the copied logs alone, and the same log SHALL always give the same trace and span IDs.

#### Scenario: [TRACES-3.1] Built twice
- **WHEN** the store is deleted and built again from the same logs
- **THEN** it holds the same traces with the same IDs
- **Test:** `tests/test_traces.py`

#### Scenario: [TRACES-3.2] A log that grew
- **WHEN** a session goes on after its log was read, and it is read again
- **THEN** the new runs are added and no earlier one is there twice
- **Test:** `tests/test_traces.py`

#### Scenario: [TRACES-3.3] A forked session
- **WHEN** an agent copies earlier prompts and responses into the log of a fork, under a new session ID
- **THEN** each run, each response and its tokens are there once, under the session that had them first
- **Test:** `tests/test_traces.py`

### Requirement: [TRACES-4] Nothing is lost that an agent deletes
The library SHALL copy each log before reading it, and SHALL keep the copy when the agent deletes or shortens its own.

#### Scenario: [TRACES-4.1] A deleted log
- **WHEN** an agent deletes a log that was collected
- **THEN** its traces are still there after a rebuild
- **Test:** `tests/test_traces.py`

#### Scenario: [TRACES-4.2] A log it cannot read
- **WHEN** one log has a form the library does not know
- **THEN** it is reported by name, and every other log is still read
- **Test:** `tests/test_traces.py`

#### Scenario: [TRACES-4.3] One session
- **WHEN** the logs of one session are asked for by its ID
- **THEN** its log and its subagents' are copied and no other, and an ID that has no log is an error
- **Test:** `tests/test_traces.py`

### Requirement: [TRACES-5] Traces leave only on request
The library SHALL send nothing anywhere unless told to, and an export SHALL leave out prompts, replies, tool input and tool output unless told to include them.

#### Scenario: [TRACES-5.1] An export to a backend
- **WHEN** the operator exports a day to an OpenTelemetry endpoint
- **THEN** the backend receives that day's spans, with names, times, models and token counts, and no content
- **Test:** `tests/test_traces.py`

#### Scenario: [TRACES-5.2] An export with content
- **WHEN** the operator asks for content as well, and a tool's output holds an API key in a common form
- **THEN** the content is sent with the key masked
- **Test:** `tests/test_traces.py`

#### Scenario: [TRACES-5.3] No export asked for
- **WHEN** logs are collected, stored and reported on
- **THEN** no network connection is made
- **Test:** `tests/test_traces.py`

#### Scenario: [TRACES-5.4] A backend that refuses
- **WHEN** a backend refuses an export, takes only part of it, or answers with another address
- **THEN** the operator is told what it answered and how many spans were sent, the command fails, and nothing goes to the other address
- **Test:** `tests/test_traces.py`

### Requirement: [TRACES-6] The operator can ask what happened
The command SHALL report on a span of days by agent, and print one run step by step.

#### Scenario: [TRACES-6.1] A week's report
- **WHEN** the operator asks for the last seven days
- **THEN** he sees, for each agent, the runs, tokens, failed tool calls and slowest tool calls, and a price only where the log gave one
- **Test:** `tests/test_traces.py`

#### Scenario: [TRACES-6.2] One run
- **WHEN** the operator names a run
- **THEN** its steps are printed in order, with how long each took and which failed
- **Test:** `tests/test_traces.py`

### Requirement: [TRACES-7] Chats from an app's data export
The command SHALL take the data export of ChatGPT or of the Claude app, keep a copy, and store each prompt in it as a run with the replies to it.

#### Scenario: [TRACES-7.1] A ChatGPT export
- **WHEN** the operator imports the zip that ChatGPT sent him
- **THEN** each chat's prompts are runs, with the replies he last had on screen, and a reply he had made again is not there twice
- **Test:** `tests/test_imports.py`

#### Scenario: [TRACES-7.2] A Claude export
- **WHEN** he imports the export of the Claude app
- **THEN** each chat's prompts are runs, with their replies
- **Test:** `tests/test_imports.py`

#### Scenario: [TRACES-7.3] A newer export
- **WHEN** he imports a later export that repeats earlier chats
- **THEN** each prompt and reply is there once
- **Test:** `tests/test_imports.py`

#### Scenario: [TRACES-7.4] Some other file
- **WHEN** the file holds no chats of either app
- **THEN** the command says so, fails, and keeps nothing
- **Test:** `tests/test_imports.py`

### Requirement: [TRACES-8] Transcripts
The command SHALL take a folder of transcripts in Markdown, and SHALL say which sessions have none.

#### Scenario: [TRACES-8.1] A session with no log
- **WHEN** a transcript is of a session whose log is not there
- **THEN** each prompt in it is a run with its reply, on the day the transcript gives
- **Test:** `tests/test_imports.py`

#### Scenario: [TRACES-8.2] A session with a log
- **WHEN** a transcript names a session whose log is there
- **THEN** the session's runs come from the log alone
- **Test:** `tests/test_imports.py`

#### Scenario: [TRACES-8.3] Not archived
- **WHEN** a folder of transcripts was imported, and the operator asks for a report
- **THEN** it lists the sessions in that time that no transcript names, without subagents' sessions
- **Test:** `tests/test_imports.py`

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
