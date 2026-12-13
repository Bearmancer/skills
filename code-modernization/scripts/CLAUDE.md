# scripts

**Parent context:** `../CLAUDE.md`

## Purpose

Regex scanner that flags outdated Kotlin and build-config forms.

## Key Files

| File                          | Description                                                                                                                                                                   |
| ----------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `scan_kotlin_antipatterns.py` | Scans `.kt`, `.kts`, `.gradle`, `.properties`, `.toml`, `.xml`, and Wasm JS/TS files; reports `file:line` with a replacement and the version where the old form changed state |

## For AI Agents

- Each check is a `Rule(...)` entry in `RULES` (id, severity, `since` version, file extensions, pattern, message, fix); `--list-rules` prints the table.
- A rule whose `since` is newer than `--target` reports as `info` with an UPCOMING prefix. Set `since` to the version where the old form changed state, or the downgrade is wrong.
- A rule that needs a compiler flag or opt-in carries `experimental=True` and appears only with `--include-experimental`: the playbook forbids writing flagged forms unasked.
- The scanner exits 1 on an `error` finding, and on `warn` only with `--strict`. It skips commented lines and the directories in `SKIP_DIRS`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
