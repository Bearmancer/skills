# scripts

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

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

- The rules for these scripts (no device value in code, paramiko instead of the ssh binaries, and the exit-code contract) are in the `For AI Agents` section of `../CLAUDE.md`. Follow them.
- `backup_arr_stack.py`, `verify_category_wiring.py` and `_list_helpers.py` import `arr_scripts`, so keep them in this folder.

## Dependencies

- Python packages `requests` and `paramiko`.
- Windows tools the scripts call, and the Windows environment variables they read, as listed in `../CLAUDE.md`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
