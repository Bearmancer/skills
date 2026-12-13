# scripts

**Parent context:** `../CLAUDE.md`

## Purpose

The form server and its host wrapper for the decision-form skill.

## Key Files

| File       | Description                                                                                                                                    |
| ---------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| `form.py` | Validates the question file, creates the secret gist, serves the page, reads answers (`prepare`, `serve`, `read`) |
| `host.ps1` | `up` and `down` wrapper that runs the server as a scheduled task behind `tailscale serve`; `up` refuses a port held by another process         |

## For AI Agents

- Validator (`BUNDLED`, `SHAPE`) and folder-name rules: `../CLAUDE.md`.

## Dependencies

- See `../CLAUDE.md`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
