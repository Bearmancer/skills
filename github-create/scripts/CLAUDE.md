# scripts

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Python helpers for the github-create skill: pre-post checks and repo docs for create mode, and census, rebase, purge and CI inspection for housekeeping mode.

## Key Files

| File                | Description                                                                                                                                     |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| `preflight.py`      | Subcommands `latest`, `repodoc`, `learn`, `contract`, `check`, `check-comment`; gates bodies, titles, templates, secrets and PII before posting |
| `ci_checks.py`      | Helpers imported by `preflight.py`: failed-check detection by bucket and failed-log tail                                                        |
| `rebase-gate.py`    | Subcommands `check-rebase` (changed-file allowlist, CHANGELOG deletion limit) and `check-splice`                                                |
| `rebase.py`         | Clones upstream, rebases a PR branch in a scratch workspace, optional `--push` with `--force-with-lease`                                        |
| `sweep.py`          | Account-wide census of authored PRs, issues and forks, excluding personal non-fork repos                                                        |
| `purge_branches.py` | Deletes merged, closed or orphan fork branches that carry no unique commits                                                                     |
| `ci_status.py`      | Reports failed, in-progress and queued checks of one PR                                                                                         |

## For AI Agents

- `preflight.py` writes repo docs under `GITHUB_CREATE_STATE_DIR` when set, else the skill's `repos/` folder. Set the variable for tests or dry runs so nothing lands in the skill.
- Repo-doc writes are guarded by a `<doc>.lock` file; keep every write inside `locked(...)`, because parallel runs share the folder.
- A check counts as failed only when its `bucket` is `fail` or `cancel` (`ci_checks.py`); pending is not failure. Do not switch to raw `state`.
- `rebase.py --push` is only allowed inside a push that lands an executed fix; do not add a standalone freshness-rebase path.
- `rebase-gate.py` is a hyphenated name, so it is run as a script, not imported.

## Dependencies

- `gh` CLI, `git` and `codegraph` called through subprocess
- `ruamel.yaml` (in `preflight.py`)
- Standard library only elsewhere

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
