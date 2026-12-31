## ADDED Requirements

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
