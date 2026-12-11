# complaints-and-escalations

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Skill for drafting complaint letters and escalation plans against companies and government bodies in India. It holds the workflow, the law and escalation reference notes, a letter-checking PDF builder, and that builder's tests.

## Key Files

| File       | Description                                       |
| ---------- | ------------------------------------------------- |
| `SKILL.md` | Entry point: rules, phase 0 to 6 workflow, limits |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                                                                                                                                                               |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `references/` | Read-on-demand notes: `law-map.md` (sections, limitation, forum values, old-to-new code map), `escalation-maps.md` (ladders per sector), `case-law.md` (how to find and read Acts and judgments), `stress-test.md` (case audit questions), `letter-template.md` (letter layout, writing rules, variants) (see `references/CLAUDE.md`) |
| `scripts/`    | `build_letter.py`: scans a letter `.md` for leftovers, then renders a PDF beside it (see `scripts/CLAUDE.md`)                                                                                                                                                                                                                         |
| `tests/`      | `run_tests.py`: checks `build_letter.py` and scans `references/*.md` (see `tests/CLAUDE.md`)                                                                                                                                                                                                                                          |

## For AI Agents

- The letter checks live in `scripts/build_letter.py` and are restated in `references/letter-template.md` (no brackets, underscores or placeholder words; a full date, an email and a ten-digit mobile number must be present). Change the script, the template and the cases in `tests/run_tests.py` together.
- Letters are plain paragraphs and numbered or dashed lists: the scan rejects `|`, `[..]`, `{..}`, `<..>` and links.
- The threat-wording check is skipped only when the second argument is `police`.
- `tests/run_tests.py` fails any `references/*.md` that contains `, confirm)`, `unconfirmed`, `not read`, `unread`, or the host `indiacode.nic.in`. Reword such notes; cite `indiacode.gov.in`. Reason: unread or superseded sources must not sit in the references.
- `build_letter.py` loads Nirmala fonts from the Windows fonts folder, so the PDF step runs on Windows only.
- Add a new sector ladder to `references/escalation-maps.md` only after reading it from the regulator's own text, per the file's header.

## Dependencies

- `uv` runs both scripts.
- `reportlab` (PDF rendering), installed with `uv pip install reportlab`.
- Windows fonts `Nirmala.ttf` and `NirmalaB.ttf`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
