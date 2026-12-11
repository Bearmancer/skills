# arr-api-reference

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Skill for configuring and locating the Sonarr, Radarr, Prowlarr, SABnzbd, qBittorrent, Emby and Bazarr stack through HTTP APIs and on-disk config. It holds the API reference, per-device snapshots, runbooks, and Python helpers that wrap the calls.

## Key Files

| File       | Description                                                                                        |
| ---------- | -------------------------------------------------------------------------------------------------- |
| `SKILL.md` | Skill entry point: device identification, reference routing, category wiring, backup, script index |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                                                                                                                                                                               |
| ------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `references/` | Markdown references: `api-reference.md` (endpoints, auth, quirks, device-agnostic), `credentials.md` (`~\.secrets` file and key table), `device-fetch.md` (procedure to read one machine's live values), `triage.md` (runbooks for a broken stack), `devices/` (one snapshot doc per machine: `desktop.md`, `laptop.md`) (see `references/CLAUDE.md`) |
| `scripts/`    | Python helpers: `arr_scripts.py` (shared library), `backup_arr_stack.py`, `verify_category_wiring.py`, `emby_log.py`, `qbt_remote_add.py`, `verify_service.py`, `_list_helpers.py` (prints the public names of `arr_scripts`) (see `scripts/CLAUDE.md`)                                                                                               |

## For AI Agents

- A device value (hostname, IP, port, path, drive, login, service name) belongs only in `references/devices/<device>.md`. Other docs and scripts use placeholders such as `<host>:<port>`. Why: copies drift and an agent acts on the first one it reads.
- `references/device-fetch.md` step 9 says a new device doc follows the layout of `references/devices/desktop.md` and carries a snapshot date.
- Never write a credential value into any file here. `references/credentials.md` lists only file and key names. Why: each key is the sole gate on its app's API.
- `scripts/arr_scripts.py` reads ports, binds and paths from the running machine's own config files and hardcodes no device value. Keep it that way.
- `scripts/backup_arr_stack.py`, `scripts/verify_category_wiring.py` and `scripts/_list_helpers.py` import `arr_scripts`, so they must stay beside it.
- `scripts/emby_log.py` exits 1 when a timestamped line fails its header parse. Why: a log-format change must not silently drop lines.
- `scripts/qbt_remote_add.py` uses `paramiko` and not the `ssh`, `scp` or `sftp` CLIs. Why: `references/api-reference.md` says a host-wide `python-rules` guard blocks those binaries.
- `scripts/verify_service.py` is the Servy service check named in `references/api-reference.md` and `references/devices/laptop.md`; it exits 1 on failure.

## Dependencies

- Python packages: `requests` (`arr_scripts.py`, `backup_arr_stack.py`, `verify_category_wiring.py`), `paramiko` (`qbt_remote_add.py`).
- Windows tools called by scripts: `tasklist` and `GoogleDriveFS.exe` (`backup_arr_stack.py`), `servy-cli` and `netsh` (`verify_service.py`).
- Windows environment variables `ProgramData`, `APPDATA`, `LOCALAPPDATA` (`arr_scripts.py`) and `ProgramFiles` (`backup_arr_stack.py`).
- `~/.secrets/*.env` credential files, read by `secrets_env()` in `arr_scripts.py`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
