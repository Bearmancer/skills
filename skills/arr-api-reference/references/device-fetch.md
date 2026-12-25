# Read a PC's live values

Run these on the PC itself, in PowerShell 7. Take only the rows your task needs, and keep what you find in the session: it goes into no file here.

Print no secret: nothing from `~\.secrets`, no `ApiKey`, `api_key`, `auth` block, `Tokens_2` row or `password`. The PowerShell below leaves those out. **An API answer does not:** a whole settings object can hold the app's key, a password or its hash, so take the fields you need inside the process and print only those.

## Where each value lives

**What runs here,** as a service, a user's process or not at all:

```powershell
Get-Service Sonarr, Radarr, Prowlarr, SABnzbd, Bazarr -ErrorAction Ignore | Select-Object Name, Status, StartType
Get-Process Sonarr*, Radarr*, Prowlarr*, SABnzbd*, qbittorrent, Emby* -ErrorAction Ignore | Select-Object Name, Id, Path
Get-CimInstance Win32_Service | Where-Object Name -match 'arr$|^SABnzbd' | Select-Object Name, StartName, PathName | Format-List
```

A program with no service starts from `HKCU:\Software\Microsoft\Windows\CurrentVersion\Run`, from the Startup folder, or by hand. Where the PowerShell module `Media` is installed, `Start-ArrStack` starts whatever of the stack the PC has.

**Which port and address each app answers on.** `0.0.0.0` and `::` are wildcard binds; on any other address, loopback is refused.

```powershell
Get-NetTCPConnection -State Listen | ForEach-Object {
    [pscustomobject]@{ App = (Get-Process -Id $_.OwningProcess -ErrorAction Ignore).ProcessName; Address = $_.LocalAddress; Port = $_.LocalPort }
} | Where-Object App -match 'arr|SABnzbd|qbittorrent|Emby|python' | Sort-Object App, Port -Unique
```

Bazarr shows as `python`.

**Which firewall rules touch the apps.** A block beats an allow on the same port. A rule for a program has no port.

```powershell
$port = @{}; Get-NetFirewallPortFilter | ForEach-Object { $port[$_.InstanceID] = $_.LocalPort -join ',' }
$from = @{}; Get-NetFirewallAddressFilter | ForEach-Object { $from[$_.InstanceID] = $_.RemoteAddress -join ',' }
$program = @{}; Get-NetFirewallApplicationFilter | ForEach-Object { $program[$_.InstanceID] = $_.Program }
Get-NetFirewallRule -Enabled True -Direction Inbound | ForEach-Object {
    [pscustomobject]@{ Rule = $_.DisplayName; Action = $_.Action; Port = $port[$_.InstanceID]; From = $from[$_.InstanceID]; Program = $program[$_.InstanceID] }
} | Where-Object { "$($_.Rule) $($_.Program)" -match 'arr|NzbDrone|SABnzbd|qbt|qBittorrent|Emby|Tailscale' -or $_.Port -match '<port>|<port>' } | Format-List
```

**From each app's config file,** where the API needs the app to be up:

| App                      | File                                                                                                                                                                                                                                                                                             | Read only                                                                                                                                                                                             |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Sonarr, Radarr, Prowlarr | `$env:ProgramData\<App>\config.xml`                                                                                                                                                                                                                                                              | `Port`, `BindAddress`, `UrlBase`, `LogLevel`                                                                                                                                                          |
| SABnzbd                  | what `sab_ini()` in `scripts/arr_scripts.py` returns                                                                                                                                                                                                                                             | in `[misc]`: `host`, `port`, `inet_exposure`, `local_ranges`, `host_whitelist`, `download_dir`, `complete_dir`, `dirscan_dir`. A `[[servers]]` block has a `host` and `port` too: a Usenet provider's |
| qBittorrent              | `$env:APPDATA\qBittorrent\qBittorrent.ini`                                                                                                                                                                                                                                                       | `Address`, `Port`, `SavePath`, `TempPath`, `AuthSubnetWhitelist`                                                                                                                                      |
| Bazarr                   | `$env:ProgramData\Bazarr\config\config.yaml`, unless its `--config` names another folder. Under Servy, look with `servy-cli show --name=Bazarr --decrypt`, piped to `Select-String -SimpleMatch '--config'` since it also prints environment variables. The scripts read only the default folder | the `general:` block                                                                                                                                                                                  |
| Emby                     | `programdata\config\system.xml`, two folders above the running `EmbyServer.exe`                                                                                                                                                                                                                  | `HttpServerPortNumber`                                                                                                                                                                                |

Logs: `logs` beside the file for Sonarr, Radarr, Prowlarr and SABnzbd, `log` beside the `config` folder for Bazarr, `$env:LOCALAPPDATA\qBittorrent\logs`, and `programdata\logs` for Emby. Emby's folder is also found while it is stopped: `emby_root()` in `scripts/emby_log.py`.

**From the apps' APIs,** with `arr_base_and_headers(app)`, `sab_api` and `qbt_base()` of `scripts/arr_scripts.py`:

| Value                                                | Call                                                                                                                                                                                                                                  |
| ---------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Library folders                                      | Sonarr, Radarr: `GET /rootfolder`                                                                                                                                                                                                     |
| Download folders and each category's                 | `sab_api(mode="get_config", section="categories")`; qBittorrent: `save_path` and `temp_path` from `/app/preferences`, and `/torrents/categories`                                                                                      |
| Emby's libraries                                     | `GET /Library/VirtualFolders`                                                                                                                                                                                                         |
| Login, `allowedHosts`, bind                          | Sonarr, Radarr, Prowlarr: `authenticationMethod`, `authenticationRequired`, `username`, `allowedHosts`, `bindAddress`, `port` from `GET /config/host`; qBittorrent: `web_ui_username` and the `bypass_*` fields of `/app/preferences` |
| Version                                              | `GET /system/status`; `sab_api(mode="version")`; qBittorrent: `/app/version`                                                                                                                                                          |
| Indexers, and which Prowlarr each app gets them from | Prowlarr: `GET /indexer` (`enable`, `protocol`, `appProfileId`); Sonarr, Radarr: `GET /indexer` (`baseUrl`)                                                                                                                           |

**Names:** `tailscale status --json` has this PC's full name in `Self.DNSName` and the others' in `Peer`. SSH aliases are in `~/.ssh/config`.

## The design every PC should meet

Compare with it whenever you read these values. A difference is not yours to fix: tell the user, and change it only on their word.

- **The home LAN is let in wherever the tailnet is.** Every app's port stays reachable from both. A firewall rule, local range or login bypass that names the tailnet names the LAN beside it.
- **A wildcard bind, closed by the firewall.** The apps bind `*`, `0.0.0.0` or `::`. The tailnet ranges are `100.64.0.0/10` and `fd7a:115c:a1e0::/48`, and one block rule covers every address outside them and the LAN. A block beats an allow, so an installer's allow-from-any rule opens nothing more. Why a wildcard: a bind to the PC's own tailnet address fails at boot with `SocketException 10049` when the app starts before Tailscale does, and stops working when the address changes.
- **Allowed-hosts lists hold what callers use:** loopback, and the PC's short and full Tailscale names. Sonarr, Radarr and Prowlarr list the PC's LAN and tailnet addresses too; qBittorrent takes any name. Each app's rules: [servarr.md](servarr.md#who-may-call), [sabnzbd.md](sabnzbd.md#who-may-call), [qbittorrent.md](qbittorrent.md#who-may-call), [bazarr.md](bazarr.md).
- **Logins:** Sonarr, Radarr and Prowlarr use a Forms login, disabled for local addresses. SABnzbd and Emby have a login. qBittorrent asks none of localhost, the home LAN or the tailnet. The API keys stay required.
- **SABnzbd treats the LAN and the tailnet as local:** `inet_exposure = 0`, with loopback, the home LAN and both tailnet ranges in `local_ranges`.
- **Services start by themselves,** as Windows services or at sign-in, and never from a scheduled task.
