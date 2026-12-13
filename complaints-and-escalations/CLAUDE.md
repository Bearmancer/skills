# complaints-and-escalations

**Parent context:** `../CLAUDE.md`

## Purpose

Drafting complaint letters and escalation plans against companies and government bodies in India: workflow, law and escalation notes, a letter-checking PDF builder and its tests.

## Key Files

| File       | Description                                       |
| ---------- | ------------------------------------------------- |
| `SKILL.md` | Entry point: rules, phase 0 to 6 workflow, limits |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                                                                                                                                                               |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `references/` | Read-on-demand notes (see `references/CLAUDE.md`) |
| `scripts/` | `build_letter.py` (see `scripts/CLAUDE.md`) |
| `tests/` | `run_tests.py` (see `tests/CLAUDE.md`) |

## For AI Agents

- The letter checks live in `scripts/build_letter.py` and are restated in `references/letter-template.md` (no brackets, underscores or placeholder words; a full date, an email and a ten-digit mobile number must be present). Change the script, the template and the cases in `tests/run_tests.py` together.
- Letters are plain paragraphs and numbered or dashed lists: the scan rejects `|`, `[..]`, `{..}`, `<..>` and links.
- The threat-wording check is skipped only when the second argument is `police`.
- `tests/run_tests.py` fails any `references/*.md` that contains `, confirm)`, `unconfirmed`, `not read`, `unread`, or the host `indiacode.nic.in`. Reword such notes, never exempt them; cite `indiacode.gov.in`. Why: unread or outdated sources must not sit in the references.
- `build_letter.py` loads Nirmala fonts from the Windows fonts folder: the PDF step runs on Windows only.
- Add a new sector ladder to `references/escalation-maps.md` only after reading it from the regulator's own text, per the file's header.

## Dependencies

- `uv` runs both scripts.
- `reportlab` (PDF rendering), installed with `uv pip install reportlab`.
- Windows fonts `Nirmala.ttf` and `NirmalaB.ttf`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
