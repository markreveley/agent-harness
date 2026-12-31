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
