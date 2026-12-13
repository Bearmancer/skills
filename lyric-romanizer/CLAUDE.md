# lyric-romanizer

**Parent context:** `../CLAUDE.md`

## Purpose

Turns pasted non-English lyrics into a deduplicated Romanized, translated and glossed study sheet; one script dedupes lines.

## Key Files

| File       | Description                                                                               |
| ---------- | ----------------------------------------------------------------------------------------- |
| `SKILL.md` | Skill entry point: workflow, output format, Hindustani gloss rules, etymology fetch chain |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                              |
| ------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `references/` | `romanization.md`, `etymology-sources.md` (see `references/CLAUDE.md`) |
| `scripts/` | `dedupe_lyrics.py` (see `scripts/CLAUDE.md`) |

## For AI Agents

- `SKILL.md` tells the reader to open only the matching language's section of `references/romanization.md`. Keep one top-level section per language, and keep the contents line at the top in step with the sections.
- The Hindustani scheme uses capital letters only for retroflex sounds, so the rest of each word is lowercase. A new rule in `romanization.md` must not reuse capitals for another meaning.
- The DSAL lookup URLs and the fallback hosts appear in both `SKILL.md` (Fetch chain) and `references/etymology-sources.md` (Verification procedure). Edit both when a host or URL shape changes.
- Its `key()` function defines what counts as a repeat (punctuation, case, Arabic marks, Devanagari nukta, Latin accents). The `_HEADER` and `_REPEAT_MARK` patterns define the labels and `(x2)` suffixes it drops. Change `SKILL.md` step 1 with any of them; the path argument must be absolute when run from the skill folder.

## Dependencies

- Python standard library only in `dedupe_lyrics.py`, run with `uv run`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
