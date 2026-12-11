# scripts

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Line-level dedupe for pasted lyrics.

## Key Files

| File               | Description                                                                                                                                                           |
| ------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `dedupe_lyrics.py` | Keeps the first occurrence of each lyric line and drops section labels and `(x2)` repeat marks; writes kept lines to stdout and the kept and removed counts to stderr |

## For AI Agents

- The `key()` function defines what counts as a repeat: punctuation, case, Arabic marks, Devanagari nukta, and Latin accents. Change `SKILL.md` step 1 when `key()`, `_HEADER` or `_REPEAT_MARK` changes.
- The script reads a file path argument or stdin. Pass an absolute path when you run it from the skill folder.

## Dependencies

- Python standard library only, run with `uv run`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
