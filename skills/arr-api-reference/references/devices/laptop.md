# Laptop: hostname `Lance-HP-3141KU`, tailnet name `lance`

Snapshot of 2026-11-13, not refreshed. Treat every value here as a lead to check with `../device-fetch.md`, not as current state.

## Identity

- Tailnet: `lance` = 100.86.121.94, `lance.tail2e6179.ts.net`. LAN 192.168.0.101.
- Google Drive: not mounted (2026-11-13).
- Media root `C:\Media`.
- SSH alias from the desktop: `laptop`.
- Sonarr, Radarr and SABnzbd used the same API key as the desktop when last compared (2026-11-13). Prowlarr's differs. Why it matters: a call aimed at the wrong machine with that key succeeds silently. Check the host in every URL.
- This laptop's own credentials follow the same `~\.secrets\<Service>.env` convention on this machine (`../credentials.md`).

## Services

| App         | Run as                                                                                            | Port  | Bind                 | Login                                                         |
| ----------- | ------------------------------------------------------------------------------------------------- | ----- | -------------------- | ------------------------------------------------------------- |
| Sonarr      | Windows service, Automatic, `LocalService`                                                        | 8989  | `*`                  | Forms, `DisabledForLocalAddresses`, user `lance`              |
| Radarr      | Windows service, Automatic, `LocalService`                                                        | 7878  | `*`                  | same                                                          |
| Prowlarr    | Windows service, Automatic, `LocalService`                                                        | 9696  | `*`                  | same                                                          |
| SABnzbd     | Windows service, Automatic, `LocalSystem`, created with `sc create`                               | 8080  | `0.0.0.0`            | none, `username = ""`                                         |
| qBittorrent | manual start only, by decision                                                                    | 18088 | `100.86.121.94` only | bypassed for `100.64.0.0/10`; user `Lance`; localhost refused |
| Emby        | Startup-folder shortcut `%AppData%\Microsoft\Windows\Start Menu\Programs\Startup\Emby Server.lnk` | 8296  | wildcard             | kept                                                          |
| Bazarr      | Windows service `Bazarr`, Automatic                                                               | 6767  | `100.86.121.94` only | none                                                          |

- `allowedHosts`, all three Servarr apps: `localhost,127.0.0.1,100.86.121.94,lance.tail2e6179.ts.net`.
- Servarr login is still required over the tailnet. `DisabledForLocalAddresses` treats `10/8`, `172.16/12`, `192.168/16`, loopback and IPv6 ULA as local, but not `100.64.0.0/10`. Switching to `External` removes the login (`api-reference.md`, Host config).
- Log levels: Sonarr `debug`, Radarr and Prowlarr `info`.
- Servy (`C:\Program Files\Servy`) is installed but manages no service here. Check with `scripts/verify_service.py`.

## Data dirs, logs, config files

- Not recorded in the 2026-11-13 snapshot. Fetch the config and log paths with `../device-fetch.md` step 4 before editing anything.

## Firewall (2026-11-13)

- Allow: `NzbDrone` TCP 8989, 7878, 9696 from `100.64.0.0/10`. `SABnzbd` and `SABnzbd-console` from `100.64.0.0/10`.
- Block: `arr-tailscale-only` on TCP 8989, 7878, 9696, 6767 from `192.168.0.0/16`, `172.16.0.0/12`, `10.0.0.0/8`.
- qBittorrent, Bazarr and Emby program rules allow from anywhere. qBittorrent and Bazarr stay tailnet-only through their bind address instead.

## Paths and wiring

- Root folders: Sonarr `C:\Media\Library\TV`, Radarr `C:\Media\Library\Movies`.
- SABnzbd: `download_dir = C:\Media\usenet\.incomplete`, `complete_dir = C:\Media\Usenet`. `local_ranges = 100.64.0.0/10,` (no IPv6 range). `host_whitelist = *.tail2e6179.ts.net,`.
- SABnzbd has no Windows service from its installer. Its installer's service command refuses in a non-interactive shell (`StartServiceCtrlDispatcher` error). Create the service with `sc.exe create`, then write `-f <inifile>` into `HKLM\SYSTEM\CurrentControlSet\services\SABnzbd\CommandLine` (`REG_MULTI_SZ`), as the installer's `set_serv_parms` would.
- Category folders: `tv` and `movies` stage as usual (`C:\Media\Usenet\TV`, `C:\Media\Usenet\Movies`, `C:\Media\Torrent\TV`, `C:\Media\Torrent\Movies`). SABnzbd's `music`, `xxx`, `books`, `general` and `*` categories, and qBittorrent's `music` category, write straight into `C:\Media\Library\<Name>` and skip staging.
- qBittorrent default save path `C:\Media\Torrent\.incomplete`.
- Bazarr binds `100.86.121.94:6767` (`general.ip` in its `config.yaml`). Localhost is refused, and a cold boot before the tailnet is up risks the `10049` bind failure.

## Verification log

- 2026-11-13, from the laptop: the desktop's six apps answered over the tailnet on all four address forms, with redirects off. The desktop's LAN address `192.168.0.114` timed out on 8989, 7878, 9696, 8080 and 8085; Emby answered there.
