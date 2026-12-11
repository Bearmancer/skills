# fast-tests

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Holds the fast-tests skill: a measure-first method for cutting slow pytest suites, plus the benchmark script that finds the bottleneck. The skill's cost model and cuts rest on spawn counts that the script reports.

## Key Files

| File       | Description                                                                                    |
| ---------- | ---------------------------------------------------------------------------------------------- |
| `SKILL.md` | Entry point: bench command, cost model, ranked cuts, xdist guidance, anti-patterns, guardrails |

## Subdirectories

| Directory  | Purpose                                                                                                                                                                                   |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `scripts/` | `bench.py`, the suite benchmark: process costs, collection time, serial and xdist runs, per-file and per-test rankings, subprocess counts for the slowest tests (see `scripts/CLAUDE.md`) |

## For AI Agents

- `bench.py` is stdlib only. Keep it so: it installs pytest, pytest-xdist and any `--with` packages itself through `uv pip install`.
- `--spy` is internal: `bench.py` re-invokes itself with it to count subprocesses for one test. Do not document it as a user flag.
- The spy patches `subprocess.Popen` only. `subprocess.run` sits on top of `Popen`, so patching both would double-count every call.
- The spy evicts the modules and `sys.path` entries that the in-process pytest run added and restores replaced ones. Without this, the target suite's `conftest` overwrites the script's own.
- The script runs pytest with `-W error` and `-p no:cacheprovider`, matching the commands in `SKILL.md`. Change both together.
- A failed suite run prints `FAILED exit <rc> (not a timing)`. Keep failures from ever printing as timings.

## Dependencies

- `uv` (`uv pip install`, `uv run`)
- `pytest` and `pytest-xdist`, installed into the uv environment by the script
- `git`, only for the process-cost probe

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
