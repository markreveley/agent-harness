---
type: handoff
updated: 2026-12-30
---

# Next

> The ordered list of what's next, and nothing else. What is true now is in `state.md`. Change this file with `/update-next` (repo-template R30). A step names an analysis in the archive repo at most in words, never by link (repo-template R40).

1. **(operator)** On your Mac, clone this repo and add a `LOCAL.md` with the line ``Archive repo: `<owner>/<repo>` ``, filled in. The skills read it from there.
2. **(operator)** Set up Rex and Pi: steps 1 to 4 of the [setup plan](md/plans/2026-12-30-rex-pi-setup/rex-pi-setup.md). Report what failed.
3. **(operator)** Read the [design](openspec/changes/add-agent-traces-library/design.md) of the traces library and say whether you accept its decisions 1 (read the logs the agents write) and 2 (keep the traces in SQLite).
4. **(agent)** Carry out the change `add-agent-traces-library`.
5. **(operator)** Work in Rex and Pi for a day (step 5 of the setup plan) and report against its questions.
6. **(agent)** Write what the day showed as a test report in `md/tested/`, and the settings worth keeping in `md/docs/`.
