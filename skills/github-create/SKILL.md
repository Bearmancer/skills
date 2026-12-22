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
- **Check before every post or edit:** [redact](references/method.md#redact) it, run the [URL audit](references/bodies.md#url-audit), then run `preflight check` on a body or `preflight check-comment` on a comment.
- **Every step runs in full.** The stops (preflight, the URL audit, the loop limits) are mechanical and fail closed: a check that cannot answer counts as failed. When a stop fires, report the printed reason and do what that step says.
- **With no user to ask,** create mode takes the smaller reversible option (narrower scope, fewer claims) and records it under Decisions; housekeeping decides by [its own rule](references/sweep.md#run-until-exhausted). A thread that needs a maintainer's decision stays `needs-triage`, with the question in the comment.
- **Reviews and rebases on the account's own PRs** follow [the executed-fix gate](references/method.md#the-executed-fix-gate) in both modes. Read it before the first push, rebase or reply on one.

## Shape of a create run

| What you have                                                                                                            | What you file                                                                                 |
| ------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------- |
| A symptom, no fix, or an unclear cause                                                                                   | An issue                                                                                      |
| A missing capability                                                                                                     | A feature issue, then the PR that implements it                                               |
| A fix for an existing bug, or a root cause confirmed in the repo's own code with the fix building and green in the clone | An issue, then the fix PR with `Fixes #<n>` and the filed number, provided the repo takes PRs |

An existing thread on the same mechanism, or a CONTRIBUTING rule, can change the shape: [closure table](references/method.md#closure-table).

## Commands

- **Scripts:** a script name in these files means `uv run --no-project <skill dir>/scripts/<name>`, and `preflight`, `workspace`, `local_ci` and `rebase-gate` are the `.py` files of those names. `--no-project` keeps uv from using a Python project it finds in the clone and writing `.venv` and `uv.lock` there. `--help` lists the flags. `local_ci` and `preflight`'s `repodoc`, `contract` and `check` need `uv pip install ruamel.yaml` once.
- **Shell:** run the commands in PowerShell 7.4 or later (`pwsh`). Older versions can drop a double quote inside an argument or re-encode `>` output, which corrupts a body.
- **Text you pass as an argument** (a title, a note) goes in single quotes, with any `'` in it doubled, because PowerShell rewrites backticks and `$` inside double quotes.

## Report

Open with the number of items still open, then the URLs, the preflight result, the Decisions taken, the Learnings recorded in this run, any folder that the clean-up kept, any code read without an index, and what waits on others.
