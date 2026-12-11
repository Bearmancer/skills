# kotlin-modernization

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Skill that makes Kotlin code and build config use current forms instead of superseded ones. It pairs an old-to-new rule list with reference notes and a regex scanner that flags the old forms.

## Key Files

| File       | Description                                                                                          |
| ---------- | ---------------------------------------------------------------------------------------------------- |
| `SKILL.md` | Entry point: never-write list, commands, old-to-new syntax lists, structure cuts, review-mode format |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                                               |
| ------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `references/` | Detail with code samples: `language.md`, `stdlib.md`, `build-tooling.md`, `web-wasm-native.md`, and `version-gates.md` (which version made each feature stable, experimental or flagged) (see `references/CLAUDE.md`) |
| `scripts/`    | `scan_antipatterns.py`: regex scanner over `.kt`, `.kts`, `.gradle`, `.properties`, `.toml`, `.xml` and Wasm JS/TS files (see `scripts/CLAUDE.md`)                                                                    |

## For AI Agents

- Each scanner rule is a `Rule(...)` entry in `RULES` with an id, severity, `since` version, file extensions, pattern, message and fix. `--list-rules` prints the table.
- A rule whose `since` is newer than `--target` is reported as `info` with an UPCOMING prefix. Set `since` to the version where the old form changes state, or the downgrade is wrong.
- A rule whose replacement needs a compiler flag or opt-in carries `experimental=True` and appears only with `--include-experimental`. Reason: `SKILL.md` forbids writing flagged forms unasked.
- The scanner exits 1 on any `error` finding, and on `warn` only with `--strict`.
- It skips commented lines and the directories in `SKIP_DIRS`.
- `SKILL.md` syntax lists, the `references/` notes and the scanner rules describe the same replacements. Change them together.
- `references/version-gates.md` holds a dated release timeline and stability tiers; refresh them when the target compiler moves.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
