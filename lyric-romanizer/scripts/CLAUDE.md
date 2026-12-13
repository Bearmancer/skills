# scripts

**Parent context:** `../CLAUDE.md`

## Purpose

Line-level dedupe for pasted lyrics.

## Key Files

| File               | Description                                                                                                                                                           |
| ------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `dedupe_lyrics.py` | Keeps the first occurrence of each lyric line and drops section labels and `(x2)` repeat marks; writes kept lines to stdout and the kept and removed counts to stderr |

## For AI Agents

- `key()`, `_HEADER`, `_REPEAT_MARK` and absolute-path rules: `../CLAUDE.md`.

## Dependencies

- See `../CLAUDE.md`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
