# lyric-romanizer

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Holds the workflow and reference tables for turning pasted non-English lyrics into a deduplicated Romanized, translated and glossed study sheet. One script handles the line-level dedupe.

## Key Files

| File       | Description                                                                               |
| ---------- | ----------------------------------------------------------------------------------------- |
| `SKILL.md` | Skill entry point: workflow, output format, Hindustani gloss rules, etymology fetch chain |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                              |
| ------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `references/` | `romanization.md`: one ASCII romanization scheme per language; `etymology-sources.md`: which dictionary to use per word layer, lookup procedure, etymology clause style (see `references/CLAUDE.md`) |
| `scripts/`    | `dedupe_lyrics.py`: keeps the first occurrence of each lyric line and drops section labels (see `scripts/CLAUDE.md`)                                                                                 |

## For AI Agents

- `SKILL.md` tells the reader to open only the matching language's section of `references/romanization.md`. Keep one top-level section per language, and keep the contents line at the top in step with the sections.
- The Hindustani scheme uses capital letters only for retroflex sounds, so the rest of each word is lowercase. A new rule in `romanization.md` must not reuse capitals for another meaning.
- The DSAL lookup URLs and the fallback hosts appear in both `SKILL.md` (Fetch chain) and `references/etymology-sources.md` (Verification procedure). Edit both when a host or URL shape changes.
- `dedupe_lyrics.py` writes the kept lines to stdout and the kept and removed counts to stderr, and reads a file path argument or stdin. The path must be absolute when run from the skill folder.
- Its `key()` function defines what counts as a repeat (punctuation, case, Arabic marks, Devanagari nukta, Latin accents). The `_HEADER` and `_REPEAT_MARK` patterns define the labels and `(x2)` suffixes it drops. Change `SKILL.md` step 1 with any of them.

## Dependencies

- Python standard library only in `dedupe_lyrics.py`, run with `uv run`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
