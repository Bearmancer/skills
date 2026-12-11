# scripts

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Regex scanner that flags superseded Kotlin and build-config forms.

## Key Files

| File                   | Description                                                                                                                                                                   |
| ---------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `scan_antipatterns.py` | Scans `.kt`, `.kts`, `.gradle`, `.properties`, `.toml`, `.xml`, and Wasm JS/TS files; reports `file:line` with a replacement and the version where the old form changed state |

## For AI Agents

- Each check is a `Rule(...)` entry in `RULES`. `--list-rules` prints the table.
- A rule whose `since` is newer than `--target` reports as `info` with an UPCOMING prefix. Set `since` to the version where the old form changed state.
- A rule that needs a compiler flag or opt-in carries `experimental=True` and appears only with `--include-experimental`.
- The scanner exits 1 on an `error` finding, and on a `warn` finding only with `--strict`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
