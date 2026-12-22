---
name: github-create
description: "Third-party GitHub repos: file an issue, PR or feature request, or triage your own open PRs, reviews and fork branches there. Needs a signed-in gh."
---

# github-create

Two modes, both for third-party repos only and both unattended:

- **Create:** file or adopt an issue, then a proven fix PR. Read [create-path.md](references/create-path.md) in full before the run and follow its steps.
- **Housekeeping:** a sweep, audit or clean-up of the account's own open PRs, review requests, issues and fork branches. Read [sweep.md](references/sweep.md) before any mutation and follow it.

## Rules for both modes

- **Proof or no post.** A reviewer can check every claim against source, diff or demo alone. A claim without proof is cut; a post without proof is not filed.
- **Every step runs in full.** The stops are mechanical and fail closed: a check that cannot answer counts as failed. When a stop fires, report the printed reason and do what that step says.
- **With no user to ask,** create mode takes the smaller reversible option (narrower scope, fewer claims) and records it under Decisions; housekeeping decides by [its own rule](references/sweep.md#run-until-exhausted). A thread that needs a maintainer's decision stays `needs-triage`, with the question in the comment.
- **Reviews and rebases on the account's own PRs** follow [the executed-fix gate](references/method.md#the-executed-fix-gate) in both modes.

## Shape of a create run

| What you have                                                                                                            | What you file                                                                                 |
| ------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------- |
| A symptom, no fix, or an unclear cause                                                                                   | An issue                                                                                      |
| A missing capability                                                                                                     | A feature issue, then the PR that implements it                                               |
| A fix for an existing bug, or a root cause confirmed in the repo's own code with the fix building and green in the clone | An issue, then the fix PR with `Fixes #<n>` and the filed number, provided the repo takes PRs |

An existing thread on the same mechanism, or a CONTRIBUTING rule, can change the shape: [closure table](references/method.md#closure-table).

## Commands

A script name in these files means `uv run <skill dir>/scripts/<name>`; `preflight` is `preflight.py` and `rebase-gate` is `rebase-gate.py`. `--help` lists the flags. `repodoc`, `contract` and `check` read YAML: run `uv pip install ruamel.yaml` once.

## Report

Open with the number of items still open, then the URLs, the preflight result, the Decisions taken, the Learnings recorded in this run, and what waits on others.
