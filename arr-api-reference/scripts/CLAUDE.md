# scripts

**Parent context:** `../CLAUDE.md`

## Purpose

Python helpers that wrap the arr-stack and Emby HTTP calls, check service and category wiring, back up the stack, and send torrents to a remote qBittorrent.

## Key Files

| File                        | Description                                                                                                                     |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| `arr_scripts.py`            | Shared library: reads ports, binds, paths and API keys from this machine's own config and secret files                          |
| `_list_helpers.py`          | Prints the public names of `arr_scripts`                                                                                        |
| `backup_arr_stack.py`       | Backs up the arr stack; imports `arr_scripts`                                                                                   |
| `verify_category_wiring.py` | Checks SABnzbd categories against the download clients of the arr apps; imports `arr_scripts`                                   |
| `emby_log.py`               | Summarizes Emby server logs; `--grep` prints matching lines with their exception lines; exits 1 on an unparsed timestamped line |
| `qbt_remote_add.py`         | Adds every `.torrent` in a folder to a qBittorrent WebUI reachable only over ssh, through paramiko                              |
| `verify_service.py`         | Checks one Windows service and port; exits 1 on failure                                                                         |

## For AI Agents

- `arr_scripts.py` reads ports, binds and paths from the running machine's own config files and hardcodes no device value. Keep it that way (device-value rule: `../CLAUDE.md`).
- `backup_arr_stack.py`, `verify_category_wiring.py` and `_list_helpers.py` import `arr_scripts`: keep them in this folder.
- `emby_log.py` exits 1 when a timestamped line fails its header parse. Why: a log-format change must not silently drop lines.
- `qbt_remote_add.py` uses `paramiko`, not the `ssh`, `scp` or `sftp` CLIs. Why: a host-wide `python-rules` guard blocks those binaries (`../references/api-reference.md`).
- `verify_service.py` is the Servy service check named in `../references/api-reference.md` and `../references/devices/laptop.md`; it exits 1 on failure.

## Dependencies

- Python packages: `requests` (`arr_scripts.py`, `backup_arr_stack.py`, `verify_category_wiring.py`), `paramiko` (`qbt_remote_add.py`).
- Windows tools: `tasklist` and `GoogleDriveFS.exe` (`backup_arr_stack.py`), `servy-cli` and `netsh` (`verify_service.py`).
- Windows environment variables `ProgramData`, `APPDATA`, `LOCALAPPDATA` (`arr_scripts.py`) and `ProgramFiles` (`backup_arr_stack.py`).
- `~/.secrets/*.env` credential files, read by `secrets_env()` in `arr_scripts.py`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
