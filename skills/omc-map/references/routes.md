# Routes

One spine per kind of work. A spine holds only the legs that this kind of work always needs; [triggers.md](triggers.md) adds the rest. ⛔ marks a leg that needs the user's answer, signature or consent, ⌨ one that only the user can start.

Two kinds of leg carry other skills inside them:

- **A recipe** (`<skill> --playbook <id>`) is a run of legs that you follow yourself, so a triggered leg can go between its steps.
- **A driver** (`autopilot`, `ralph`, `team`, `ultragoal`, `launch`, `self-improve`, `autoresearch`) is closed: triggered legs go before it or after it.

[folds.md](folds.md) says what each one contains.

**Landing** ends every route that changes code, when the user wants a PR: `pr --playbook opening-a-pr` ⛔, which also has to know whether ready or draft is meant → `babysit` → the user merges → the "after it landed" rows of triggers.md. Layers that depend on each other land through `stacked-delivery` ⛔ if the user wants a stack, then `stacked-delivery --playbook shipping`.

## Build something

| The work                                                               | Spine                                                                                                                                                     |
| ---------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A feature, requirements known                                          | `execute --playbook feature` → landing                                                                                                                    |
| The same feature, hands off                                            | The driver that [Keep going](forks-build.md#keep-going-who-owns-the-loop) picks ⛔ → landing                                                              |
| A clear change with nothing to design: a dependency, config, CI, tests | `execute` → `omc-review` → `verify` → landing                                                                                                             |
| A feature, requirements missing                                        | `deep-interview` ⛔ → `ralplan` ⛔, unless the interview's closing option ran it or started the build → `ralph`, `autopilot` or `team`, each ⛔ → landing |
| The brief is short but the job is clear                                | `sharpen` → the row that then fits                                                                                                                        |
| Acceptance criteria and spec kept in the repo                          | `sdd` ⛔ → `omc-review` → `verify` → landing                                                                                                              |
| Several tickets, signed off by the user                                | `drydock` ⛔ → `launch` ⌨ → `babysit`                                                                                                                     |
| Too large for one review, without a typed command                      | `omc-plan --playbook multi-phase-plan` ⛔ → per PR: `execute`, or `team` ⛔ where many parts wait on each other → `omc-review` → `verify` → landing       |
| Ordered goals over several sessions                                    | `ultragoal` ⛔ → landing                                                                                                                                  |
| Nobody can say yet what the destination is                             | `drydock` ⛔ → `ask-navigator` ⌨, one decision per session → `launch` ⌨ → `babysit`                                                                       |
| A queue of independent PRs, overnight                                  | `autopilot --playbook autopilot-full` ⛔; `stacked-delivery --playbook autopilot-stack` ⛔ where they depend on each other                                |
| One task, overnight                                                    | The driver that [Keep going](forks-build.md#keep-going-who-owns-the-loop) picks ⛔, `ralph` with `--playbook autonomous-run` → landing                    |
| A pipeline of fixed steps that must survive a crash                    | `graph`                                                                                                                                                   |

## Repair something

| The work                                      | Spine                                                                                                                                                |
| --------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| A bug in the app                              | `debug --playbook bug-fix` → landing                                                                                                                 |
| A bug with several competing causes           | `debug --playbook bug-fix` with `trace` in place of its second step → landing                                                                        |
| One thing is slow, and a repair will do       | `debug --playbook perf-issue` → landing                                                                                                              |
| A live process spins, leaks or glitches       | `debug --playbook runtime-forensics` → the bug or the slow recipe                                                                                    |
| A profile, trace or heap dump was handed over | `trace --playbook trace-forensics` → the bug or the slow recipe                                                                                      |
| One flaky test                                | `trace` (several agents in team mode) → `execute` → `verify` with repeated runs → landing. On an open PR: `fix-ci`                                   |
| Production is down                            | `trace` (several agents in team mode) → `execute`, the smallest change that can be undone → `verify` → landing. Say which triggers you skip for time |
| Red checks, comments or conflicts on a PR     | `babysit`, which calls the fixing skills itself                                                                                                      |
| OMC or the session misbehaves                 | `debug`; for the installation `omc-doctor`; for an agent that got worse, `agent-quality` ⌨                                                           |

## Improve what works

| The work                                                                    | Spine                                                                                                                           |
| --------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| A number must reach a target over several rounds: speed, size, a flaky rate | `hillclimb --playbook hillclimb`, ⛔ if the target or the number of attempts is open → landing                                  |
| Pass or fail by a scripted evaluator                                        | `deep-interview --autoresearch` ⛔, which starts `autoresearch` itself → `omc-review` → `verify` → landing                      |
| A tournament on a benchmark                                                 | `self-improve` ⛔ → `omc-review` → `verify` → landing                                                                           |
| Bloat, dead code, noise                                                     | `ai-slop-cleaner` → `omc-review` → `verify` → landing                                                                           |
| A refactor with a known target                                              | `execute --playbook refactoring` → landing                                                                                      |
| "It gets harder to change", no target                                       | `architecture-survey` ⌨, or `pathfinder` ⌨ for duplicated concerns → `omc-plan` ⛔ → `execute --playbook refactoring` → landing |
| A new screen, look still open                                               | `loft` ⛔ → `execute --playbook feature` → landing                                                                              |
| A screen that should be better                                              | `design-audit` ⌨ → `omc-plan` with the prompt it wrote ⛔ → `execute` → `omc-review` → `verify` → landing                       |
| A screen that must match a picture                                          | `execute` ⇄ `visual-verdict` until it passes → `omc-review` → `verify` → landing                                                |
| New code, same look                                                         | `visual-verdict --playbook visual-parity`, whose baseline is taken before the first edit → landing                              |

## Understand, write, publish, tend

| The work                                         | Spine                                                                                                                                                                                                                                         |
| ------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| An open question or a comparison                 | `research --playbook investigation`                                                                                                                                                                                                           |
| A security audit of code that exists             | The `oh-my-claudecode:security-reviewer` agent → per accepted finding the bug row. For a diff or design: `interrogate`                                                                                                                        |
| A repo that agents will keep working in          | `how` on its main parts → `drydock` ⛔ → `deepinit`, with one main file at the root: `CLAUDE.md` or `AGENTS.md`, the other a one-line pointer to it → `create-verification-skill` → `ai-slop-cleaner --agent-docs`                            |
| A document for people                            | `how` for the facts → `execute` with `technical-writing` → `omc-review` → `verify`, which runs each documented command → for DOCX, PPTX or PDF, the path that [Hand it over as a file](forks-words.md#hand-it-over-as-a-file) picks → landing |
| Which of two skills or prompts is better         | `benchmark-checklist` → `arena --playbook eval` ⛔                                                                                                                                                                                            |
| A new skill                                      | `skill --playbook authoring-a-skill` with `agent-doc-discipline` → `omc-review` → `verify`, which tries it on a real case                                                                                                                     |
| A release                                        | `verify`, a full run → `release` ⛔ → `release-watch` ⌨ → `doc-sync` ⌨ with the previous release's tag as its base                                                                                                                            |
| A backlog of issues and PRs from others          | `plan-clusters` ⌨ from about twenty open issues → `harbor` ⌨ → per accepted item its own row                                                                                                                                                  |
| Branches or worktrees that overlap               | `standup` ⌨ → `execute`, or `ultragoal` ⛔ for several steps → landing                                                                                                                                                                        |
| Feedback pasted by someone who isn't an engineer | `drydock` ⛔ → `intent` ⌨, submitted by a supervisor and signed by the product owner → `launch` ⌨ → `babysit`                                                                                                                                 |
| "Carry on", after a crash or a new session       | `recall --playbook session-pickup` → the old route from its first unproven leg, charted here and not through `map`                                                                                                                            |
| "Stop here for now"                              | `cancel --playbook pause-safely` → `handoff` ⌨ if a new session takes over                                                                                                                                                                    |
| Cleaning up old worktrees                        | `project-session-manager --playbook worktree-cleanup` ⛔                                                                                                                                                                                      |
| History to tidy: a rebase, or commits to split   | The `oh-my-claudecode:git-master` agent ⛔ → `verify`                                                                                                                                                                                         |

No row fits: the spine is `execute`, and the triggers add the rest. A recurring or high-stakes job without an owner goes to `figure-it-out`.
