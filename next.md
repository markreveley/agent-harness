---
type: handoff
updated: 2026-12-30
---

# Next

> The ordered list of what's next, and nothing else. What is true now is in `state.md`. Change this file with `/update-next` (repo-template R30). A step names an analysis in the archive repo at most in words, never by link (repo-template R40).

1. **(operator)** On your Mac, clone this repo and add a `LOCAL.md` with the line ``Archive repo: `<owner>/<repo>` ``, filled in. The skills read it from there.
2. **(operator)** Set up Rex and Pi: steps 1 to 4 of the [setup plan](md/plans/2026-12-30-rex-pi-setup/rex-pi-setup.md). Report what failed.
3. **(operator)** On your Mac, run `bin/traces update` and `bin/traces report` ([guide](md/docs/traces.md)). Report any log it couldn't read and any number that looks wrong: it has not yet read a month of real logs.
4. **(agent)** Fix what that showed.
5. **(operator)** Work in Rex and Pi for a day (step 5 of the setup plan) and report against its questions.
6. **(agent)** Write what the day showed as a test report in `md/tested/`, and the settings worth keeping in `md/docs/`.
