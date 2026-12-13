# scripts

**Parent context:** `../CLAUDE.md`

## Purpose

Benchmark that finds the slow part of a pytest suite.

## Key Files

| File       | Description                                                                                                                                 |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| `bench.py` | Process costs, collection time, serial and xdist runs, per-file and per-test rankings, subprocess counts for the slowest tests |

## For AI Agents

- Usage: `uv run scripts/bench.py [suite] [--slow N] [--workers auto] [--no-serial] [--no-xdist]`.
- Stdlib-only, spy-mode and failure-output rules: `../CLAUDE.md`.

## Dependencies

- `uv`, `pytest`, `pytest-xdist` (installed by the script), and `git` for the process-cost probe.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
