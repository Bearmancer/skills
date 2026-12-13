# Fetch one machine's values

Use when no device doc matches `hostname`, or a doc value disagrees with live state. The output is a device doc in `devices/`. Run the commands on the machine itself, in PowerShell.

Never print a value from `~\.secrets` or from an app's key field (`ApiKey`, `api_key`, `auth.apikey`, `Tokens_2`). Read the other fields with the patterns below.

## Steps

1. Identify the device. Run `hostname` and `tailscale ip -4`. Done when the hostname and tailnet IPv4 are noted.
2. Find which apps run here. Run:
   ```powershell
   Get-Service Sonarr, Radarr, Prowlarr, SABnzbd, Bazarr -ErrorAction SilentlyContinue | Select-Object Name, Status, StartType
   Get-Process Sonarr.Console, Radarr.Console, Prowlarr.Console, SABnzbd, qbittorrent, EmbyServer -ErrorAction SilentlyContinue | Select-Object Name, Id
   ```
   Done when every app is accounted for as a service, a user process, or absent. An app absent here gets no section in the doc.
3. Map listeners to apps. Run:
   ```powershell
   Get-NetTCPConnection -State Listen | ForEach-Object {
       [pscustomobject]@{ Proc = (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName; Addr = $_.LocalAddress; Port = $_.LocalPort }
   } | Where-Object Proc -match 'Sonarr|Radarr|Prowlarr|SABnzbd|qbittorrent|EmbyServer|python'
   ```
   Done when each running app's port and bind address are noted. A listener on `0.0.0.0`, `::` or `*` is a wildcard bind. A listener on one address is a tailnet or LAN bind.
4. Read each app's ports and binds from its config file. Print only the lines below:
   - Servarr (Sonarr, Radarr, Prowlarr): `Select-String -Path "$env:ProgramData\<App>\config.xml" -Pattern '<(Port|BindAddress|LogLevel)>[^<]*<' | ForEach-Object Line`
   - SABnzbd: `sc.exe qc SABnzbd` shows the `-f` ini path in `BINARY_PATH_NAME`; with no `-f`, the ini is `$env:LOCALAPPDATA\sabnzbd\sabnzbd.ini`. Read the `[misc]` block only: `host`, `port`, `inet_exposure`, `local_ranges`, `host_whitelist`, `download_dir`, `complete_dir`, `dirscan_dir`. `[[servers]]` blocks also carry `host`/`port` (Usenet providers); skip them.
   - qBittorrent: `Select-String -Path "$env:APPDATA\qBittorrent\qBittorrent.ini" -Pattern 'Port=|Address=|SavePath=|TempPath=|bypass_auth'`
   - Bazarr: read the `general:` block only (`ip`, `port`) from `$env:ProgramData\Bazarr\config\config.yaml`. Do not print `auth:`.
   - Emby: the folder is two levels above the running `EmbyServer.exe`. Emby stopped (no process) yields an empty path and the wrong file `\programdata\config\system.xml`, so fall back to the documented `E:\Programs\Emby-Server`:
     ```powershell
     $exe = (Get-Process EmbyServer -ErrorAction SilentlyContinue | Select-Object -First 1).Path
     $emby = if ($exe) { $exe | Split-Path | Split-Path } else { 'E:\Programs\Emby-Server' }
     Select-String -Path "$emby\programdata\config\system.xml" -Pattern 'HttpServerPortNumber>'
     ```
     Done when every running app's port, bind and log level is noted.
5. Read the paths the apps use. Use the APIs with the key from `credentials.md`:
   - Root folders: `GET /api/v3/rootfolder` (Sonarr, Radarr).
   - SABnzbd categories and their dirs: `mode=get_config&section=categories`.
   - qBittorrent save and temp paths: `GET /api/v2/app/preferences` (`save_path`, `temp_path`); categories: `GET /api/v2/torrents/categories`.
   - Emby libraries: `GET /Library/VirtualFolders` (`Name`, `Locations`).
     Done when every root folder, category dir and library location is noted.
6. Read the firewall. Run:
   ```powershell
   Get-NetFirewallRule -Enabled True -Direction Inbound | ForEach-Object {
       [pscustomobject]@{ Rule = $_.DisplayName; Action = $_.Action; Port = ($_ | Get-NetFirewallPortFilter).LocalPort; Remote = ($_ | Get-NetFirewallAddressFilter).RemoteAddress }
   } | Where-Object Rule -match 'arr|NzbDrone|SABnzbd|qbt|qBittorrent|Bazarr|Emby|Tailscale|block'
   ```
   Done when every rule touching an app port is noted with its action and remote scope. A block beats an allow on the same port.
7. Read auth and `allowedHosts`: `GET /api/v3/config/host` (Sonarr, Radarr) and `GET /api/v1/config/host` (Prowlarr). Note `authenticationMethod`, `username` and `allowedHosts`. Never note `password`. Done when all three apps are noted.
8. Read versions and indexers: `GET /api/v3/system/status` (`version`) for Sonarr and Radarr, `GET /api/v1/system/status` for Prowlarr, `GET /api/v1/indexer` for Prowlarr's indexers with `enable` and `protocol`, `GET /api/v3/indexer` for each app's indexers with `baseUrl`. Done when each app's version and indexer list is noted.
9. Write `devices/<name>.md` in the layout of `devices/desktop.md`: identity, services, data dirs and logs, paths and wiring, indexers, firewall, remote hosts, verification log. Put the snapshot date in the header. Done when every value from steps 1 to 8 is in the doc and the doc names the date.

## Design each machine must meet

Check these in steps 3, 6 and 7. A deviation is allowed only when the device doc says why.

- Wildcard bind, closed by the firewall. Servarr and SABnzbd bind `*`, `0.0.0.0` or `::`. Firewall allow rules are scoped to `100.64.0.0/10` (Tailscale) and block rules cover LAN ranges. Why: a bind to a tailnet IP fails at boot with `SocketException 10049` when the app starts before the tailnet interface is up. Where a device binds a tailnet IP on purpose, localhost is refused there, and the boot risk applies.
- `allowedHosts` names this device: `localhost`, `127.0.0.1`, its tailnet IP, its tailnet name and its IPv6 literal. Why: a value copied from another device returns 400 on every tailnet request. Host filtering reloads only at service restart.
- SABnzbd web exposure: `inet_exposure = 0`, `local_ranges` lists the tailnet ranges, `host_whitelist` names this device. Why: tailnet peers count as local and everyone else is refused.
- Emby is the exception: reachable from LAN and tailnet, login kept.
- No arr-related Scheduled Task.
