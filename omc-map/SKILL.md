---
name: omc-map
description: "Routes a task to every applicable oh-my-claudecode skill and runs them one at a time in delivery order. Use whenever a task needs one or more oh-my-claudecode skills and the right ones are unclear, including look-alikes such as plan vs ralplan vs sdd, review vs interrogate vs verify, debug vs trace vs why, or execute vs ralph vs autopilot vs launch. Also use when the user asks to run everything that applies, names omc-map, or asks which skill to use. Use this instead of the native map, which picks one skill per row and never chains."
---

# omc-map

Routes a task to the `oh-my-claudecode:` skills it needs and runs them in sequence. This skill decides which skills run and in what order. Each skill's own instructions decide how it runs.

## Procedure

1. **Match.** Scan the Routes tables. List every skill whose Use-when cue the task meets. Include a skill when the task plausibly needs that job now or in a later step. Why: a missed applicable skill costs a check later; an extra row is cheap to drop once a result rules it out. Done when: each candidate is one row, tagged with its phase.
2. **Filter.** Drop rows whose job the task does not touch. In a substitute group (table below), keep one skill. Keep at most one driver (ralph, autopilot, team, launch, ultragoal) per chain. Drop every skill the kept driver already runs (Drivers table); keep verify. Skip heavy drivers (ralph, autopilot, team, ralplan, launch, self-improve) for a small task unless the user names them. Why: substitutes produce the same output, so running two repeats the job; two drivers in one chain, or a driver plus a skill it runs inside, do the same work twice. Done when: each substitute group holds one skill, each chain holds at most one driver, and no skill follows a driver that already ran it.
3. **Order.** Sort by phase: Intake, Plan, Build, Check, Ship, Close. Keep the row order inside a phase. Why: a later phase consumes the earlier phase's output. Done when: every skill sits after the skill it depends on.
4. **Gate.** Before each skill, check its Needs-first cell on disk or with the user. Missing: run the fix named there first, or stop. Why: launch, tdd, pr and autoresearch refuse or misfire without their input. Done when: each skill's prerequisite is present or the user has been told it is missing.
5. **Run one at a time.** Before each step, state the skill and its reason in one line. Make one Skill call named `oh-my-claudecode:<name>`. Follow that skill to its own end state. Then re-check the rest of the list against its result: add a row it revealed, drop a row it made moot. Why: the next skill's input is the previous skill's output, so calls in one message cannot use each other's results. Done when: the skill reports its end state.
6. **Manual skills.** A skill marked manual cannot be called through the Skill tool. Print its slash command on its own line, for example `/oh-my-claudecode:launch`. Continue only with steps that do not need its output. End the message with the remaining steps on one line, so the user can resume after running the command. Done when: the command is printed, the independent steps are finished, and the resume line is written.
7. **Stop points.** Halt when a skill reports blocked. plan, ralplan and deep-interview end at a spec or plan marked pending approval: ask with AskUserQuestion before any Build skill runs. Ask the user with AskUserQuestion when a decision is needed. Run an explicit skill only when the user names it. Never run release. Why: those skills forbid execution before approval. Done when: the user has answered, or the blocker is reported.
8. **No match.** If no row fits, say so in one line and stop. Why: the nearest-sounding skill runs a whole workflow on the wrong job. Done when: the user knows no skill fits.

## Rules

- Name every call with the `oh-my-claudecode:` prefix. Bare names collide with skills from other families.
- A `[MAGIC KEYWORD: <NAME>]` or `[MAGIC KEYWORDS DETECTED: <NAMES>]` block tells the model to invoke those skills. Treat them as chain members at their phase: call each one in turn, once. Why: the block asks for every detected skill at once; calling each one in phase order keeps the chain sequential.
- Phase boundaries (continue, re-enter from disk, hand off, compact) are defined under the "Context hygiene" heading of the `launch` skill. `launch` is manual-only, so find its file with Glob `**/skills/launch/SKILL.md` under the plugin cache, then read that heading's section only.
- The available-skills list at run time is the source of truth. A name in this file that is missing from that list gets reported and skipped.

## Manual and never-auto skills

| Skill                                                                           | Rule                                                                                       |
| ------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| harbor, intent, launch, ask-navigator, architecture-survey, refit, session-flow | Manual. Print the slash command (procedure 6).                                             |
| team                                                                            | Explicit. Run only when the user types `/team`.                                            |
| arena, external-context                                                         | Explicit. Run only when the user names them.                                               |
| cancel                                                                          | Run when the user asks to stop modes, or as the last step of a driver or self-improve run. |
| release                                                                         | Never run. Maintainer only; the user runs it.                                              |
| babysit, harbor                                                                 | Never merge. The chain ends at merge-ready; the user merges.                               |

## Routes

One skill per row. Columns: **Use when** is the one cue that selects it and, after "Not:", the look-alike it is not. **Needs first** is the prerequisite to check (procedure 4). **Then** is the one skill that normally follows, with its condition; `-` means no fixed successor. Tags in parentheses: `(manual)`, `(explicit)`, `(once)`.

### Intake

| Skill                       | Use when                                                                                                                               | Needs first                         | Then                                                   |
| --------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------- | ------------------------------------------------------ |
| harbor (manual)             | External GitHub issues, PRs or reports must be swept into accepted work                                                                | GitHub remote; tracker from drydock | execute for one task; launch (manual) for several legs |
| intent (manual)             | A non-engineer's chat log or verbal report must become requirements                                                                    | the pasted log                      | launch (manual)                                        |
| ask-navigator (manual)      | The destination cannot be stated in one sentence, or the first three decisions are unknown. Not: a vague idea with a clear destination | issue tracker recorded by drydock   | launch (manual)                                        |
| deep-interview              | A vague idea with missing requirements; questions first until ambiguity is low. Not: a task already specific enough to plan            | -                                   | plan, after the user approves the spec                 |
| sharpen                     | A vague task whose consumer and done-check can still be named; one question at most                                                    | -                                   | deep-interview, only if neither can be found           |
| in-your-own-words           | The brief is understood but real forks remain open                                                                                     | -                                   | -                                                      |
| reframe                     | The expert term for a concept is needed, or a description keeps missing                                                                | -                                   | -                                                      |
| research                    | An open factual question that needs sourced findings                                                                                   | -                                   | -                                                      |
| external-context (explicit) | Library or API documentation is needed. Not: an open question (research)                                                               | -                                   | -                                                      |
| ask                         | A second model's view is wanted                                                                                                        | the provider CLI installed          | -                                                      |

### Plan

| Skill                        | Use when                                                                                             | Needs first                                  | Then                                      |
| ---------------------------- | ---------------------------------------------------------------------------------------------------- | -------------------------------------------- | ----------------------------------------- |
| plan                         | Requirements are known and one plan is needed. Ends pending approval                                 | -                                            | execute, after approval                   |
| ralplan                      | A plan needs Planner, Architect and Critic consensus (high risk). Ends pending approval              | -                                            | execute, after approval                   |
| sdd                          | A known feature needs acceptance criteria and test-first execution. Replaces plan and execute for it | -                                            | verify                                    |
| architect                    | Cross-boundary types or module shape must be settled before code                                     | one-sentence problem frame                   | execute                                   |
| arena (explicit)             | Two or more candidate shapes exist and a wrong pick is costly                                        | one shared brief                             | verify                                    |
| loft                         | A design question prose cannot settle; build a throwaway artifact                                    | -                                            | launch (manual) for logic; execute for UI |
| principles                   | A delegation brief needs guardrails                                                                  | -                                            | -                                         |
| diagram                      | Prose must carry a structure the reader cannot hold in their head                                    | -                                            | -                                         |
| blast-radius                 | A risky change has dependents beyond the diff                                                        | the change surface named                     | execute, for fixes it finds               |
| architecture-survey (manual) | The whole codebase is getting harder to change. Not: one change (blast-radius)                       | architecture principles in CLAUDE.md or ADRs | launch (manual)                           |
| deepinit                     | The repo lacks an AGENTS.md hierarchy. Not: the shared harness (drydock)                             | -                                            | -                                         |
| drydock                      | The repo lacks CLAUDE.md and GLOSSARY.md. Not: the AGENTS.md hierarchy (deepinit)                    | -                                            | -                                         |

### Build

| Skill                   | Use when                                                                                                       | Needs first                                                                                 | Then                                                  |
| ----------------------- | -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- | ----------------------------------------------------- |
| execute                 | One approved task is ready to build                                                                            | task clear enough to build                                                                  | verify                                                |
| ralph                   | One task must persist until verified                                                                           | -                                                                                           | verify                                                |
| autopilot               | Idea to working code, hands-off                                                                                | -                                                                                           | pr                                                    |
| launch (manual)         | An approved plan has several legs and needs human checkpoints                                                  | clean drydock audit (CLAUDE.md, GLOSSARY.md), an issue tracker, destination in one sentence | -                                                     |
| team (explicit)         | Parallel workers share one task list                                                                           | -                                                                                           | verify                                                |
| ultragoal               | A durable multi-goal plan needs a ledger                                                                       | a brief                                                                                     | verify                                                |
| tdd                     | Tests at seams the user has approved, no spec needed. Not: spec plus tests (sdd)                               | an approved seam list                                                                       | -                                                     |
| project-session-manager | The work needs its own worktree or tmux session                                                                | git worktree support                                                                        | -                                                     |
| debug                   | A failure's cause is unknown; reproduce narrowly. A missing or wrong seam goes to refit or architecture-survey | -                                                                                           | trace if two or more hypotheses compete; else execute |
| trace                   | Competing hypotheses explain one observation                                                                   | the observation                                                                             | execute                                               |
| hillclimb               | One measured metric to climb over rounds, one commit per verified win                                          | metric, measuring command, measured baseline                                                | -                                                     |
| autoresearch            | One mission judged by an evaluator                                                                             | mission and evaluator from deep-interview --autoresearch                                    | -                                                     |
| self-improve            | Autonomous tournament of parallel candidates per round                                                         | no active autopilot or ralph                                                                | cancel                                                |
| graph                   | A declared pipeline must run as a resumable DAG                                                                | a JSON descriptor                                                                           | -                                                     |
| figure-it-out           | No bundled skill fits the task                                                                                 | -                                                                                           | execute                                               |
| correct                 | The same agent mistake recurs; make it impossible. Not: existing slop (ai-slop-cleaner)                        | -                                                                                           | -                                                     |
| ai-slop-cleaner         | AI-generated slop already in the code must be removed                                                          | a target file list or branch delta                                                          | -                                                     |
| models                  | Roles should run on chosen models                                                                              | -                                                                                           | -                                                     |

### Check

| Skill                              | Use when                                                                | Needs first                     | Then   |
| ---------------------------------- | ----------------------------------------------------------------------- | ------------------------------- | ------ |
| verify                             | Something claims to be done; run last before the claim                  | -                               | -      |
| review                             | Finished work needs judgment                                            | the change and its intent       | -      |
| interrogate                        | A contested or high-risk change needs three adversarial model reviewers | the diff or design              | review |
| benchmark-checklist                | A number is about to be reported or acted on                            | a measurement that was taken    | -      |
| visual-verdict                     | A screenshot must be compared against a reference image                 | reference and generated images  | -      |
| create-verification-skill (once)   | The repo has no verify commands recorded                                | -                               | -      |
| maintain-verification-skill        | The recorded verify commands have drifted                               | the project's verify skill      | -      |
| create-formal-verification-skill   | An invariant tests cannot reach needs a proof                           | -                               | -      |
| maintain-formal-verification-skill | A formal proof has drifted from the code                                | an existing verify-formal skill | -      |
| statechart                         | A flow or protocol moves through states                                 | -                               | -      |

### Ship

| Skill               | Use when                                                                                          | Needs first                                               | Then    |
| ------------------- | ------------------------------------------------------------------------------------------------- | --------------------------------------------------------- | ------- |
| pr                  | Work lands as a PR; draft the body                                                                | verify evidence                                           | babysit |
| stacked-delivery    | A queue of dependent changes lands as a linear chain                                              | a brief per PR from sharpen or architect; verify verdicts | -       |
| babysit             | An open PR must reach merge-ready; it runs fix-ci, get-pr-comments and fix-merge-conflicts itself | an open PR number                                         | -       |
| fix-ci              | CI is red on a PR you own, outside babysit                                                        | PR number and repo                                        | verify  |
| get-pr-comments     | Review threads need collecting, outside babysit                                                   | PR number and repo                                        | execute |
| fix-merge-conflicts | A branch you own conflicts with its base, outside babysit                                         | -                                                         | verify  |

### Close

| Skill                 | Use when                                                                 | Needs first            | Then     |
| --------------------- | ------------------------------------------------------------------------ | ---------------------- | -------- |
| show-me-your-work     | Long autonomous work needs a decision trail; keep it running through     | -                      | -        |
| reflect               | One long session's lessons should become skill edits                     | the session transcript | skillify |
| remember              | Project knowledge is worth keeping                                       | -                      | -        |
| wiki                  | Knowledge should compound across sessions                                | -                      | -        |
| personal-mode         | A cross-project behavior profile is wanted                               | -                      | -        |
| refit (manual)        | Environment friction repeats across sessions. Not: one session (reflect) | -                      | -        |
| recall                | Context was lost after a break or crash                                  | -                      | -        |
| session-flow (manual) | Goal and pivots need re-orienting                                        | this conversation      | -        |
| ketchup               | The user missed the session and wants a catch-up                         | -                      | -        |
| ketchup-video         | The catch-up should be a video instead                                   | ketchup's format       | -        |
| what-did-i-get-done   | A summary of authored commits for a period is wanted                     | author and period      | -        |
| cancel                | Active modes must stop                                                   | -                      | -        |

### Any phase

| Skill                   | Use when                                              | Needs first | Then |
| ----------------------- | ----------------------------------------------------- | ----------- | ---- |
| how                     | A subsystem's mechanics need explaining               | -           | -    |
| teach                   | A learner needs a lesson; it runs how then why itself | -           | -    |
| why                     | The history behind a code choice is wanted            | -           | -    |
| bro                     | The last reply was too dense to read                  | -           | -    |
| skillify                | This session's workflow should become a skill         | -           | -    |
| hud                     | HUD layout, presets or elements need changing         | -           | -    |
| configure-notifications | Notifications need configuring                        | -           | -    |
| skill                   | Local skills need managing                            | -           | -    |
| omc-setup               | oh-my-claudecode needs installing or refreshing       | -           | -    |
| omc-doctor              | An oh-my-claudecode install needs diagnosing          | -           | -    |

## Substitute groups (keep one)

Substitutes produce the same output, so one run covers the job.

| Group                                                                 | Pick                                                                                                                                           |
| --------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| plan / ralplan / sdd                                                  | plan for known requirements; ralplan when consensus across perspectives is wanted; sdd for spec, acceptance criteria, and test-first execution |
| create-verification-skill / maintain-verification-skill               | create once per repo; maintain when its commands drift                                                                                         |
| create-formal-verification-skill / maintain-formal-verification-skill | create once per property; maintain when the covered code or its proof drifts                                                                   |
| how / why / teach                                                     | teach runs how then why as one lesson; keep only teach when a lesson is asked                                                                  |

## Drivers

A driver runs these skills inside itself. Drop them from the chain after it. Keep verify, and keep review only where the driver does not run one.

| Driver    | Already runs                                                          |
| --------- | --------------------------------------------------------------------- |
| autopilot | planning, parallel build, QA cycles, reviewer validation              |
| ralph     | ai-slop-cleaner (unless `--no-deslop`), a reviewer pass, re-verify    |
| team      | its own exec → verify → fix stages                                    |
| launch    | interview and spec, team, tdd, code-review, verify, the pr body at C5 |
| ultragoal | ai-slop-cleaner and code-review as its final gate                     |
| babysit   | fix-ci, get-pr-comments, fix-merge-conflicts                          |

## Chains

- Bug: debug → trace (if hypotheses compete) → execute → verify → review → pr → babysit
- Clear feature: plan → approval → execute → verify → review → pr → babysit
- Vague feature: deep-interview → plan → approval → execute → verify → interrogate (if risky) → review → pr
- Governed multi-leg feature: drydock (if no yard) → launch (manual) → pr (if launch did not draft it)
- Foggy effort: drydock (if no tracker) → ask-navigator (manual) → launch (manual)
- Red CI: fix-ci → verify → babysit

## Writing companions

Apply these while writing, not as routed steps.

| Writing                                             | Companion                                                      |
| --------------------------------------------------- | -------------------------------------------------------------- |
| Reply or report to a human                          | minimal-prose-discipline                                       |
| Code                                                | minimal-code-discipline; TypeScript: typescript-best-practices |
| Agent-facing document (CLAUDE.md, spec, skill file) | agent-doc-discipline                                           |
| Human-facing document, PR body, or commit message   | technical-writing                                              |
