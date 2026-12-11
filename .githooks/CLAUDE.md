# .githooks

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Git hooks for this repository. The hooks run only when a clone sets `core.hooksPath` to `.githooks`.

## Key Files

| File         | Description                                                                                   |
| ------------ | --------------------------------------------------------------------------------------------- |
| `pre-commit` | Runs `dprint fmt` on the whole repository, then re-stages the files the commit already staged |

## For AI Agents

- The hook formats the whole repository, not only the staged files. Run `dprint check` first to see which files it would change.
- The hook re-stages every staged file. A staged file you did not write is re-staged too, so inspect the index before committing.
- Do not bypass the hook with `--no-verify`. If it fails, fix the cause.

## Dependencies

- `dprint` on PATH, with plugins pinned in `dprint.json` at the repository root.
- `git`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
