# phases

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

The research phases, run in order by `driver.py`: discover, ingest, write, verify, then ship.

## Key Files

| File          | Description                                                                      |
| ------------- | -------------------------------------------------------------------------------- |
| `__init__.py` | Registers the phases and their handlers with `driver`, `infer_mode` and `ledger` |
| `common.py`   | Helpers shared by the phases                                                     |
| `discover.py` | Discover phase                                                                   |
| `ingest.py`   | Ingest phase; uses `agents`, `ledger` and `media`                                |
| `write.py`    | Write phase                                                                      |
| `verify.py`   | Verify phase                                                                     |
| `ship.py`     | Ship phase: publishes the result                                                 |

## For AI Agents

- Register a new phase or handler in `__init__.py`. An unregistered phase never runs.
- A phase that needs an AI answer writes an ask and exits. The agent answers, and the run resumes.
- A phase validates the required fields of an answer before it uses the answer.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
