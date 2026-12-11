# scripts

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

The suite benchmark that finds the slow part of a pytest suite.

## Key Files

| File       | Description                                                                                                                                 |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| `bench.py` | Measures process costs, collection time, serial and xdist runs, per-file and per-test rankings, and subprocess counts for the slowest tests |

## For AI Agents

- Usage: `uv run scripts/bench.py [suite] [--slow N] [--workers auto] [--no-serial] [--no-xdist]`.
- Keep it stdlib only. It installs pytest and pytest-xdist itself through `uv pip install`. The rules for the spy mode and the failure output are in `../CLAUDE.md`.

## Dependencies

- `uv`, `pytest`, `pytest-xdist` (installed by the script), and `git` for the process-cost probe.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
