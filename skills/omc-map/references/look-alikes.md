# Look-alikes

Every OMC skill, by phase, beside the ones it is mistaken for. The line above a group is the question that separates them: keep one skill per answer. `omc.py skills` shows which ones only the user can start.

## Contents

- [Intake](#intake): what is the task?
- [Plan](#plan): how will it be done, and in which shape?
- [Build](#build): do it, or find out what is wrong
- [Check](#check): is it right?
- [Ship](#ship): pull requests, releases and docs
- [Close](#close): catch up, hand over, keep what was learned
- [Any phase](#any-phase): explain, look up, measure
- [While writing](#while-writing): rules to apply, not steps
- [Setup](#setup): OMC itself

## Intake

What is unclear?

- `sharpen`: the brief is vague, but its consumer and its done-check can be named. Asks one question at most.
- `deep-interview`: the requirements are missing. Asks until the ambiguity score is low.
- `in-your-own-words`: nothing is; the user wants the task played back.
- `reframe`: the right word for the thing.
- `intent`: the requirements sit in the chat log of someone who isn't an engineer.
- `ask-navigator`: the destination itself, or the first three decisions can't even be stated. Its map is issues in the repo's tracker, one ticket per session.
- `recall`: nothing is, but the work began in an earlier session. It reads OMC's saved state, before you ask the user anything.
- `goal-draft`: only the wording of a `/goal` condition. It writes it, and the user sets it.

External work has arrived. What does the user want from it?

- `harbor`: each issue and PR verified, and a list of decisions to sign.
- `plan-clusters`: a pile of issues grouped by root cause.

## Plan

How sure must the plan be?

- `omc-plan`: one plan, after a short interview if the request is broad. `--review` judges a plan that exists.
- `ralplan`: the same skill with `--consensus`: planner, architect and critic must agree. For high risk.
- `sdd`: spec, plan and test-first build in one, kept in the repo under `spec/<name>/`. It replaces plan and build.
- `launch`: the feature needs tickets and sign-offs. See the drivers in [SKILL.md](../SKILL.md#drivers).

Which shape should it have?

- `architect`: sketches two shapes and picks one, before code that crosses a function boundary. OMC also has an agent of this name.
- `arena`: builds several candidates in full and grafts the best parts. Costly.
- `loft`: a throwaway artifact, for a question that has to be seen.
- `blast-radius`: the shape is known; what could it break outside the diff?
- `co-change`: the files that this change must also touch, from the repo's own table.

What do you need to know about the codebase?

- `how`: one subsystem explained.
- `learn-codebase`: every source file read in full before work starts.
- `pathfinder`: features as flowcharts, with duplicated concerns.
- `architecture-survey`: where the code gets harder to change. Reports only.

What should the repo carry for the next agent?

- `deepinit`: an `AGENTS.md` in every folder.
- `drydock`: `CLAUDE.md` and `GLOSSARY.md`, which `launch` insists on.

## Build

Something is wrong. What?

- `debug`: an OMC workflow or the session itself misbehaves. A broken installation goes to `omc-doctor`. For a bug in app code, add `--playbook bug-fix`, or `--playbook perf-issue` when it is slow.
- `trace`: one observation with several competing causes, such as a flaky test. It explains and doesn't fix.
- `agent-quality`: the agent seems duller than before.
- `correct`: the same agent mistake keeps coming back.

How much machinery does the build need?

- `execute`: one approved task. The default. For a refactor, add `--playbook refactoring`.
- `tdd`: tests lead, at seams that the user has approved. Without an approved seam it writes no test.
- A driver: see [SKILL.md](../SKILL.md#drivers).
- `graph`: a declared pipeline that must survive a crash.
- `project-session-manager`: the work needs its own worktree, and maybe a tmux session.

A number must improve. Who judges a round?

- `hillclimb`: one measured metric over many rounds, with one commit per win. A single regression goes to `debug --playbook perf-issue`.
- `autoresearch`: an evaluator that says pass or fail.
- `self-improve`: a tournament of parallel candidates.

A narrow job with an owner of its own:

- `ai-slop-cleaner`: code that works but is bloated. `--comments` audits comments, `--agent-docs` audits agent instructions, `--review` only reports.
- `blue-green-deploy`: a two-colour deploy with the project's own script.
- `bot-webhook-ui`: a page with one button that calls a bot's webhook.
- `data-analysis`: a question about a CSV, Parquet or JSON file.
- `video-pipeline`: a video made by a team of agents.

## Check

What is in doubt?

- `verify`: whether it works. Evidence, no opinion. Last before anyone says done.
- `omc-review`: whether it is good. Never by the context that wrote it.
- `interrogate`: whether it survives an attack by three separate reviewers. For contested or risky work, on top of a review.
- `benchmark-checklist`: whether a number is real.
- `visual-verdict`: whether a screenshot matches a reference image.
- `design-audit`: whether a design is good, with no reference to compare against.
- `actions-audit`: whether staged scripts and workflow files are safe to commit.

The repo should be able to check itself. By what?

- `create-verification-skill`: driving the real app. `maintain-verification-skill` when that skill has drifted.
- `create-formal-verification-skill`: a proof of one promise that tests can't reach. `maintain-formal-verification-skill` when the code has moved on.
- `statechart`: a flow or protocol, modelled in TLA+, checked and drawn as states. Also inspects a Lean theorem that already exists.

## Ship

Where is the PR?

- `pr`: not open yet. Writes the body from the evidence there is.
- `stacked-delivery`: several, each depending on the last.
- `babysit`: open. One reading per call, and it uses the next three itself when it finds a blocker. Call one directly when that is the job.
- `fix-ci`: red checks. `get-pr-comments`: review threads. `fix-merge-conflicts`: conflicts, on a branch you own.
- `pr-program`: in several repositories. One status over all of them.
- `standup`: several branches that must agree on how to merge.

It is out, or about to be:

- `release`: cuts the version, by rules it derives from the repo.
- `release-watch`: watches a published version for a day.
- `doc-sync`: brings the docs in line with what shipped.
- `doc-delivery`: exports one Markdown file to Word, PowerPoint or PDF.

## Close

What was missed?

- `ketchup`: what happened since the user's last message, and what waits on them. `ketchup-video` shows it as a video.
- `session-flow`: how this conversation got here.
- `what-did-i-get-done`: the commits of a period.
- `repo-health`: trends in issues and PRs.
- `screenpipe`: what was on the screen, from a local recorder.

What should outlast the session?

- `handoff`: the state of this work, for the next session.
- `task-list`: the list of open tasks.
- `beads`: tasks and their dependencies, in a repo that has `.beads/`.
- `remember`: this session's findings, each put where it belongs. `wiki`: knowledge that grows.
- `show-me-your-work`: each decision with its reason, written while the work runs.

What should change because of it?

- `reflect`: this session's lessons become edits to skills.
- `skillify`: this session's workflow becomes a skill.
- `refit`: friction across many sessions becomes checks and tools.
- `personal-mode`: the user's working style becomes a profile.

## Any phase

- `why`: why the code is as it is, from its history. `teach`: `how` and `why` as one lesson.
- `research`: an open question. `external-context`: the docs of a library, read by several agents at once.
- `ask`: a second model's opinion, through its command line.
- `diagram`: a shape that prose can't carry.
- `bro`: the last reply again, in plain words.
- `principles`: guardrails for a brief you hand to an agent.
- `agent-topology`: whether a multi-agent setup earns its cost.
- `figure-it-out`: a procedure for a job that no skill owns.
- `cancel`: ends a mode that is still running.

## While writing

Load the one that fits together with the step that writes: rewriting a document is `execute` with `technical-writing`. They are not steps of a chain by themselves.

- `minimal-prose-discipline`: a reply to a person.
- `technical-writing`: a document, PR body or commit message that people read.
- `agent-doc-discipline`: a file that agents read.
- `minimal-code-discipline`: code. `typescript-best-practices` as well for TypeScript.

## Setup

- `omc-setup` installs or refreshes OMC, `omc-doctor` finds out what is wrong with it, and `whats-new` asks about switches that wait for a decision.
- `hud`: the status line. `configure-notifications`: messages to Telegram, Discord or Slack.
- `models`: which model plays which role. `accounts`: which provider account pays.
- `guard`: asks before destructive commands, or limits edits to one folder. `km`: a mode for document work.
- `skill`: lists and edits skills. `map`: OMC's own table of jobs.

`guard`, `km`, `task-list` and `handoff` do all or part of their job only while an environment variable is set. Each body names its own, and `guard` needs it before the session starts.
