# references

**Parent context:** `../CLAUDE.md`

## Purpose

Markdown references for the arr stack.

## Key Files

| File               | Description                                                                                                 |
| ------------------ | ----------------------------------------------------------------------------------------------------------- |
| `api-reference.md` | Endpoints, authentication, and quirks; device-agnostic, with `<host>:<port>` placeholders                   |
| `credentials.md`   | Which credential file and key names exist, and how to source them; holds no values                          |
| `device-fetch.md`  | Procedure to read one machine's live values; its output is a device document                                |
| `triage.md`        | Runbooks for an app that is down, a stuck queue, or a red health check; not needed for normal configuration |

## Subdirectories

| Directory  | Purpose                                                     |
| ---------- | ----------------------------------------------------------- |
| `devices/` | One snapshot document per machine (see `devices/CLAUDE.md`) |

## For AI Agents

- Read `triage.md` only when an app is broken; confirm the app is serving before calling its API, as its opening says.
- Device values stay in `devices/` (`../CLAUDE.md`).

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
