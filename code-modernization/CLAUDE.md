# code-modernization

**Parent context:** `../CLAUDE.md`

## Purpose

Makes Kotlin and Python code use current forms: `SKILL.md` routes by language to a playbook (never-write list, old-to-new syntax, review format); Kotlin adds reference notes and a regex scanner, Python measured host facts. Merged from the former `kotlin-modernization` and `python-modernization` skills.

## Key Files

| File                   | Description                                                                             |
| ---------------------- | --------------------------------------------------------------------------------------- |
| `SKILL.md`             | Entry point: language router and the discipline both playbooks share                    |
| `references/kotlin.md` | Kotlin playbook: never-write, commands, syntax lists, structure cuts, review mode       |
| `references/python.md` | Python playbook: never-write, `uv` commands, syntax tables, structure cuts, review mode |

## Subdirectories

| Directory     | Purpose                                                                                  |
| ------------- | ---------------------------------------------------------------------------------------- |
| `references/` | The two playbooks, `kotlin/` detail notes, `python/host.md` (see `references/CLAUDE.md`) |
| `scripts/`    | `scan_kotlin_antipatterns.py` (see `scripts/CLAUDE.md`)                                  |

## For AI Agents

- Open `SKILL.md`, then only the playbook for the language in play.
- Each playbook's rules apply to its own code blocks: keep examples comment-free and unannotated.
- Kotlin scanner rules: `scripts/CLAUDE.md`. The playbook syntax lists, the `references/kotlin/` notes and the scanner rules describe the same replacements: change them together.
- Kotlin: refresh `references/kotlin/version-gates.md` (dated release timeline, stability tiers) when the target compiler moves.
- Python: host-specific measurements go in `references/python/host.md`, where the playbook sends environment trouble. Re-measure before editing a claim, and keep the measurement beside it.
- Python: `host.md` names the guard file `python-rules.js` as the source of which `uv tool` subcommands are allowed. It is outside this folder: check it before changing the command rules. The banned-command list in `references/python.md` mirrors the host guard; a rule change needs the guard changed too.

## Dependencies

- `uv`

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
