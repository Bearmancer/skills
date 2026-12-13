# scripts

**Parent context:** `../CLAUDE.md`

## Purpose

Letter checker and PDF builder for complaint letters.

## Key Files

| File              | Description                                                                                                                                                                                                        |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `build_letter.py` | Scans a letter `.md` for leftover brackets, placeholder words and links, requires a full date, an email and a ten-digit mobile number, then renders `<letter>.pdf` beside it; exits 1 and writes no PDF on failure |

## For AI Agents

- Usage: `uv run build_letter.py <letter.md> [police]`; `police` skips the threat-wording check, for letters to the police or a Magistrate.
- Sync rule with the template and tests: `../CLAUDE.md`.

## Dependencies

- See `../CLAUDE.md`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
