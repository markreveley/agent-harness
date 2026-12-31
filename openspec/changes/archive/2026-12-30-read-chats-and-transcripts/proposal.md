## Why

Much of the operator's work with agents leaves no log on his machine: chats in the ChatGPT and Claude apps, and sessions in the cloud. He has the apps' data exports and a folder of transcripts for those. He also wants to know which sessions he has not archived, and to have `agy` covered when he starts to use it.

## What Changes

- `traces import` takes a ChatGPT or Claude data export, or a folder of transcripts.
- `traces report` lists the sessions that have no transcript, once a folder of transcripts was imported.
- A reader for the logs of Antigravity's command line, `agy`.

## Capabilities

### Modified Capabilities

- `agent-traces`: chats, transcripts and one more agent.

## Impact

- `traces/`: a module for imports, a reader, the report and the command.
