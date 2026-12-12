# code-modernization

**Parent context:** `../CLAUDE.md`

## Purpose

One skill that makes Kotlin and Python code use current forms. `SKILL.md` routes by language to a playbook; each playbook carries that language's never-write list, old-to-new syntax and review format. Kotlin adds reference notes and a regex scanner; Python adds measured host facts. Merged from the former `kotlin-modernization` and `python-modernization` skills.

## Key Files

| File                   | Description                                                                             |
| ---------------------- | --------------------------------------------------------------------------------------- |
| `SKILL.md`             | Entry point: language router and the discipline both playbooks share                    |
| `references/kotlin.md` | Kotlin playbook: never-write, commands, syntax lists, structure cuts, review mode       |
| `references/python.md` | Python playbook: never-write, `uv` commands, syntax tables, structure cuts, review mode |

## Subdirectories

| Directory     | Purpose                                                                                            |
| ------------- | -------------------------------------------------------------------------------------------------- |
| `references/` | The two playbooks, `kotlin/` detail notes, `python/host.md` (see `references/CLAUDE.md`)           |
| `scripts/`    | `scan_kotlin_antipatterns.py`: regex scanner for Kotlin and build config (see `scripts/CLAUDE.md`) |

## For AI Agents

- Open `SKILL.md`, then only the playbook for the language in play.
- Each playbook is its own style guide: it applies to every code block in it. Keep examples comment-free and unannotated.
- Kotlin: each scanner rule is a `Rule(...)` entry in `RULES` with an id, severity, `since` version, file extensions, pattern, message and fix. `--list-rules` prints the table.
- Kotlin: a rule whose `since` is newer than `--target` is reported as `info` with an UPCOMING prefix. Set `since` to the version where the old form changes state, or the downgrade is wrong.
- Kotlin: a rule whose replacement needs a compiler flag or opt-in carries `experimental=True` and appears only with `--include-experimental`. Reason: the playbook forbids writing flagged forms unasked.
- Kotlin: the scanner exits 1 on any `error` finding, and on `warn` only with `--strict`. It skips commented lines and the directories in `SKIP_DIRS`.
- Kotlin: the playbook syntax lists, the `references/kotlin/` notes and the scanner rules describe the same replacements. Change them together.
- Kotlin: `references/kotlin/version-gates.md` holds a dated release timeline and stability tiers; refresh them when the target compiler moves.
- Python: the playbook sends environment trouble to `references/python/host.md`. Put host-specific measurements there. Re-measure before editing a claim, and keep the measurement beside it.
- Python: `host.md` names the guard file `python-rules.js` as the source of which `uv tool` subcommands are allowed. That file is outside this folder; check it before changing the command rules. The banned-command list in `references/python.md` mirrors the host guard, so a rule change needs the guard changed too.

## Dependencies

- `uv`

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
