# python-modernization

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Holds the skill that sets how Python is written and run on this host: shortest code, one CPython target, `uv` for every command. `SKILL.md` carries the rules and substitution tables; a reference file holds measured facts about the host's uv setup.

## Key Files

| File       | Description                                                                                                   |
| ---------- | ------------------------------------------------------------------------------------------------------------- |
| `SKILL.md` | Entry point: never-write list, allowed commands, old-to-new syntax tables, structure cuts, review-mode format |

## Subdirectories

| Directory     | Purpose                                                                                                |
| ------------- | ------------------------------------------------------------------------------------------------------ |
| `references/` | `host.md`: measured uv and interpreter facts, read on environment trouble (see `references/CLAUDE.md`) |

## For AI Agents

- `SKILL.md` is its own style guide: it applies to every code block in it. Keep examples comment-free and unannotated.
- `SKILL.md` sends environment trouble to `references/host.md`. Put host-specific measurements there, not in `SKILL.md`.
- `references/host.md` records what was measured and where it came from. Re-measure before editing a claim, and keep the measurement beside it.
- `host.md` names the guard file `python-rules.js` as the source of which `uv tool` subcommands are allowed. That file is outside this folder; check it before changing the command rules in `SKILL.md`.
- The banned-command list in `SKILL.md` mirrors the host guard. A rule change here needs the guard changed too.

## Dependencies

- `uv`

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
