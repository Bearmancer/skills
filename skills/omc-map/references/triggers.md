# Triggers

Facts about the work that call for a skill nobody asked for. Go through every row, table by table. ⛔ marks a leg that needs the user's answer, signature or consent, ⌨ one that only the user can start.

## Before the first edit

| Is this so?                                                                                                                                                                     | Leg                                                                                                                                                                                                                                                 |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| The branch or `.omc/` already holds unfinished work on this                                                                                                                     | `recall`, before anything else                                                                                                                                                                                                                      |
| You don't know the code that will change                                                                                                                                        | `how`                                                                                                                                                                                                                                               |
| You have to find something in the code                                                                                                                                          | The path that [Understand code that you don't know](forks-plan.md#understand-code-that-you-dont-know) picks                                                                                                                                         |
| Something odd gets removed or reversed, or its reason is unknown                                                                                                                | `why`                                                                                                                                                                                                                                               |
| The plan rests on a fact outside the repo                                                                                                                                       | `research`; `external-context` when the user asks for a wide search of outside docs                                                                                                                                                                 |
| The answer is held in CSV, Parquet or JSON                                                                                                                                      | `data-analysis` ⌨                                                                                                                                                                                                                                   |
| A signature, data shape or module is new or shared; the work is hard to undo: a data migration, deletion, auth, money; or a question can only be settled by seeing or trying it | The path that [Settle the shape](forks-plan.md#settle-the-shape-before-there-is-code) picks, `architect` by default. Name a file for its result                                                                                                     |
| The repo has `.omc/co-change.json`                                                                                                                                              | `co-change` ⌨: what else must change with this                                                                                                                                                                                                      |
| The new behaviour can be stated as a test at a boundary that exists                                                                                                             | `tdd` inside the build, once the user agrees to that boundary ⛔                                                                                                                                                                                    |
| Nobody could start and drive this app from written steps                                                                                                                        | `create-verification-skill`, on a base that builds; for a new app, after the build                                                                                                                                                                  |
| The bug or rule lives in an order of states: protocol, retry, UI flow                                                                                                           | `statechart`, once now and once on the fix. Its first TLA+ run installs a model checker and Java: ask ⛔                                                                                                                                            |
| It shows on a screen, and a state that looks right exists                                                                                                                       | A screenshot of it now, for `visual-verdict` after the build                                                                                                                                                                                        |
| A performance number will be measured or quoted                                                                                                                                 | `benchmark-checklist`, before the first measurement                                                                                                                                                                                                 |
| The run is long or unattended                                                                                                                                                   | `show-me-your-work` from the start; `omc lookout scan`, and `omc checkpoint create` for a restore point; what [Hear from a run](forks-setup.md#hear-from-a-run) and [What may the session not do?](forks-build.md#what-may-the-session-not-do) pick |
| Other work is going on in this checkout                                                                                                                                         | `project-session-manager`: it opens a separate session. `omc teleport` only makes the worktree                                                                                                                                                      |
| The repo has `.beads/`                                                                                                                                                          | `beads` ⌨ for the list of work                                                                                                                                                                                                                      |

## While a leg writes

Load these together with the leg. They have no result of their own.

| It writes                                      | With                                                                  |
| ---------------------------------------------- | --------------------------------------------------------------------- |
| Code                                           | `minimal-code-discipline`; for TypeScript `typescript-best-practices` |
| A screen                                       | The `oh-my-claudecode:designer` agent                                 |
| Prose for people, a PR body included           | `technical-writing`                                                   |
| A file that agents read                        | `agent-doc-discipline`                                                |
| A brief for other agents                       | `principles`                                                          |
| An explanation with three or more moving parts | `diagram`                                                             |

## After the build

In this order; neighbours that only read may share a step ([which can't](folds.md#not-side-by-side)). `verify` is always last.

| Is this so?                                                                                                                                       | Leg                                                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| A screenshot was kept before the first edit                                                                                                       | `visual-verdict`                                                                                                                                                                                       |
| There is a finished diff of code                                                                                                                  | The path that [Clean the diff](forks-prove.md#clean-the-diff-or-leave-it) picks: none for a small diff, `ai-slop-cleaner` on the changed files after a larger build                                    |
| A journey in the app was added or moved, and the repo has its own verify skill                                                                    | `maintain-verification-skill`                                                                                                                                                                          |
| Behaviour that only a running CLI or service shows, the repo has no verify skill of its own, and the route has no `create-verification-skill` leg | The `oh-my-claudecode:qa-tester` agent, which needs `tmux` outside a provider session                                                                                                                  |
| Code under a formal check changed                                                                                                                 | `maintain-formal-verification-skill`                                                                                                                                                                   |
| A contract, file format, stored data, dependency or exported name changed                                                                         | `blast-radius`. What it couldn't verify becomes a check for `verify`                                                                                                                                   |
| Workflow files or scripts changed                                                                                                                 | The path that [Check scripts and workflows](forks-prove.md#check-scripts-and-workflows-before-the-commit) picks. `actions-audit` ⌨ reads the staged diff and edits it, so stage first and review after |
| Any diff                                                                                                                                          | The path that [Judge the result](forks-prove.md#judge-the-result-once-it-is-finished) picks, `omc-review` by default                                                                                   |
| One promise is too costly to break and beyond tests: locks, ordering, all inputs                                                                  | `create-formal-verification-skill`, if a prover is installed and set up as its body asks                                                                                                               |
| The work may be committed                                                                                                                         | The commit itself: `verify` binds its evidence to one; the `oh-my-claudecode:git-master` agent where it spans several concerns                                                                         |
| The repo has `.omc/co-change.json`                                                                                                                | `co-change` ⌨, which doesn't see uncommitted edits to tracked files; what it finds missing is committed too                                                                                            |
| Something was built                                                                                                                               | `verify`                                                                                                                                                                                               |

## After it landed

| Is this so?                                                  | Leg                                      |
| ------------------------------------------------------------ | ---------------------------------------- |
| A path or version in the docs is now wrong                   | `doc-sync` ⌨                             |
| A command, flag or behaviour in the docs is now wrong        | `execute` with `technical-writing`       |
| The same mistake happened for the second time                | `correct`                                |
| `.omc/notepads/` holds new `problems.md` lines from a driver | `refit` ⌨                                |
| The session was long or went wrong, and taught something     | `reflect`                                |
| A fact should outlive the session                            | `remember`; `wiki` for a page that grows |
| A tag was published                                          | `release-watch` ⌨                        |
| The deploy goes through a two-colour script                  | `blue-green-deploy` ⌨                    |

## What a result calls for

Read this after every leg.

| Result                                                           | Next leg                                                                     |
| ---------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| `sharpen` can't name who uses it or what proves it               | `deep-interview` ⛔                                                          |
| `omc-review`, `interrogate` or `blast-radius` found a real fault | `execute` for the fix, then what the fix touches again                       |
| `verify` fails                                                   | `debug --playbook bug-fix`                                                   |
| The second fix failed too                                        | `principles`, then `trace`                                                   |
| `verify` is inconclusive because nothing can drive the app       | `create-verification-skill`                                                  |
| `tdd` or `debug` found no place, or a wrong one, for a test      | `architecture-survey` ⌨                                                      |
| `architect` keeps adding workarounds                             | The shape is wrong: `architect` again, or `arena` ⛔                         |
| `statechart` found a bad path                                    | That path as a failing case for the fix                                      |
| `visual-verdict` doesn't pass                                    | Edit, new screenshot, again                                                  |
| `release-watch` reports a regression                             | The bug row of [routes.md](routes.md#repair-something), then a new release   |
| A run hits its account's usage limit                             | `accounts`, where a provider pool is on; else `omc wait --start`             |
| Searches keep missing what is meant                              | `reframe`                                                                    |
| `reflect` found a skill that is missing                          | `skillify`                                                                   |
| A leg reports blocked                                            | Halt there, say what would free it, and walk the legs that don't wait for it |
