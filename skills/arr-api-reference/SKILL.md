---
name: arr-api-reference
description: "Sonarr, Radarr, Prowlarr, SABnzbd, qBittorrent, Emby and Bazarr through their HTTP APIs or files: indexers, download clients, save paths, API keys, wrong or stuck imports. Needs the PC. Not for subtitle fixes (subtitle-triage)."
---

# Arr stack

Configure the stack through its HTTP APIs or its files on disk, not by clicking in a web page. When a command itself misbehaves, use the `shell-gotchas` skill; for web research, `research-rigorously`.

A **live value** is one you read in this session, on the PC it belongs to. Act on nothing else: a port, address, folder, login or service name from memory, an old note or the other PC is only a lead. The files here hold no such value, and none goes into them.

Is something down, stuck or failing right now? Read [triage.md](references/triage.md) before you call any app.

## 1. Settle which PC

| The user says    | `hostname`        | Tailscale name | Chosen on purpose, so leave it                                                                                                |
| ---------------- | ----------------- | -------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| nothing, Desktop | `Desktop`         | `desktop`      |                                                                                                                               |
| laptop           | `Lance-HP-3141KU` | `lance`        | qBittorrent is started by hand. SABnzbd and qBittorrent save some categories straight into the library, not a staging folder. |

Run `hostname`. When it is not the PC that the user means, tell them in one line, and change nothing until they say which one to use.

Why: each PC runs a stack of its own, and some keys open the same app on both. A call to the wrong PC then succeeds and changes its data. A value copied across breaks more quietly: a foreign `allowedHosts` answers 400 to every tailnet request, and copied indexers go through the other PC's Prowlarr.

**Reach the other PC by its Tailscale name**, `http://<name>:<port>`, never by a noted address. Where a call needs the address, look it up then: `tailscale ip -4 <name>`. On the PC itself, call the address that its app is bound to, which is loopback for a wildcard bind. Its own short name can resolve to a link-local address first, which is refused.

Done when `hostname` matches, or the user has named the PC to use.

## 2. Read the live values you need

The scripts read theirs from the apps' own files. For everything else, [device-fetch.md](references/device-fetch.md) says where each value lives and what every PC should look like. When a live value differs from that design, tell the user and ask: it may be a choice.

## 3. Change it

1. **Back up:** `uv run scripts/backup_arr_stack.py`. Done when it exits 0, or when each app you will touch is among the zips it printed. If Google Drive never mounts, make a backup in each app instead: `POST /command {"name":"Backup"}`, or SABnzbd's `mode=config&name=create_backup`.
2. **Change** through a [script function](#scripts), or else by schema-then-submit: `GET .../schema`, take the template of the implementation you need, set `value` on its `fields`, and send the whole object back. All pluggable items of Sonarr, Radarr and Prowlarr work this way: download clients, applications, indexers, notifications.
3. **Read it back.** `GET` it again and compare: these apps accept a write and then drop or rewrite part of it.
4. **Prove it** with a real or an old job, not with the config.

Done when the changed value reads back and a job went the way it should.

- A job in the wrong place almost always predates the fix, because its category is set when it is grabbed. Look that up first, with `find_arr_job` or in SABnzbd's queue.
- Probe access with redirects off, `curl.exe -s -o NUL -w '%{http_code}' <url>`: 200 means no login, and a 302 to `/login` is a login wall. With `-L` both show 200.
- Prove LAN access, or a block, from another device on that LAN. A PC that calls its own LAN address never passes its firewall.

## Category wiring

Downloads land right only when every app uses the same category **string** for a kind of content, in lowercase. Nothing enforces it, and a mismatch is silent: the download goes to a default folder.

- **SABnzbd** has the category, with its folder. It lowercases the name whatever you send, and keeps the case of the folder.
- **qBittorrent** has the same category, with its save path.
- **Sonarr's `tvCategory` and Radarr's `movieCategory`** name it in each download client, SABnzbd and qBittorrent alike.
- **Prowlarr** maps codes to it in each download client's `categories`, a list beside `fields`: `[{"clientCategory": "tv", "categories": [5000]}]`. A parent code takes its subcategories along, and a code that nothing maps falls to that client's `category` field. The codes: `GET /api/v1/indexer/categories`.

After any change to a category or a download client, run `uv run scripts/verify_category_wiring.py`.

Emby is outside this chain: Sonarr and Radarr each tell it to scan, through a connection of their own ([emby.md](references/emby.md)).

## Scripts

Use these instead of writing the calls again. Install what they import once: `uv pip install requests paramiko`.

`scripts/arr_scripts.py` is for import, and has a function for each job above: keys, base URLs, categories, download clients, the Prowlarr map, adding torrents, finding a job, an Emby library folder, wiring Bazarr. `uv run scripts/arr_scripts.py` lists them. The others run on their own, and say how at the top of the file:

| Script                      | For                                                                     |
| --------------------------- | ----------------------------------------------------------------------- |
| `backup_arr_stack.py`       | A backup of five apps into Google Drive                                 |
| `verify_category_wiring.py` | The category chain, end to end                                          |
| `emby_log.py`               | Emby's errors, grouped; `--grep` finds lines with their stack           |
| `qbt_remote_add.py`         | Adding `.torrent` files to a remote box whose WebUI answers only itself |
| `verify_service.py`         | A service under Servy: running, listening, firewall rules               |

After you change a script, run `uv run scripts/selfcheck.py` in full.

## References

| Read                                        | For                                                                                         |
| ------------------------------------------- | ------------------------------------------------------------------------------------------- |
| [servarr.md](references/servarr.md)         | Sonarr, Radarr, Prowlarr: login, `allowedHosts`, download clients, queue, imports, logs     |
| [indexers.md](references/indexers.md)       | Adding, syncing and copying indexers, a 429, indexers that vanish, RuTracker and Cloudflare |
| [sabnzbd.md](references/sabnzbd.md)         | SABnzbd's API, categories, who may reach it, its Windows service                            |
| [qbittorrent.md](references/qbittorrent.md) | qBittorrent's API, picking files in a torrent, a remote box                                 |
| [emby.md](references/emby.md)               | Emby's keys, libraries and the scan after an import                                         |
| [bazarr.md](references/bazarr.md)           | Bazarr's settings API and providers                                                         |
| [remote.md](references/remote.md)           | Commands and files on another box over SSH                                                  |
| [services.md](references/services.md)       | Servy, windowless starts, a port that Windows reserved                                      |
| [credentials.md](references/credentials.md) | The `~\.secrets` files, and where each key's live value is                                  |
