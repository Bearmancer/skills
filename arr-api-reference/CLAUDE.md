# arr-api-reference

**Parent context:** `../CLAUDE.md`

## Purpose

Configuring the Sonarr, Radarr, Prowlarr, SABnzbd, qBittorrent, Emby and Bazarr stack through HTTP APIs and on-disk config: API reference, per-device snapshots, runbooks, Python helpers.

## Key Files

| File       | Description                                                                                        |
| ---------- | -------------------------------------------------------------------------------------------------- |
| `SKILL.md` | Skill entry point: device identification, reference routing, category wiring, backup, script index |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                                                                                                                                                                               |
| ------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `references/` | API reference, credentials, device fetch, triage, device snapshots (see `references/CLAUDE.md`) |
| `scripts/` | Python helpers (see `scripts/CLAUDE.md`) |

## For AI Agents

- A device value (hostname, IP, port, path, drive, login, service name) belongs only in `references/devices/<device>.md`. Other docs and scripts use placeholders such as `<host>:<port>`. Why: copies drift and an agent acts on the first one it reads.
- Never write a credential value into any file here. `references/credentials.md` lists only file and key names. Why: each key is the sole gate on its app's API.
- Script rules: `scripts/CLAUDE.md`.

## Dependencies

- See `scripts/CLAUDE.md`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
