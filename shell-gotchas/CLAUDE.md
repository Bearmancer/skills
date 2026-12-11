# shell-gotchas

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Holds the skill that lists verified shell failure modes on this Windows host (PowerShell, git-bash, Bun, gh, .NET CLI, JSON tools). Agents check it before debugging a shell error from scratch.

## Key Files

| File       | Description                                                             |
| ---------- | ----------------------------------------------------------------------- |
| `SKILL.md` | Entry point: gotcha entries grouped by shell or tool, each with its fix |

## Subdirectories

| Directory | Purpose                                                                                                                                     |
| --------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| `ref/`    | `quoting-matrix.md`: measured table of how payloads survive a pass from PowerShell 7 to other runtimes as an argument (see `ref/CLAUDE.md`) |

## For AI Agents

- The folder is `ref/`, not `references/`. `SKILL.md` links `ref/quoting-matrix.md` by that name.
- Each entry records a failure that was observed here, with the error text or result. Add an entry only with the observed evidence, and put the fix beside it.
- Entries marked `[This shell tool only]` describe the agent shell tool's own parsing layer, not the shells themselves. Keep the marker so they are not read as general PowerShell or bash behavior.
- The matrix covers only a payload held in a variable and passed as one argument. Inline command-line parsing failures go in the `SKILL.md` sections, not in the matrix.
- New payload and runtime pairs get new matrix rows. Each row's helper sources are listed at the top of the matrix; keep them exact.
- The first working-patterns entry says a gotcha is not permission to stop processes or change machine state. Do not weaken it.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
