# workflows

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

GitHub Actions workflows for this repository. One workflow runs the `research-rigorously` selfcheck.

## Key Files

| File                                | Description                                                                                                                                                    |
| ----------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `research-rigorously-selfcheck.yml` | Runs the full `research-rigorously` selfcheck on pull requests, and on pushes to `main`, when files under `research-rigorously/**` or the workflow file change |

## For AI Agents

- The path filter is the only trigger. A change outside `research-rigorously/` does not run this check.
- Keep the path list in step with the skill folder name. A rename of `research-rigorously/` leaves the workflow watching a path that no longer changes.
- The root CLAUDE.md states the selfcheck must run in full, not a subset. Do not narrow the job to one test.

## Dependencies

- `actions/checkout` and `astral-sh/setup-uv`, named in the root CLAUDE.md.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
