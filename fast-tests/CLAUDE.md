# fast-tests

**Parent context:** `../CLAUDE.md`

## Purpose

A measure-first method for cutting slow pytest suites, plus the benchmark script whose spawn counts the cost model and cuts rest on.

## Key Files

| File       | Description                                                                                    |
| ---------- | ---------------------------------------------------------------------------------------------- |
| `SKILL.md` | Entry point: bench command, cost model, ranked cuts, xdist guidance, anti-patterns, guardrails |

## Subdirectories

| Directory  | Purpose                                                                                                                                                                                   |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `scripts/` | `bench.py`, the suite benchmark (see `scripts/CLAUDE.md`) |

## For AI Agents

- Keep `bench.py` stdlib only: it installs pytest, pytest-xdist and any `--with` packages itself through `uv pip install`.
- `--spy` is internal (`bench.py` re-invokes itself with it to count one test's subprocesses); don't document it as a user flag.
- The spy patches `subprocess.Popen` only; `subprocess.run` sits on `Popen`, so patching both double-counts.
- The spy evicts modules and `sys.path` entries the in-process pytest run added and restores replaced ones, else the target suite's `conftest` overwrites the script's own.
- The script runs pytest with `-W error` and `-p no:cacheprovider`, matching `SKILL.md`; change both together.
- A failed suite run prints `FAILED exit <rc> (not a timing)`. A failure must never print as a timing.

## Dependencies

- `uv` (`uv pip install`, `uv run`)
- `pytest` and `pytest-xdist`, installed into the uv environment by the script
- `git`, only for the process-cost probe

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
