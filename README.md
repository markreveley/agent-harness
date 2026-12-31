# agent-harness

One developer's setup for working with coding agents: [Pi](https://pi.dev) runs the agents, [Rex](https://www.superlogical.com/rex) is where they are watched and steered, and a small traces library, based on [OpenTelemetry](https://opentelemetry.io), records what they did.

The traces library is built. It reads the logs of Pi, Claude Code, Codex and `agy`, data exports of the ChatGPT and Claude apps, and transcripts:

```bash
bin/traces update    # copy new logs and rebuild the traces
bin/traces report    # what each agent did in the last 7 days
```

[Using `traces`](md/docs/traces.md) has the rest. Setting up Rex and Pi comes next ([`next.md`](next.md)). The parts and the decisions are in [`ARCHITECTURE.md`](md/governance/ARCHITECTURE.md).

| path | holds |
|---|---|
| [`traces/`](traces/), [`bin/traces`](bin/traces) | the traces library and its command |
| [`tests/`](tests/) | its tests, and logs recorded with a scripted model |
| [`openspec/`](openspec/) | what the software does, and each planned change to it |
| [`md/`](md/README.md) | the repo's documents |
| [`AGENTS.md`](AGENTS.md) | working rules for agents and people |
| [`state.md`](state.md) | what is true now |
| [`next.md`](next.md) | what to do next, in order |

Laid out from [repo-template](https://github.com/markreveley/repo-template); last synced in [`md/docs/repo-template-sync.md`](md/docs/repo-template-sync.md).
