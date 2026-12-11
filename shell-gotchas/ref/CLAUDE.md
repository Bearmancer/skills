# ref

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Measured reference tables for the shell-gotchas skill.

## Key Files

| File                | Description                                                                                                                                               |
| ------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `quoting-matrix.md` | How a payload held in a PowerShell 7 variable survives a pass as one argument to each other runtime, with an `ok` cell where the return is byte-identical |

## For AI Agents

- Each new payload and runtime pair gets a new matrix row. Keep the helper sources listed at the top of the matrix exact.
- The matrix covers a payload passed as one argument only. Inline command-line parsing failures belong in the `SKILL.md` sections.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
