# ref

**Parent context:** `../CLAUDE.md`

## Purpose

Measured reference tables for the shell-gotchas skill.

## Key Files

| File                | Description                                                                                                                                               |
| ------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `quoting-matrix.md` | How a payload held in a PowerShell 7 variable survives a pass as one argument to each other runtime, with an `ok` cell where the return is byte-identical |

## For AI Agents

- Each new payload and runtime pair gets a new row; keep the helper sources at the top of the matrix exact.
- The matrix covers only a payload held in a variable and passed as one argument; inline command-line parsing failures belong in `SKILL.md`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
