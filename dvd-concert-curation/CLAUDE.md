# dvd-concert-curation

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Skill for turning ripped concert and classical DVD folders into a library of verified, chapter-named works. It holds the workflow (`SKILL.md`), the naming and verification rules (`references/`), and the scripts that run, check and audit the pipeline.

## Key Files

| File       | Description                                                                                               |
| ---------- | --------------------------------------------------------------------------------------------------------- |
| `SKILL.md` | Skill entry point: ground rules, tool-by-rip-shape table, pipeline steps 0-5, filing audit, title restyle |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                                                                                                  |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `references/` | Detail docs `SKILL.md` links to: `naming-and-chapters.md` (filing, output naming, sanitization, chapter and extras rules) and `verification.md` (the checks, runlog rows, strategy B, `firstcurate.py` manifest schema, MKVToolNix gotchas) (see `references/CLAUDE.md`) |
| `scripts/`    | Python and PowerShell pipeline, audit and test scripts; see `scripts/CLAUDE.md` (see `scripts/CLAUDE.md`)                                                                                                                                                                |

## For AI Agents

- `SKILL.md` points to `references/naming-and-chapters.md` and `references/verification.md` by name; keep those filenames, or fix the pointers in the same edit.
- Keep a rule in one home: ground rules and pipeline steps in `SKILL.md`, naming in `naming-and-chapters.md`, check tolerances and runlog shapes in `verification.md`. Both references already restate a few `SKILL.md` rules (staging, delete-after-verify), so edit every copy of a changed rule.
- Per-machine paths come from the `DVD_LIBRARY`, `DVD_STAGING`, `DVD_SOURCES`, `DVD_SPOKEN` and `DVD_WORK` environment variables, with defaults in the scripts. Never write a machine path into the docs as a requirement; `SKILL.md` states another machine sets variables.
- `SKILL.md` and the references record owner rulings; a changed ruling rewrites each doc that states it.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
