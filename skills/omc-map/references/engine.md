# Engine

The parts of OMC that are not skills: where each is defined in the installed copy, and what goes wrong with it. `<root>` is the folder that `omc.py skills` prints first.

## Agents

One file each in `<root>/agents/`, which is the list of what exists, called through the Agent tool as `oh-my-claudecode:<agent>`. What overrides the agent or model that a skill names: [to run a skill](../SKILL.md#one-question-one-skill).

A skill's name in place of an agent's is refused by a hook. `architect` is both: the agent advises, the skill runs a procedure.

## Command line

`omc --help` lists its commands. The npm package `oh-my-claude-sisyphus` brings `omc` to the user's own terminal. With the plugin alone, at most your Bash tool finds it; where it doesn't, the same program is `node "<root>/bridge/cli.cjs"`. `ralph`, `ultragoal`, `graph`, `ask` and others run it.

These have no skill; `<root>/docs/REFERENCE.md` describes them.

- `omc lookout scan` reports dangers in a brief and a worktree before an unattended run.
- `omc checkpoint` snapshots the worktree, untracked files included and ignored ones not, without a commit, and rolls back to it.
- `omc term` keeps named Claude Code sessions that run from the user's shell.
- `omc acp` runs prompts on outside coding agents, only with `OMC_ACP=1`.
- `omc moa list` lists the mixture-of-agents presets of the provider profile, on only with `OMC_MOA=1`.
- `omc plan attest` records a plan file's current text; it is a local hash, not an approval.

## Tools

One MCP server, called `t` in `<root>/.mcp.json`, so its tools start with `mcp__plugin_oh-my-claudecode_t__`. `<root>/docs/TOOLS.md` describes them: language server, syntax-tree search, Python, saved state, notepad, wiki, traces. Several exist only while an environment variable is set.

## Hooks

`<root>/hooks/hooks.json` says which run, `<root>/docs/HOOKS.md` what they do.

- **Keywords.** `<root>/scripts/keyword-detector.mjs` holds the patterns. To switch some off, list their skills under `keywordDetector.disabled` in `.claude/omc.jsonc`, or for every project in `claude-omc/config.jsonc` under `%APPDATA%` (`~/.config` elsewhere). A project's own list replaces that one. `cancel` can't be switched off.
- **Mode notes.** A `<tdd-mode>`, `<code-review-mode>`, `<security-review-mode>`, `<search-mode>` or `<analyze-mode>` block is advice for this reply. No skill has started.
- **"The boulder never stops"** comes from a mode that is still active. Go on if the work isn't finished; run `cancel` if it is finished, blocked, or was never meant.
- **Git guardrails** switch themselves on while `ralph`, `autopilot`, `team` or `ultragoal` is active, and then refuse every push. An approved push waits until the mode has ended, or the user runs it.
- **All off** but the git guardrails: `DISABLE_OMC=1`, and `OMC_GIT_GUARDRAILS=0` for those. **Some off:** `OMC_SKIP_HOOKS=<names>`.

## Saved state

`.omc/` at the root of the git repository; `OMC_STATE_DIR` or a `.omc-workspace` file moves it. Plans, specs and mode state from older work stay there, and skills read them. Look at what is there before a driver starts.

Only `.omc/skills/` is meant to be committed.

## On Windows

- OMC calls its native Windows support experimental and recommends WSL2.
- `team` with visible panes, and the sessions of `project-session-manager`, need a `tmux` command. psmux provides one natively.
- `autopilot --workflow` runs on Linux only. Plain `autopilot` is not affected.
- Commands in the skill bodies are written for Bash: run them in Git Bash.
