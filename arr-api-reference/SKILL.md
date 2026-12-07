---
name: arr-api-reference
description: "Use when configuring or locating Sonarr, Radarr, Prowlarr, SABnzbd, qBittorrent, Emby or Bazarr through its HTTP APIs or on-disk paths: download clients, categories, indexers, root folders, ports, logins, logs and autostart."
---

Configure Sonarr/Radarr/Prowlarr/SABnzbd/qBittorrent/Emby (plus Bazarr) through HTTP APIs or on-disk locations, not UI clicks. PowerShell pitfalls go to `shell-gotchas`; web research goes to `research-rigorously`.

## 1. Identify the machine

1. Use the Desktop doc, `references/devices/desktop.md`, by default. Do not ask which device. Switch only when the user names another device, such as the laptop, `references/devices/laptop.md`.
2. Run `hostname` and `tailscale ip -4`. They must match the doc you chose: Desktop is hostname `Home`, tailnet IP 100.112.2.26; laptop is hostname `Lance-HP-3141KU`, tailnet IP 100.86.121.94. On a mismatch, tell the user in one line and change no config until they confirm which machine to use.
3. If a value in the doc disagrees with live state, or the named device has no doc, fetch the values with `references/device-fetch.md` and write that device's doc.

Done when: the device doc matches the machine the commands run on, and every value you act on comes from that doc or a fetch made in this session.

Why: each machine runs its own stack. A call aimed at the wrong machine can succeed and change that machine's data, and copied values break: a copied `allowedHosts` 400s every tailnet request, and copied indexers route through the other machine's Prowlarr.

## 2. Pick the reference

- `references/api-reference.md`: endpoints, auth, request bodies, quirks. Device-agnostic.
- `references/triage.md`: an app is down, stuck or failing now. Read it before calling any app's API in that state.
- `references/credentials.md`: the `~\.secrets` files and where each key's live value comes from.
- `references/device-fetch.md`: how to read one machine's live values, and the design every machine must meet.
- `references/devices/<device>.md`: one snapshot per device (ports, binds, paths, logins, firewall, indexers).

Rule: a device value (hostname, IP, port, path, drive, login, service name, key) lives in a device doc and nowhere else. Why: a value kept in two places drifts apart, and an agent acts on whichever copy it read first.

## Core pattern: schema-then-submit

For pluggable items (download clients, applications, indexers, notifications) in Sonarr, Radarr and Prowlarr:

1. `GET .../schema`: one template object per implementation (e.g. `Sabnzbd`, `QBittorrent`, `Radarr`, `MediaBrowser` for Emby), each with a `fields` array of `{name, value, ...}`.
2. Filter to the needed implementation and set `.value` on its fields.
3. `POST`/`PUT` the whole object, not just the changed field.

`references/api-reference.md` is the single home for exact endpoints, auth header/param, request bodies, the category code table (Movies/TV/Music/XXX/Books/etc.) and per-app quirks.

## Category wiring

The apps work as a pipeline only if every app uses the same category **string** for a content type (e.g. `tv`, `movies`). No shared namespace enforces it, so verify by hand:

- SABnzbd category name (`[[categories]]` section): SAB lowercases category ids whatever is sent; `dir` casing is kept as sent. Keep category names lowercase everywhere.
- qBittorrent categories (`tv`, `movies`) carry their own save path.
- Sonarr download-client `tvCategory` and Radarr download-client `movieCategory` match those names, for both the SABnzbd and the qBittorrent client.
- Prowlarr download-client `categories` array (separate from `fields`) maps numeric category codes to client category strings: `[{clientCategory: "tv", categories: [5000,5010,...]}]`. Unmapped categories fall through to the client's default `category` field.

A mismatch fails silently: the download lands in the wrong or default category/folder with no error. Verify end to end with a real (or old) job, not by re-reading config. `uv run scripts/verify_category_wiring.py` cross-checks the chain in one call (SAB category list vs Sonarr/Radarr download-client category vs Prowlarr mapping); run it after any category or download-client edit.

Where each category's staging and library folders sit, and which categories skip staging, is in the device doc.

## Indexers

Sonarr and Radarr get every indexer from the local Prowlarr (`http://<prowlarr host>:<prowlarr port>/<id>/`); add or fix indexers in Prowlarr, then run `ApplicationIndexerSync`. An app indexer whose `baseUrl` points at another machine's Prowlarr is outside sync: Prowlarr neither updates nor removes it. Before deleting such an entry, test it: it may be the only working copy of that indexer. Sync failures, the 429 that is Prowlarr's own backoff, and copying indexer keys between machines: `references/api-reference.md` Prowlarr section and `references/triage.md`.

## Emby

Outside the category pipeline. Sonarr and Radarr each tell Emby to rescan through an `Emby` connection (implementation `MediaBrowser`, its own Emby API key). Keys live in Emby's `authentication.db`; add-library-path needs the `Guid`, not `name` or `ItemId` (`name=` gives HTTP 500). Detail: `references/api-reference.md` Emby section.

## Backup before editing live config

Run `uv run scripts/backup_arr_stack.py` first. It starts the newest installed `GoogleDriveFS.exe` if Drive is not running, then finds `<letter>:\My Drive\Computer\Configs` on whichever letter holds it. A mirrored Drive folder on a local disk is always present, but zips reach the cloud only while Drive runs, so a present folder does not prove an upload. Where Drive never mounts, it fails with `FileNotFoundError` before any backup; fall back to each app's own backup (`Backups` folder or backup API).

## qBittorrent and remote hosts

Add `.torrent` files with `add_qbt_torrents`: it targets this machine's WebUI by default (address and port read from `qBittorrent.ini`), or pass `base=` for another machine's tailnet URL. For a remote box whose WebUI listens only on its own localhost:

`uv run scripts/qbt_remote_add.py <ssh-alias> <dir> <webui-port>`

Gotchas (silent no-op on known hashes, login bypass): "qBittorrent" in `references/api-reference.md`. Done when the torrent count rose by the number added. The SSH aliases and remote WebUI ports are in the device doc.

Remote work goes through Python `paramiko`, not the `ssh`/`scp`/`sftp` CLIs, which a host-wide `python-rules` guard blocks where it is installed. One-off commands and file transfer: `paramiko-run <alias> <command>`, `paramiko-run <alias> put <remote-dir> <file...>` or `get <remote-file> <local-dir>`, with the `~/.ssh/config` aliases. It exits 1 when remote output is not UTF-8: run remote Python with `-X utf8` and remote pwsh 7 with `[Console]::OutputEncoding=[Text.Encoding]::UTF8`.

## Bazarr

Wire it to Sonarr and Radarr with `wire_bazarr()` (form-encoded POST, not JSON; key under `auth:` in `config.yaml`; it reads Bazarr's own bind from `general.ip`, since a bind to one address refuses localhost). It has run live. Quirks: `references/api-reference.md`. Install, service, bind, firewall and provider accounts: the device doc.

## Verify, don't assume

After any config mutation, re-`GET` and check the real value came back: many APIs accept a write, then quietly normalize or reject part of it (SABnzbd category casing; Prowlarr PUT-dedupe in `references/api-reference.md`, handled by `merge_arr_fields` in the scripts; Bazarr answers 406 with the allowed values when a setting is out of range).

Probe access with redirects off (`curl -s -o /dev/null -w '%{http_code}'`, no `-L`): a login page also answers 200 once a redirect is followed, so only an unfollowed `200` proves "no login" and a `302` to `/login` proves a login wall. Prove a LAN block from another LAN device: a machine probing its own LAN address is loopback and bypasses its firewall.

To explain a download that landed somewhere unexpected, query the app's history/queue for that job's `category` first. Category is set at grab time and a later mapping fix does not change it, so a job in the wrong place almost always predates the fix.

## Scripts: use these, not re-derived API calls

Import `scripts/arr_scripts.py` for everything except backup/verify, which run standalone. It already implements the schema-then-submit steps and the dedupe/mutation handling, and it reads every port, bind and path from the machine's own config files. Functions (read the docstrings): `secrets_env`, `arr_port`, `arr_host`, `arr_base_and_headers`, `sab_base`, `sab_api`, `set_sab_category_dir`/`remove_sab_category`, `qbt_base`, `set_qbt_category_dir`, `add_qbt_torrents` (infohash-deduped upload; `qbt_info_hash`), `add_arr_download_client`, `set_prowlarr_category_map`, `find_arr_job`, `emby_url`, `add_emby_library_path`, `bazarr_base`, `wire_bazarr`.

- `scripts/emby_log.py [hours] [--grep REGEX]`: standalone. Groups Emby Error/Warn/Fatal lines and HTTP >= 400 responses from the last N hours (default 96), or prints `--grep` matches with their stack lines. Exits 1 if any timestamped line fails its header parse, so a log-format change cannot silently drop lines. On another machine: `paramiko-run <alias> put` it, then run it there with `uv run python -X utf8 -I`.
- `scripts/verify_category_wiring.py`: standalone, imports `arr_scripts`. Prints every category mismatch and exits 1 if any. Run after any category or download-client edit; prose can't enforce it.
- `scripts/backup_arr_stack.py`: imports `arr_scripts`. `backup_arr_stack()` triggers a backup on Sonarr, Radarr, Prowlarr and SABnzbd, zips qBittorrent's config dir (no backup API exists), renames each `<name> - <yyyy-MM-dd>.zip` and drops all five in `Computer\Configs` on the Drive. That folder must already exist; create it by hand. Run by full path, no `$PROFILE` alias. A down app fails loudly per app while the others still write; check each zip's timestamp after the run, since the timestamps, not the absence of red text, are the proof.
