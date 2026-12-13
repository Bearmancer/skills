# shell-gotchas

**Parent context:** `../CLAUDE.md`

## Purpose

Verified shell failure modes on this Windows host (PowerShell, git-bash, Bun, gh, .NET CLI, JSON tools), checked before debugging a shell error from scratch.

## Key Files

| File       | Description                                                             |
| ---------- | ----------------------------------------------------------------------- |
| `SKILL.md` | Entry point: gotcha entries grouped by shell or tool, each with its fix |

## Subdirectories

| Directory | Purpose                                                                                                                                     |
| --------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| `ref/` | `quoting-matrix.md` (see `ref/CLAUDE.md`) |

## For AI Agents

- The folder is `ref/`, not `references/`. `SKILL.md` links `ref/quoting-matrix.md` by that name.
- Add an entry only with observed evidence (error text or result) and its fix beside it.
- `[This shell tool only]` marks the agent shell tool's own parsing layer; keep it so the entry is not read as general PowerShell or bash behavior.
- Matrix scope and row rules: `ref/CLAUDE.md`.
- Never weaken the first working-patterns entry (a gotcha is not permission to stop processes or change machine state).

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
