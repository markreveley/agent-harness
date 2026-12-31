# Plan: Rex and Pi for daily development

> Status: in progress · 2026-12-30 · steps 1 to 4 are done

Get one real working day out of Rex and Pi, and find out what is missing. It rests on [ARCHITECTURE](../../governance/ARCHITECTURE.md) D1.

## Steps

1. **Install.** Rex from [superlogical.com/rex](https://www.superlogical.com/rex), then:

   ```sh
   npm install -g --ignore-scripts @earendil-works/pi-coding-agent   # needs Node 22.19 or later
   rex skill setup --agent pi
   ```

2. **Sign in.** Start `pi` in a Rex pane and sign in to a model provider with `/login`.
3. **Check the link between them.** Give Pi a small task. Its Rex tab should show it working and then done. Then ask it to run a command in another pane and tell you the output.
4. **Limit what Pi can do** (D1 below). Do this before giving it real work:

   ```sh
   mkdir -p ~/.pi/agent/extensions
   cp "$(npm root -g)/@earendil-works/pi-coding-agent/examples/extensions/permission-gate.ts" ~/.pi/agent/extensions/
   ```

5. **Use it for a day** on a real task in a real repo, and answer the questions below.
6. **Only if the day calls for several agents at once:** install `rex-pack` (`npm install -g rex-pack && rex-pack install-skill && rex-pack doctor`) and give one worker a task in its own worktree.

## Questions the day should answer

- Did Rex say that an agent needed you, or did you find out by looking?
- What did you leave Rex to do? Reviewing diffs is the likely one.
- Did you miss being asked before Pi acted, or being able to undo a turn?
- After closing and reopening Rex, did Pi come back in the same conversation?
- Did anything send you back to the tool you used before?

To compare fairly, do a task of the same kind in T3 Code on another day.

## Decisions

- **D1 (proposed).** Pi starts with its `permission-gate` example extension, which asks before `rm -r`, `sudo` and `chmod`/`chown 777` and lets everything else through, and works in a git worktree. A container is safer, and slower to set up; it is worth it for work left running unattended.
