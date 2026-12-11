# scripts

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

The form server and its host wrapper for the decision-form skill.

## Key Files

| File       | Description                                                                                                                                    |
| ---------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| `form.py`  | Validates the question file, creates the secret gist, serves the page, and reads answers through the `prepare`, `serve` and `read` subcommands |
| `host.ps1` | `up` and `down` wrapper that runs the server as a scheduled task behind `tailscale serve`; `up` refuses a port held by another process         |

## For AI Agents

- The validator rules (the `BUNDLED` pattern and the `SHAPE` table) must match `SKILL.md`. Change both together. The full rule set is in `../CLAUDE.md`.
- `host.ps1` recognizes its own process by the folder name `decision-form`. Keep `form.py` under a folder with that name.

## Dependencies

- `uv`, `gh`, `tailscale`, and PowerShell 7 with the `ScheduledTasks` and `NetTCPIP` cmdlets.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
