# Desktop: hostname `Home`, tailnet name `home`

Snapshot of live state, 2026-11-23; the Emby row and the service names, states and start types in Services were re-verified 2026-12-14 (Verification log). The live value wins: re-fetch with `../device-fetch.md` before a change that depends on a value here.

## Identity

- Tailnet: `home` = 100.112.2.26, `home.tail2e6179.ts.net`, `fd7a:115c:a1e0::3b33:21a`. LAN 192.168.0.114. Tailscale network profile: Private.
- Google Drive: mirror mode into `G:\My Drive` on the local 4 TB disk `G:`. Autostarts from `HKCU\...\Run` (`GoogleDriveFS --startup_mode`). Uploads only while it runs.
- Media root `D:\Media`. qBittorrent downloads on `E:`.
- SSH aliases (`~/.ssh/config`): `laptop` (the laptop, see `laptop.md`), `oci` (Ubuntu box, see Remote hosts).

## Services

| App         | Run as                                                                                                                                                                                      | Port                           | Bind               | Login                                                                        | Version     |
| ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------ | ------------------ | ---------------------------------------------------------------------------- | ----------- |
| Sonarr      | Windows service `Sonarr`, Automatic, `LocalService`, `C:\ProgramData\Sonarr\bin\Sonarr.Console.exe`                                                                                         | 8989                           | `*`                | none, `AuthenticationMethod = External`                                      | 5.0.0.3041  |
| Radarr      | Windows service `Radarr`, Automatic, `LocalService`, `C:\ProgramData\Radarr\bin\Radarr.Console.exe`                                                                                         | 7878                           | `*`                | none, `External`                                                             | 7.0.3.10918 |
| Prowlarr    | Windows service `Prowlarr`, Automatic, `LocalService`, `C:\ProgramData\Prowlarr\bin\Prowlarr.Console.exe`                                                                                   | 9696                           | `*`                | none, `External`                                                             | 3.0.2.5780  |
| SABnzbd     | Windows service `SABnzbd`, Automatic, `LocalSystem`, `"C:\Program Files\SABnzbd\SABnzbd.exe" -f C:\Users\Lance\AppData\Local\sabnzbd\sabnzbd.ini`                                           | 8080                           | `::` (dual-stack)  | none, `username = ""`                                                        | 5.1.3       |
| qBittorrent | user process `C:\Program Files\qBittorrent\qbittorrent.exe`, autostart `HKCU\...\Run`                                                                                                       | 8085                           | wildcard           | bypassed for localhost, `100.64.0.0/10`, `fd7a:115c:a1e0::/48`; user `lance` | 5.3.0       |
| Emby        | user process `E:\Programs\Emby-Server\system\EmbyServer.exe` (portable build, `programdata` beside `system`) and `embytray`, Startup-folder shortcut `Emby Server.lnk`                      | 8096 (also 8920 TLS, UDP 7359) | wildcard           | kept                                                                         | 4.10.3.0    |
| Bazarr      | Windows service `Bazarr`, Automatic, `LocalSystem`, Servy running `D:\Bazarr\WinPython\python-3.13.11.1\python.exe "D:\Bazarr\bazarr.py" --release-update --config "C:\ProgramData\Bazarr"` | 6767                           | `*` (`general.ip`) | none, `auth.type` empty; API key still required                              | 1.6.2       |

Notes:

- Process names for kill and relaunch: `Sonarr.Console`, `Radarr.Console`, `Prowlarr.Console` (the services run the console exes; the windowless `<App>.exe` also exists), `SABnzbd`, `qbittorrent`, `EmbyServer`, `embytray`, Bazarr's `python` under Servy.
- SABnzbd is a service created with `sc create`. Restart it with `Restart-Service SABnzbd`. The user-process relaunch (`explorer.exe "C:\Program Files\SABnzbd\SABnzbd.exe"`) does not apply here. Recovery restarts after 5 s, 60 s, 300 s (reset 86400 s). Its Start-menu launcher opens `http://localhost:8080/`.
- Bazarr reboot resilience: port 6767 is excluded from Windows' dynamic range (`netsh int ipv4/ipv6 show excludedportrange protocol=tcp` lists `6767 6767 *`), because 6767 sits in the reserved range 6751-6850. Servy's health check is on with `RestartService`. Adding the exclusion exits 1 (`being used by another process`) while Bazarr holds the port: never add an exclusion on a bound port.
- `allowedHosts`, all three Servarr apps: `localhost,127.0.0.1,100.112.2.26,home,home.tail2e6179.ts.net,fd7a:115c:a1e0::3b33:21a`. The IPv6 literal is needed for IPv6 `Host` headers.
- Servarr usernames: Sonarr and Radarr `lance`. Prowlarr's is in `GET /api/v1/config/host`. With `External` auth they matter only if auth is turned back on.
- Log levels: Sonarr `info`, Radarr `debug`, Prowlarr `info`.
- Servy manages only Bazarr: service `Bazarr`, Automatic start, logs `C:\ProgramData\Servy\Bazarr\{out,err}.log` (10 MB rotation, 5 files kept). Moved from NSSM on 2026-12-14; `D:\Bazarr\nssm.exe` is deleted.
- FlareSolverr removed 2026-12-14; no indexer used it. Its Servy service, `D:\FlareSolverr`, Prowlarr indexer proxy and `flaresolverr` tag, and firewall rules are gone.
- `Start-ArrStack` (PowerShell module `Media`, Lance-Cmdlets) starts each service and program that exists and prints `Not found: <name>` for the rest; it has no switches.

## Data dirs, logs, config files

| App         | Config                                                                                | Logs                                                                          |
| ----------- | ------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------- |
| Sonarr      | `C:\ProgramData\Sonarr\config.xml`                                                    | `C:\ProgramData\Sonarr\logs\sonarr.*.txt` (`sonarr.debug.*.txt` when verbose) |
| Radarr      | `C:\ProgramData\Radarr\config.xml`                                                    | `C:\ProgramData\Radarr\logs\radarr*.txt`                                      |
| Prowlarr    | `C:\ProgramData\Prowlarr\config.xml`, `prowlarr.db`                                   | `C:\ProgramData\Prowlarr\logs\prowlarr*.txt`                                  |
| SABnzbd     | `C:\Users\Lance\AppData\Local\sabnzbd\sabnzbd.ini`                                    | `C:\Users\Lance\AppData\Local\sabnzbd\logs\sabnzbd.log`                       |
| qBittorrent | `C:\Users\Lance\AppData\Roaming\qBittorrent\qBittorrent.ini`                          | app log in its profile                                                        |
| Bazarr      | `C:\ProgramData\Bazarr\config\config.yaml`                                            | `C:\ProgramData\Bazarr\log\bazarr.log`                                        |
| Emby        | `E:\Programs\Emby-Server\programdata\config\system.xml`, `...\data\authentication.db` | `E:\Programs\Emby-Server\programdata\logs\embyserver.txt`                     |

## Paths and wiring

- Root folders: Sonarr `D:\Media\Library\TV`, Radarr `D:\Media\Library\Movies`.
- SABnzbd: `download_dir = D:\Media\Usenet\.incomplete`, `complete_dir = D:\Media\Usenet`, watch folder `dirscan_dir = D:\Media\Usenet\watch`. `local_ranges = 100.64.0.0/10,fd7a:115c:a1e0::/48,`. `host_whitelist = home.tail2e6179.ts.net, home`. Categories `*`, `movies`, `tv`, `music`, `books`, `xxx`, `general`, with dirs `General`, `Movies`, `TV`, `Music`, `Books`, `XXX`, `General` under `complete_dir`. Every category stages here.
- The short name `home` probed from this machine resolves to `fe80::` first and is refused by design. Remote peers resolve `home` to the tailnet addresses.
- qBittorrent: default save path `E:\`, temp path `E:\.incomplete` (enabled). Categories: `tv` -> `E:/tv`, `movies` -> `E:/movies`, `prowlarr` -> `E:/prowlarr`, `bowie` -> `G:/.incomplete`.
- Download clients at `localhost:8085` (qBittorrent) and `localhost:8080` (SABnzbd), in Sonarr, Radarr and Prowlarr. Sonarr `tvCategory` = `tv`, Radarr `movieCategory` = `movies`.
- Emby libraries (`GET /Library/VirtualFolders`, 2026-11-23): Classical `E:\Music` and `G:\My Drive\Music\Classical`; Concerts `G:\My Drive\Music\Classical\Concerts`; Movies `D:\Media\Library\Movies`; Pop Concerts (three folders under `G:\My Drive\Music\Songs`); Songs `G:\My Drive\Music\Songs`; TV `D:\Media\Library\TV`; XXX `D:\Media\Library\XXX`. Sonarr and Radarr each have an `Emby` connection (`localhost:8096`, `updateLibrary` true). Remote bitrate limit 0.
- Bazarr: `use_sonarr` and `use_radarr` true, both pointed at `127.0.0.1` on 8989 and 7878. Language profile English only. Provider accounts in `OpenSubtitles.env`, `Addic7ed.env`, `SubDL.env`.

## Indexers

Prowlarr `GET /api/v1/indexer`, 2026-11-23: 10 enabled. Every Sonarr and Radarr indexer points at this machine's Prowlarr. App sync profile `Unlimited` has RSS on; `Limited` is interactive search only.

| Indexer       | Protocol | App sync profile |
| ------------- | -------- | ---------------- |
| AlphaRatio    | torrent  | Limited          |
| altHUB        | usenet   | Unlimited        |
| DrunkenSlug   | usenet   | Unlimited        |
| FileList.io   | torrent  | Limited          |
| Nzb.life      | usenet   | Unlimited        |
| NZBgeek       | usenet   | Unlimited        |
| NzbNoob       | usenet   | Limited          |
| Orpheus       | torrent  | Unlimited        |
| Secret Cinema | torrent  | Unlimited        |
| TorrentLeech  | torrent  | Limited          |

Disabled in Prowlarr: MoreThanTV, RuTracker. NZBFinder was removed on 2026-11-22.

## Firewall (2026-11-23)

- Allow: `NzbDrone` TCP 7878, 8989, 9696 from `100.64.0.0/10`. `SABnzbd` and `SABnzbd-console` program rules from `100.64.0.0/10`. `qBittorrent` TCP 8085 from `100.64.0.0/10`. `Tailscale-In` for traffic to the tailnet IPs. `Bazarr` TCP 6767 from `100.64.0.0/10` and `fd7a:115c:a1e0::/48`. Emby rules (TCP 8096, 8920, UDP 7359, program rules) from anywhere.
- Block: `arr-block-LAN` (remote `192.168.0.0/24`) and `arr-block-HyperV` (remote `172.17.160.1`), both on TCP 8989, 7878, 9696, 8080, 8085. `qbt-webui-tailnet-only` blocks TCP 8085 from every address outside `100.64.0.0/10` and `fd7a:115c:a1e0::/48`. `Bazarr-block-LAN` blocks TCP 6767 from `192.168.0.0/16`, `172.16.0.0/12`, `10.0.0.0/8`, `fd00::/8`, `fe80::/10`.

## Remote hosts

- `laptop`: see `laptop.md`.
- `oci`: Ubuntu box. Its qBittorrent WebUI listens on `localhost:8080` on that box, so use `scripts/qbt_remote_add.py oci <dir> 8080`.

## Verification log

- 2026-11-13, from `oci` and from the laptop over the tailnet: all six apps answer 200 on all four address forms (IPv4, `[IPv6]`, FQDN, `home`) with redirects off; Emby answers 302 to its own login.
- 2026-12-14: Sonarr, Radarr, Prowlarr, SABnzbd and Bazarr are Windows services, Running, Automatic. `EmbyServer` and `embytray` run from `E:\Programs\Emby-Server\system`, and port 8096 listens on `::`. qBittorrent was not running, so its row was not re-checked.
- 2026-11-23: all seven services answer on localhost. A `.env` copy of every key answers 200, and a wrong Sonarr key answers 401.
