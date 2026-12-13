# github-create

**Parent context:** `../CLAUDE.md`

## Purpose

Filing issues and PRs on third-party GitHub repos, and sweeping the account's own open PRs, issues and fork branches.

## Key Files

| File       | Description                                                       |
| ---------- | ----------------------------------------------------------------- |
| `SKILL.md` | Skill entry point: create mode, housekeeping mode and their gates |

## Subdirectories

| Directory     | Purpose                                                                                                                                                              |
| ------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `references/` | Protocol docs `SKILL.md` reads (see `references/CLAUDE.md`) |
| `repos/`      | One `<owner>__<repo>.md` per repo the skill has filed against: CI/CD contract and Learnings (see `repos/CLAUDE.md`)                                                  |
| `scripts/` | Python helpers run with `uv run` (see `scripts/CLAUDE.md`) |

## For AI Agents

- Files in `repos/` are written by `preflight.py repodoc` and `learn`; edit them through those commands, never by hand: `repodoc` regenerates the CI/CD contract block each run.
- After `repodoc` changes a repo doc, regenerate its row in `references/ci-harvest.md`; that table is counted from the docs.
- `references/branch-hygiene.md` is the single home of branch purge criteria (`references/sweep.md` points to it).
- `scripts/preflight.py` imports `scripts/ci_checks.py` by path insert; keep the two in the same folder.
- Scripts exit non-zero on a failed census, listing or probe (fail closed); a partial result must never read as a clean run.
- Ref names in REST paths are percent-encoded with `quote(name, safe="/")` in `purge_branches.py` and `preflight.py`, because `gh api` cuts a raw path at `#` and `?`.

## Dependencies

- `gh` CLI, `git`, and `codegraph` (`preflight.py latest` checks `gh` and `codegraph` against their latest releases)
- `ruamel.yaml`, imported by `scripts/preflight.py` to parse issue forms and templates
- `uv` to run the scripts

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
