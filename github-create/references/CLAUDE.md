# references

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Protocol documents that `SKILL.md` reads: the create pipeline, the working method, body layouts, triage, the housekeeping sweep, branch hygiene, the CI table, and a live run record.

## Key Files

| File                | Description                                                                        |
| ------------------- | ---------------------------------------------------------------------------------- |
| `create-path.md`    | Create mode: existing-thread search, then the issue pipeline, then the PR pipeline |
| `method.md`         | Delegation tiers, fix and test rules, and the closure table                        |
| `bodies.md`         | Body layouts for issues and PRs, used only where the repository has no template    |
| `triage.md`         | The state machine for third-party threads                                          |
| `sweep.md`          | Housekeeping mode: the account-wide audit, triage, fix, and branch purge           |
| `branch-hygiene.md` | The single home of the branch purge criteria                                       |
| `ci-harvest.md`     | One row per repository doc, counted from its CI block and Learnings                |
| `live-e2e.md`       | A dated, read-only run of the CI check path on third-party pull requests           |

## For AI Agents

- `branch-hygiene.md` owns the purge criteria. `sweep.md` points to it, so change the rule there only.
- After `preflight.py repodoc` refreshes a repository doc, regenerate its row in `ci-harvest.md`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
