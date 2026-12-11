# scripts

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Letter checker and PDF builder for complaint letters.

## Key Files

| File              | Description                                                                                                                                                                                                        |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `build_letter.py` | Scans a letter `.md` for leftover brackets, placeholder words and links, requires a full date, an email and a ten-digit mobile number, then renders `<letter>.pdf` beside it; exits 1 and writes no PDF on failure |

## For AI Agents

- Usage: `uv run build_letter.py <letter.md> [police]`. The second argument `police` skips the threat-wording check, for letters to the police or a Magistrate.
- The checks here restate `references/letter-template.md`. Change the script, the template and the cases in `tests/run_tests.py` together.

## Dependencies

- `uv`, and the `reportlab` package.
- The Nirmala fonts from the Windows fonts folder, so the PDF step runs on Windows only.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
