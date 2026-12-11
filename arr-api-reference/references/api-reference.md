# Arr-stack + Emby API reference

Device-agnostic: request formats, call catalogs, auth patterns and quirks. Code lives in `scripts/` (`arr_scripts.py` functions named below; `qbt_remote_add.py`); read the function instead of re-deriving the call. Keys: `get_arr_api_key(app)`, `get_sab_api_key()`, `get_bazarr_api_key()` read `~/.secrets\<Service>.env` first and fall back to the app's own config file on this machine; Emby keys are in its `authentication.db` (Emby section). Per-device values (ports, binds, logins, `allowedHosts`, paths, data dirs, SSH aliases) live in `devices/<device>.md`; credential file names live in `credentials.md`. Examples below use `<host>:<port>` for them.

## Host config (login, launch-browser)

`GET`/`PUT /api/v3/config/host` (`/api/v1` for Prowlarr), id always `1`: `bindAddress`, `port`, `authenticationMethod`, `username`/`password`/`passwordConfirmation`, `launchBrowser` (`true` opens a tab at every startup).

- **Usernames:** Sonarr/Radarr/Prowlarr lowercase `username` server-side (send `"Alice"`, stored `"alice"`). qBittorrent's `web_ui_username` keeps case (`POST /api/v2/app/setPreferences`, body `json={"web_ui_username":"<name>"}`, URL-encoded).
- **Change a username without the password:** `GET`, change only `username`, `PUT` the whole object back with `password` as `GET` returned it (the backend compares the hash byte-for-byte). Sending plaintext double-hashes it and breaks login.
- **SABnzbd** web login is `[misc] username/password` in `sabnzbd.ini`; `[[servers]]` blocks are Usenet provider accounts, not the app login. **Emby** auth is per user via `/Users`, nothing to rotate here.
- **`allowedHosts`** (same resource) on all three holds the machine's own identity (values per device in `devices/<device>.md`); a value copied from the other machine 400s every tailnet request. `PUT` the whole object, re-`GET`, probe `/health` over the Tailscale IP to prove no lockout. Host filtering reloads only at service restart: `/health` clears at once, but a foreign `Host` is still accepted until then.
- **No login at all (`External`):** `disabledForLocalAddresses` does not count Tailscale's `100.64.0.0/10` as local (IPv6 ULA does), so tailnet IPv4 clients still get the login page. To drop the login, stop the service, set `<AuthenticationMethod>External</AuthenticationMethod>` in the app's `config.xml` (the app's data dir; the device doc has the path), start it again; the firewall is then the only gate, and the API still requires the key.
- Usenet provider accounts in `sabnzbd.ini` `[[servers]]` blocks and Bazarr subtitle-provider usernames (`opensubtitlescom.username` and the like) are external accounts, not app logins; leave them alone.

## Sonarr / Radarr (v3) and Prowlarr (v1)

Header `X-Api-Key`; base `http://<host>:<port>/api/v3` (Prowlarr `/api/v1`). Plugin-style resources (download clients, applications) follow schema-then-submit: `GET .../schema`, pick the implementation, set its `fields`, `POST` the whole object.

| Action                                                          | Endpoint                                                                                                                                          |
| --------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| Root folders                                                    | `GET`/`POST {"path":...}` `/rootfolder`, `DELETE /rootfolder/{id}`                                                                                |
| Download clients                                                | `GET /downloadclient`, `GET /downloadclient/schema`, `POST /downloadclient`, `POST /downloadclient/testall` → `[{id,isValid,validationFailures}]` |
| Backup                                                          | `POST /command {"name":"Backup"}`                                                                                                                 |
| Re-search one series (clears stale `downloadClientUnavailable`) | `POST /command {"name":"SeriesSearch","seriesId":<id>}`                                                                                           |
| Prowlarr applications                                           | `GET`/`POST /applications`, `GET /applications/schema`                                                                                            |
| Prowlarr force indexer→app sync                                 | `POST /command {"name":"ApplicationIndexerSync","forceSync":true}`, poll `GET /command/{id}` until `completed`                                    |
| Prowlarr indexer health                                         | `GET /indexerstatus` (`disabledTill` = backoff), `POST /indexer/test` with the full indexer object (gives the site's own error)                   |
| Prowlarr client                                                 | `GET`/`PUT /downloadclient/{id}`: send `.fields` **and** `.categories`                                                                            |

Code: `add_arr_download_client`, `set_prowlarr_category_map`. `testall` / health-recheck sequence and why `SeriesSearch` replaces `queue/grab` (405): `triage.md`.

- **`apiKey` is a secret field:** the schema template has no `value` for it, so it must be added, not assigned (the functions do this).
- **Prowlarr category mapping** is a separate top-level `categories` array (`[{clientCategory, categories:[codes]}]`), not in `.fields`; unmapped codes fall to the client's default `category` field. `set_prowlarr_category_map` sets it.
- **PUT duplicates fields:** re-`PUT`ting an object fetched with `GET .../{id}` can duplicate a `.fields` entry (seen: `category` twice, different values). `merge_arr_fields` dedupes by name; the functions call it.
- **Applications** use `configContract` `SonarrSettings`/`RadarrSettings` and fields prowlarrUrl, `baseUrl`, `apiKey`, `syncCategories`, `syncLevel: "fullSync"`.
- **Application `enable` is not writable via PUT:** `ApplicationResourceMapper.ToModel` maps `syncLevel` but drops `enable` (derived: `disabled` → false). Enable/disable by PUTting top-level `syncLevel` (`disabled`/`addOnly`/`fullSync`); `PUT /applications/bulk` only changes syncLevel/tags. Verified 2026-11-13: PUT `enable=true` alone is silently ignored (202, no change).
- **429 from `http://localhost:<prowlarr-port>/<id>/api` is Prowlarr's own backoff, not the site:** after a failure Prowlarr disables the indexer until `indexerstatus.disabledTill` and answers 429 to the apps, so every app-side test of it fails. `POST /indexer/test` shows the real upstream cause (bad key, 403, ban, DNS). Repeated syncs against a bad key can get the network banned by the site (Digital Carnage: 7 days), so disable (`enable=false`) indexers with dead keys instead of re-syncing.
- **Mapping collision:** Prowlarr's `ApplicationIndexerMapping` table can map two Prowlarr indexers to one app indexer id; each sync then overwrites one with the other, and one indexer keeps vanishing from the app. Fix: `DELETE` that indexer in the app, sync again; Prowlarr re-creates both with their own ids. Check with a read-only query on `prowlarr.db` in Prowlarr's data dir (`GROUP BY AppId, RemoteIndexerId HAVING count(*) > 1`).
- **FlareSolverr:** never start `flaresolverr.exe` unless `LOG_LEVEL=warn` or `error` (guard-enforced; INFO logs request bodies with credentials).
- **Indexer proxies:** `GET/POST /api/v1/indexerProxy` (+ `/schema`; POST needs non-empty `name`), tags at `/api/v1/tag`. Indexer↔proxy link is a shared integer tag id, not a `proxyId` field. Proxy `PUT` answers 202. Indexer `PUT` and test run a live login, so an indexer cannot be saved while login fails.
- **RuTracker:** official JSON API dead (`api.t-ru.org`/`api.rutracker.org` NXDOMAIN; `api.rutracker.cc/v1/*` disabled). Search is HTML scraping of `/forum/tracker.php`: `nm` (Windows-1251), `f` forum ids, `o` sort, `s` direction (`1` asc, `2` desc), `start` offset, 50/page; `o` values `1` registered, `2` title, `4` downloads, `7` size, `8` last post, `10` seeders, `11` leechers; rows `#tor-tbl tr.tCenter.hl-tr`, link `a.tLink`, size from `td.tor-size` text. Cloudflare gate is stack-based, not IP-based; since July 2026 a login captcha is demanded per fresh session. `RuTrackerSettings` is username/password only: no captcha, no cookie field. Jackett's RuTracker has captcha UI + persisted cookies.
- **Probe a captcha-counting site with GET only:** never send a login POST, not even with dummy credentials. Why: each failed login fed the forum's failed-login counter and made the captcha demand worse. A `cf_clearance` cookie is bound to the IP, the exact User-Agent and the TLS stack, and lasts about 30 minutes.
- **FlareSolverr 3.5.2:** `flaresolverr.exe` + `_internal\` (PyInstaller onedir, bundled Chromium, no system Chrome). Request `{"cmd":"request.get|post","url":"<top-level>","options":{"maxTimeout":...,"postData":"..."}}`; response `solution.response` (HTML string) + `cookies` + `userAgent`; `status` `ok` with message `Challenge solved!` proves the solve, which takes seconds to tens of seconds, so set `maxTimeout` above it. Listen env var is `HOST` (default 0.0.0.0), not `BIND_HOST`. Clearance cookies valid only with returned `userAgent`; sessions API keeps a solved browser.
- **Servy:** v11.1 surfaces are `servy-cli`, PowerShell module (wraps CLI), Desktop App and Manager (no TUI). CLI-only install: `winget install aelassas.Servy --override "/VERYSILENT /NORESTART /SUPPRESSMSGBOXES /SP- /TYPE=custom /COMPONENTS=install_cli"` (elevated). Heartbeat is process liveness, not app health; `--maxRestartAttempts=0` = unlimited. Verify with `scripts/verify_service.py <name> <port>`.
- **Secrets come back masked** (`"********"`) from every `GET`, so an indexer or client cannot be copied between machines through the API. The clear values are in each app's SQLite DB (`Indexers.Settings` JSON, `apiKey` field): copy the DB (plus `-wal`) and read it read-only (`bun:sqlite` or `sqlite3`), then `PUT` the key into the target. Delete the copy afterwards; it holds every secret.
- **Rejected extensions:** Sonarr treats `.iso` as a valid media extension, so it cannot go in the rejected-extensions setting (the API refuses it). Block it by a title custom format and read the setting back through the API.
- **Queue `DELETE`:** Sonarr deletes every row sharing a `downloadId` on the first call, so a second `DELETE` for a sibling queue id answers 404. Delete once per `downloadId`.
- **Series `useSceneNumbering`:** `PUT` answers 202 but `XemService` rewrites the flag from XEM data. Treat it as server-derived and re-`GET` instead of retrying.
- **`GET /api/v3/manualimport`:** with some parameter sets the controller returns the library's files instead of the folder's contents. Check the returned paths sit under the requested folder before acting on them.
- **Review a dry-run import plan before applying it:** pairing files to episodes by duration alone matched a 198.7 s file to an episode Sonarr rejects as `Sample` and skipped four real segments. Pair on a duration threshold plus a title match.
- **400 on `/rootfolder`** returns `[{propertyName,errorMessage,attemptedValue}]`; "Path already configured as a root folder" means it exists, so check state instead of retrying.
- **Post-restart race:** a `GET` seconds after a restart can be empty though the DB has the row; wait about 5 s and recheck.
- **Windowless exe:** each app ships `<App>.exe` (windowless) and `<App>.Console.exe` (visible); use the non-`.Console` one for anything unwatched.

### Prowlarr category codes (for `syncCategories` and `.categories`)

| Range     | Meaning                                              |
| --------- | ---------------------------------------------------- |
| 1000-1180 | Console                                              |
| 2000-2090 | Movies (2040 HD, 2045 UHD, 2050 BluRay, 2080 WEB-DL) |
| 3000-3060 | Audio/Music                                          |
| 4000-4070 | PC                                                   |
| 5000-5090 | TV (5040 HD, 5045 UHD, 5070 Anime)                   |
| 6000-6090 | XXX                                                  |
| 7000-7060 | Books                                                |
| 8000-8020 | Other                                                |

## Emby

Header `X-Emby-Token` or query `api_key`; base `http://<host>:<port>` (no `/api`, no version). `GET /Library/VirtualFolders` → per library `Name`, `Locations`, `CollectionType`, `ItemId`, `Guid`.

- **Keys:** in `<APPDATA>\Emby-Server\programdata\data\authentication.db`, table `Tokens_2` (`AccessToken`, `AppName`, `UserId`; rows with a `UserId` are user sessions). Mint a named key with an admin token: `POST /emby/Auth/Keys?App=<name>`, then `GET /emby/Auth/Keys` for its token. Sonarr and Radarr each get their own key.
- **Arr → Emby rescan:** a Sonarr/Radarr notification with implementation `MediaBrowser` (name it `Emby`): fields `host` `localhost`, `port`, `apiKey`, `updateLibrary` true, `notify` false; events on download, upgrade, rename and deletes. `POST /notification/test` first. Emby does not log these API calls, so the proof is a test that returns 200 and a key that answers `GET /emby/System/Info`.
- **The id gotcha:** `POST /Library/VirtualFolders/Paths` takes `id=<Guid>` (32-hex, no dashes). `name=` and the decimal `ItemId` both give HTTP 500 `System.FormatException: Unrecognized Guid format`, with no other hint. Resolve the library by `Name` first. Code: `add_emby_library_path`.
- Config file `<APPDATA>\Emby-Server\programdata\config\system.xml` (no secrets; `HttpServerPortNumber` is the port). On any 500, tail the log before guessing again: the .NET stack trace names the failing call.

## SABnzbd

Auth is the **query-string** `apikey=<key>`, not a header; base `http://<host>:<port>/api`, add `output=json`.

| Action               | Params                                                                                                                        |
| -------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| Get config           | `mode=get_config&section=<misc\|categories>` → nested under `config`                                                          |
| Set a misc key       | `mode=set_config&section=misc&keyword=<download_dir\|complete_dir\|dirscan_dir\|...>&value=<val>`                             |
| Set a category's dir | `mode=set_config&section=categories&keyword=<cat>&dir=<path>`                                                                 |
| Delete a category    | `mode=del_config&section=categories&keyword=<cat>`                                                                            |
| Job history          | `mode=history&limit=<N>` → `.history.slots[]`: `name`, `category`, `status`, `storage` (final), `path` (temp), `fail_message` |
| Live queue           | `mode=queue` → `percentage`, `timeleft`, `cat`                                                                                |

Code: `sab_api`, `set_sab_category_dir`, `remove_sab_category`, `find_arr_job`.

- **`mode=set_cat` does not reliably update an existing category's dir**; use `set_config` on `categories`.
- **Category ids are force-lowercased** (`keyword=TV` stores `tv`); `dir` keeps its casing. Keep every app's category string (Sonarr `tvCategory`, Radarr `movieCategory`, Prowlarr `clientCategory`) lowercase.
- **Rename** a category = delete the old keyword, `set_config` the new one. The fallback category is literal `*`, URL-encoded `%2A` in a query string.
- **Web exposure:** non-IP Host headers 403 unless listed in `[misc] host_whitelist` (lowercase; API-settable via `set_config`, applied live). `local_ranges` and `inet_exposure` are API-protected (`protect=True`) — disk edit with SAB stopped only. `host = ::` binds dual-stack on Windows (IPv4, IPv6 and localhost all pass); under `inet_exposure = 0` add the tailnet IPv6 range `fd7a:115c:a1e0::/48` to `local_ranges` so IPv6 tailnet peers count as local. `mode=shutdown`/`mode=restart` exist; relaunch a user-process SAB via `explorer.exe <exe>` to keep the interactive user's integrity level.

## qBittorrent (v2 WebUI)

Each machine's WebUI address and port are in its device doc; `qbt_base()` reads them from this machine's `qBittorrent.ini` (older builds write `WebUI\Port=` under `[Preferences]`, newer ones `Port=` under `[WebUI]`). A remote box's qBittorrent is a separate instance with its own address. No API key: either the localhost bypass or a whitelisted subnet (`bypass_auth_subnet_whitelist` with `bypass_auth_subnet_whitelist_enabled`; an enabled but empty list bypasses nothing) lets you in, or log in with `POST /api/v2/auth/login` and reuse the `SID` cookie; otherwise 403.

- **Add:** `POST /api/v2/torrents/add`, multipart, one `torrents` part per file, optional `savepath`, `category`, `paused`. A known hash is a silent no-op, so judge success by the torrent count (`GET /api/v2/torrents/info`), never by the HTTP code (`000` = transport failure, 405 = empty request).
- **Local or tailnet WebUI:** `add_qbt_torrents(paths, base=None, save_path, category)` defaults to `qbt_base()`, dedupes by infohash (`qbt_info_hash`) and returns `(added, skipped, count_after)`.
- **Remote box (WebUI bound to its own localhost):** `uv run scripts/qbt_remote_add.py <ssh-alias> <dir> <webui-port>` — one SFTP upload session, curl batches of 25, staging removed only when every batch returned 200 (about 8 s for 300 files). The `ssh` CLI it replaced is blocked host-wide.
- **Other calls:** `GET /api/v2/app/preferences`, `POST /api/v2/app/setPreferences` (form field `json=`), `POST /api/v2/torrents/createCategory` / `editCategory` (`set_qbt_category_dir`).
- **v5.3 param renames (verified 2026-12-03):** `torrents/add` honors `savepath`, not `save_path` — a wrong name is silently ignored and the torrent lands on the default path. `pause`/`resume` are gone: use `stop`/`start` (`hashes=`). `setSavePath` takes `id=<torrent hash>`. `setFilePriority` does not exist (404); per-file priority is `POST /api/v2/torrents/filePrio` with `hash=<torrent hash>&id=<single file index>&priority=<0-7>` — one call per file, `ids` is rejected ("File IDs must be integers"). `torrents/files` returns `priority` per file; `properties` has no `completion_on_disk_size`.
- **Selective download:** add with `paused=true`, `GET /torrents/files`, set 7 on wanted / 0 on the rest, `setSavePath`, `start`. Skip-hash-checking of a partly-downloaded unwanted set happens automatically when priority 0 drops the pieces.

### Working on a remote box with paramiko

The `ssh`, `scp`, `sftp` and `tar` command-line binaries are blocked host-wide by the `python-rules` guard; every remote call goes through Python `paramiko` (`SSHClient.exec_command` for commands, `open_sftp()` for files).

- Read `~/.ssh/config` before guessing what an alias is (an alias is an SSH host, whatever its name suggests). Resolve it with `paramiko.SSHConfig().lookup(alias)` instead of re-implementing it. The aliases are in the device doc.
- Host keys are strict: `RejectPolicy` plus `~/.ssh/known_hosts`, fail closed. Recording an unknown key is the user's step: they run `paramiko-run <alias> --trust` in a real terminal after checking the fingerprint. Keys come from the config's `identityfile`, then `~/.ssh/id_*`; use the alias that carries the `identityfile`, not a bare hostname alias.
- `paramiko-run` covers most one-offs: `--command` (repeatable, one connection), `--script` (local file to remote `bash -s`), `--put local:remote`, `--get remote:local`. Remote paths must have no drive colon (the pair splits on `:`); on Windows targets, give them relative to the user's home (`AppData/Local/Temp/x.ps1`).
- A Windows target's remote shell can be Windows PowerShell 5.1: `curl.exe -o NUL` inside `--command` gets parsed as a PowerShell parameter and fails. Ship a `.ps1` with `--put` and run `powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $env:USERPROFILE AppData\Local\Temp\x.ps1)`, then delete it.
- A non-interactive `exec_command` gets a bare `PATH` (no login shell): `npm` needs `. ~/.nvm/nvm.sh`; `uv` is in `~/.local/bin`.
- Ship multi-step remote work as one script (`bash -s` through `exec_command`, or SFTP it then run it), not a quoted one-liner. Move files over one SFTP session, never one upload per file (105 handshakes timed out).
- `pkill -f "a|b"` inside the remote command matches the remote shell itself and kills the session (exit 255); use `pkill -x <name>` or kill by PID.
- Compare counts before deleting staging files.
- Windows-side Python cannot open Git Bash `/c/...` paths.

## Logs, process, ports

Per-app log files, process names and ports are in the device doc.

- The arr logs roll as numbered files (`.0.txt`, `.1.txt`); the no-suffix or highest number is newest. `*.debug.*` is verbose and only written with `LogLevel` `debug` in `config.xml` (per-device levels in `devices/<device>.md`). Validation failures (`Name: Should be unique`, `Unable to connect to indexer`) appear only in `*.debug.*`, as `--` lines under `Validation failed`.
- Live queue: Sonarr/Radarr `GET /api/v3/queue` (`status`, `trackedDownloadStatus`, `errorMessage`); Prowlarr has none (check the arr app or SABnzbd).
- Edits to `config.xml` / `sabnzbd.ini` made while the app runs are overwritten at the next write or exit: stop, edit, restart. API-driven changes need neither.

## Bazarr

Default port `6767`, config `config\config.yaml` under Bazarr's data dir (the device doc has the path). The API key is under `auth:` (not `general:`); header `X-API-KEY`, query `apikey`, or form field `apikey`. Code: `get_bazarr_api_key`, `bazarr_base` (reads `general.ip`/`general.port`), `wire_bazarr` (ran live).

- **Settings are validated:** an out-of-range value answers 406 naming the allowed set (e.g. `general.page_size must is_in [25, 50, 100, 250, 500, 1000]`), and nothing saves. `GET /api/system/settings` returns the whole tree; re-`GET` after every `POST`.

- **`POST /api/system/settings` takes form-encoded** `settings-<section>-<key>` fields; a JSON body is silently ignored and nothing saves. It accepts partial updates and answers 204 (406 plus a message on validation failure). It is hidden from swagger; `PUT`/`PATCH` give 405.
- **List settings take one form field per item:** a comma-joined value answers 204 but is stored as one list item. Send the field once per item and re-`GET`.
- **Response shapes differ per endpoint:** some Bazarr endpoints wrap rows in `data`, others return bare objects, and Sonarr's `GET /api/v3/episode` needs `seriesId` (400 without). Print the response shape before indexing it.
- **Check the live provider list (`GET /api/providers`) before configuring a provider:** it omits providers that were dropped, while config.yaml can still name them. A provider that times out under curl is disabled; record its revert step beside the disable.
- Saving restarts Bazarr's Sonarr/Radarr signalr clients; no service restart needed (`POST /api/system?action=restart` also exists, also hidden).
- Bazarr talks only to Sonarr and Radarr. Prowlarr feeds those; Emby is the playback front-end; neither is a Bazarr integration.
