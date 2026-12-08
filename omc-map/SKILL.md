---
name: omc-map
description: "Routes a task to every applicable oh-my-claudecode skill and runs them one at a time in delivery order. Use whenever a task needs one or more oh-my-claudecode skills and the right ones are unclear, including look-alikes such as plan vs ralplan vs sdd, review vs interrogate vs verify, debug vs trace vs why, or execute vs ralph vs autopilot vs launch. Also use when the user asks to run everything that applies, names omc-map, or asks which skill to use. Use this instead of the native map, which picks one skill per row and never chains."
---

# omc-map

Routes a task to the `oh-my-claudecode:` skills it needs and runs them in sequence. This skill decides which skills run and in what order. Each skill's own instructions decide how it runs.

## Procedure

1. **Match.** Scan the Routes tables. List every row whose cue the task meets. Include a row when the task plausibly needs that job now or in a later step. Why: a missed applicable skill costs a check later; an extra row is cheap to drop once a result rules it out. Done when: each candidate is one row, tagged with its phase.
2. **Filter.** Drop rows whose job the task does not touch. In a substitute group (table below), keep one skill. Keep at most one driver (ralph, autopilot, team, launch) per chain. Skip heavy drivers (ralph, autopilot, team, ralplan) for a small task unless the user names them. Why: substitutes produce the same output, so running two repeats the job; two drivers in one chain run the same work twice. Done when: each substitute group holds one skill and each chain holds at most one driver.
3. **Order.** Sort by phase: Intake, Plan, Build, Check, Ship, Close. Keep the row order inside a phase. Why: a later phase consumes the earlier phase's output. Done when: every skill sits after the skill it depends on.
4. **Run one at a time.** Before each step, state the skill and its reason in one line. Make one Skill call named `oh-my-claudecode:<name>`. Follow that skill to its own end state. Then re-check the rest of the list against its result: add a row it revealed, drop a row it made moot. Why: the next skill's input is the previous skill's output, so calls in one message cannot use each other's results. Done when: the skill reports its end state.
5. **Manual skills.** A skill marked manual cannot be called through the Skill tool. Print its slash command on its own line, for example `/oh-my-claudecode:launch`. Continue only with steps that do not need its output. End the message with the remaining steps on one line, so the user can resume after running the command. Done when: the command is printed, the independent steps are finished, and the resume line is written.
6. **Stop points.** Halt when a skill reports blocked. Ask the user with AskUserQuestion when a decision is needed. Run an explicit skill only when the user names it. Never run release. Done when: the user has answered, or the blocker is reported.
7. **No match.** If no row fits, say so in one line and stop. Why: the nearest-sounding skill runs a whole workflow on the wrong job. Done when: the user knows no skill fits.

## Rules

- Name every call with the `oh-my-claudecode:` prefix. Bare names collide with skills from other families.
- A `[MAGIC KEYWORD: <NAME>]` or `[MAGIC KEYWORDS DETECTED: <NAMES>]` block tells the model to invoke those skills. Treat them as chain members at their phase: call each one in turn, once. Why: the block asks for every detected skill at once; calling each one in phase order keeps the chain sequential.
- Phase boundaries (continue, re-enter from disk, hand off, compact) are defined under the "Context hygiene" heading of the `launch` skill. `launch` is manual-only, so find its file with Glob `**/skills/launch/SKILL.md` under the plugin cache, then read that heading's section only.
- The available-skills list at run time is the source of truth. A name in this file that is missing from that list gets reported and skipped.

## Manual and never-auto skills

| Skill                                                                           | Rule                                                         |
| ------------------------------------------------------------------------------- | ------------------------------------------------------------ |
| harbor, intent, launch, ask-navigator, architecture-survey, refit, session-flow | Manual. Print the slash command (procedure 5).               |
| team                                                                            | Explicit. Run only when the user types `/team`.              |
| cancel                                                                          | Explicit. Run only when the user asks to stop active modes.  |
| release                                                                         | Never run. Maintainer only; the user runs it.                |
| babysit, harbor                                                                 | Never merge. The chain ends at merge-ready; the user merges. |

## Routes

Legend: `→` runs the next skill after the previous one ends. `/` marks alternatives within a row: pick one. Tags in parentheses are rules: `(manual)`, `(explicit)`, `(once)`. Other parenthesized text is the condition for that step.

### Intake

| Cue                                                                   | Invoke, in order                      |
| --------------------------------------------------------------------- | ------------------------------------- |
| External issues, PRs, or reports to sweep                             | harbor (manual)                       |
| Non-engineer chat log or verbal report to turn into requirements      | intent (manual)                       |
| Destination unclear; questions cannot be stated yet                   | ask-navigator (manual)                |
| Vague idea; requirements missing                                      | deep-interview → plan / ralplan / sdd |
| Vague brief; target or consumer unclear                               | sharpen → in-your-own-words           |
| Brief ambiguous; real forks open                                      | in-your-own-words                     |
| Need the expert term for a concept, or a description keeps missing it | reframe                               |
| Open factual question that needs sources                              | research                              |
| Library or API documentation needed                                   | external-context                      |
| Second model's view wanted                                            | ask                                   |

### Plan

| Cue                                                 | Invoke, in order                 |
| --------------------------------------------------- | -------------------------------- |
| Requirements known; plan needed                     | plan / ralplan / sdd             |
| Cross-boundary types or module shape to settle      | architect → plan                 |
| Two candidate shapes; a wrong shape would be costly | arena → architect                |
| Design question prose cannot settle                 | loft → architect                 |
| Delegation brief needs guardrails                   | principles (attach to the brief) |
| Structure needs a diagram                           | diagram                          |
| Durable multi-goal plan with a ledger               | ultragoal                        |
| Risky change; dependents beyond the diff            | blast-radius                     |
| Codebase getting harder to change                   | architecture-survey (manual)     |
| Repo lacks an agent-docs hierarchy                  | deepinit                         |
| Repo lacks a shared harness (CLAUDE.md, GLOSSARY)   | drydock                          |

### Build

| Cue                                                   | Invoke, in order                                |
| ----------------------------------------------------- | ----------------------------------------------- |
| One approved task                                     | execute                                         |
| One task to persist until verified                    | ralph                                           |
| Idea to code, hands-off                               | autopilot                                       |
| Approved plan with several legs and human checkpoints | launch (manual) → execute                       |
| Parallel workers on a shared task list                | team (explicit)                                 |
| Tests should drive the change                         | tdd                                             |
| Work needs its own worktree or tmux session           | project-session-manager                         |
| Bug with unknown root cause                           | debug → trace (if hypotheses compete) → execute |
| Session or repo state needs diagnosis                 | debug                                           |
| Measured target to climb over rounds                  | hillclimb                                       |
| Single-mission improvement with an evaluator          | autoresearch                                    |
| Autonomous evolutionary code improvement              | self-improve                                    |
| Declared pipeline as a DAG                            | graph                                           |
| No bundled skill fits the task                        | figure-it-out                                   |
| Same agent mistake recurs                             | correct                                         |
| AI-generated slop to remove                           | ai-slop-cleaner                                 |
| Roles should run on chosen models                     | models                                          |

### Check

| Cue                                     | Invoke, in order                      |
| --------------------------------------- | ------------------------------------- |
| Something claims to be done             | verify (always last before the claim) |
| Finished work needs judgment            | review                                |
| Contested or high-risk change to attack | interrogate                           |
| A number to report or act on            | benchmark-checklist                   |
| Screenshot compared against a reference | visual-verdict                        |
| Repo lacks its verification commands    | create-verification-skill (once)      |
| Repo verification commands drifted      | maintain-verification-skill           |
| Invariant tests cannot reach            | create-formal-verification-skill      |
| Formal proof drifted from the code      | maintain-formal-verification-skill    |
| Flow or protocol moves through states   | statechart                            |

### Ship

| Cue                                        | Invoke, in order                   |
| ------------------------------------------ | ---------------------------------- |
| Work lands as a PR                         | pr                                 |
| Queue of changes to land as a linear chain | stacked-delivery                   |
| Open PR to drive to merge-ready            | babysit                            |
| CI red on a PR you own                     | fix-ci → verify → babysit          |
| Review threads to address                  | get-pr-comments → execute → verify |
| Merge conflicts                            | fix-merge-conflicts → verify       |

### Close

| Cue                                                   | Invoke, in order                                  |
| ----------------------------------------------------- | ------------------------------------------------- |
| Long autonomous work needs an audit trail             | show-me-your-work (keep running through the work) |
| Lessons from a long session should become skill edits | reflect → skillify → skill                        |
| Project knowledge worth keeping                       | remember                                          |
| Knowledge that should compound across sessions        | wiki                                              |
| Cross-project behavior profile                        | personal-mode                                     |
| Environment friction across sessions                  | refit (manual)                                    |
| Context lost after a break or crash                   | recall                                            |
| Re-orient on goal and pivots                          | session-flow (manual)                             |
| User missed the session                               | ketchup / ketchup-video (for a video)             |
| Summary of authored commits for a period              | what-did-i-get-done                               |
| Stop active modes                                     | cancel (explicit)                                 |

### Any phase

| Cue                                         | Invoke, in order           |
| ------------------------------------------- | -------------------------- |
| Subsystem to explain                        | how / teach (for a lesson) |
| Why the code is this way                    | why                        |
| Reply too dense to read                     | bro                        |
| Create a skill from this session's workflow | skillify                   |
| Change HUD layout, presets, or elements     | hud                        |
| Configure notifications                     | configure-notifications    |
| Manage local skills                         | skill                      |
| Install or refresh oh-my-claudecode         | omc-setup                  |
| Diagnose an oh-my-claudecode install        | omc-doctor                 |

## Substitute groups (keep one)

Substitutes produce the same output, so one run covers the job.

| Group                                                                 | Pick                                                                                                                                           |
| --------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| plan / ralplan / sdd                                                  | plan for known requirements; ralplan when consensus across perspectives is wanted; sdd for spec, acceptance criteria, and test-first execution |
| create-verification-skill / maintain-verification-skill               | create once per repo; maintain when its commands drift                                                                                         |
| create-formal-verification-skill / maintain-formal-verification-skill | create once per property; maintain when the covered code or its proof drifts                                                                   |

## Differences (keep each whose cue fires)

Different jobs that look alike. Each can apply to the same task, so keep each one whose cue the task meets.

| Group                                        | Each applies when                                                                                                                                                                                         |
| -------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| execute / ralph / autopilot / launch / team  | execute runs one approved task or one launch leg; ralph persists one task until verified; autopilot runs idea-to-code unattended; launch decomposes an approved multi-leg plan; team runs on user request |
| verify / review / interrogate                | verify runs last before any claim; review for judgment; interrogate for contested or high-risk changes (three model reviewers)                                                                            |
| debug / trace / why / how                    | debug for a bug's cause; trace when hypotheses compete; why for the history of a choice; how for subsystem mechanics                                                                                      |
| deep-interview / sharpen / in-your-own-words | deep-interview for a vague idea (questions first); sharpen for a vague task (one question at most); in-your-own-words when real forks remain                                                              |
| architect / arena / loft                     | architect for cross-boundary types; arena for N candidates at one brief; loft for a throwaway artifact that settles a design question                                                                     |
| pr / stacked-delivery / babysit              | pr drafts the body; stacked-delivery for a linear chain of PRs; babysit drives one open PR to merge-ready                                                                                                 |
| research / external-context / ask            | research for an open question with sources; external-context for library or API docs; ask for another model's opinion                                                                                     |
| remember / wiki / skillify                   | remember for project memory; wiki for compounding knowledge; skillify to turn a session workflow into a skill                                                                                             |
| drydock / deepinit                           | drydock for the shared harness (CLAUDE.md, GLOSSARY); deepinit for the AGENTS.md hierarchy                                                                                                                |
| ketchup / recall / session-flow              | ketchup to catch up on messages; recall to rebuild after a break or crash; session-flow to re-orient                                                                                                      |
| reflect / refit                              | reflect for one long session's lessons; refit for environment friction across sessions                                                                                                                    |
| correct / ai-slop-cleaner                    | correct to make a recurring mistake impossible; ai-slop-cleaner to clean existing slop                                                                                                                    |
| blast-radius / architecture-survey           | blast-radius for one change; architecture-survey for the whole codebase periodically                                                                                                                      |

## Chains

- Bug: debug → trace (if hypotheses compete) → execute → verify → review → pr → babysit
- Clear feature: plan → execute → verify → review → pr → babysit
- Vague feature: deep-interview → in-your-own-words → plan → launch (manual) → execute → verify → interrogate (if risky) → review → pr
- Red CI: fix-ci → verify → babysit

## Writing companions

Apply these while writing, not as routed steps.

| Writing                                             | Companion                                                      |
| --------------------------------------------------- | -------------------------------------------------------------- |
| Reply or report to a human                          | minimal-prose-discipline                                       |
| Code                                                | minimal-code-discipline; TypeScript: typescript-best-practices |
| Agent-facing document (CLAUDE.md, spec, skill file) | agent-doc-discipline                                           |
| Human-facing document, PR body, or commit message   | technical-writing                                              |
