# post

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Helpers for calls to vendor REST APIs, run as `rr vendor <name>`.

## Key Files

| File                | Description                                                                                                                         |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| `__init__.py`       | Package marker                                                                                                                      |
| `common.py`         | Shared helpers for the vendor scripts                                                                                               |
| `vendor_request.py` | Generic vendor REST call, for a vendor with no CLI or a call the CLI does not expose                                                |
| `exa_agent_run.py`  | Stops or cancels an Exa agent run; `stop` keeps the results so far, `cancel` drops the run with no results. Both bill accrued usage |
| `exa_batches.py`    | Exa batches (beta): start, status, and cancel                                                                                       |

## For AI Agents

- Create an Exa agent run with `rr vendor exa POST /agent/runs`, then poll it with `GET /agent/runs/<id>`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
