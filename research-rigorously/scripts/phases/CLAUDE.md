# phases

**Parent context:** `../CLAUDE.md`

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
- Ask-and-exit and answer-validation rules: `../../CLAUDE.md`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
