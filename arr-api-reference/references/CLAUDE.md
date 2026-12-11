# references

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Markdown references for the Sonarr, Radarr, Prowlarr, SABnzbd, qBittorrent, Emby and Bazarr stack: the device-agnostic API reference, credential file names, the procedure to read one machine's live values, and runbooks for a broken stack.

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

- Read `triage.md` only when an app is broken. Confirm the app is serving before you call its API, as its opening section says.
- Keep device values out of these files. The device documents hold them.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
