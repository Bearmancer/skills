# tests

**Parent context:** `../CLAUDE.md`

## Purpose

Test runner for the letter checker and the reference notes.

## Key Files

| File           | Description                                                                                                            |
| -------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `run_tests.py` | Checks `build_letter.py` and scans every `references/*.md`; prints `ok` or `FAIL` per check and exits 1 on any failure |

## For AI Agents

- Run with `uv run tests/run_tests.py` (needs `reportlab`).
- Rewording rule for failing references: `../CLAUDE.md`.

## Dependencies

- See `../CLAUDE.md`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
