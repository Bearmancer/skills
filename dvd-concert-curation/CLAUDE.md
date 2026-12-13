# dvd-concert-curation

**Parent context:** `../CLAUDE.md`

## Purpose

Turns ripped concert and classical DVD folders into a library of verified, chapter-named works: workflow (`SKILL.md`), naming and verification rules (`references/`), pipeline and audit scripts.

## Key Files

| File       | Description                                                                                               |
| ---------- | --------------------------------------------------------------------------------------------------------- |
| `SKILL.md` | Skill entry point: ground rules, tool-by-rip-shape table, pipeline steps 0-5, filing audit, title restyle |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                                                                                                  |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `references/` | `naming-and-chapters.md`, `verification.md` (see `references/CLAUDE.md`) |
| `scripts/` | Python and PowerShell pipeline, audit and test scripts (see `scripts/CLAUDE.md`) |

## For AI Agents

- `SKILL.md` names `references/naming-and-chapters.md` and `references/verification.md`; a rename fixes the pointers in the same edit.
- Keep a rule in one home: ground rules and pipeline steps in `SKILL.md`, naming in `naming-and-chapters.md`, check tolerances and runlog shapes in `verification.md`. Both references restate a few `SKILL.md` rules (staging, delete-after-verify): edit every copy.
- Per-machine paths come from the `DVD_LIBRARY`, `DVD_STAGING`, `DVD_SOURCES`, `DVD_SPOKEN` and `DVD_WORK` environment variables, with defaults in the scripts. Never write a machine path into the docs as a requirement.
- `SKILL.md` and the references record owner rulings; a changed ruling rewrites each doc that states it.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
