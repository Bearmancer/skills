# tests

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Test runner for the letter checker and the reference notes.

## Key Files

| File           | Description                                                                                                            |
| -------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `run_tests.py` | Checks `build_letter.py` and scans every `references/*.md`; prints `ok` or `FAIL` per check and exits 1 on any failure |

## For AI Agents

- Run it with `uv run tests/run_tests.py`. It needs the `reportlab` package.
- A failing reference is reworded, not exempted. The rule that a reference must cite a read source is in `../CLAUDE.md`.

## Dependencies

- `uv` and `reportlab`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
