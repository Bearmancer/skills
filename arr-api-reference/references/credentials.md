# Credentials

Applies to every device. Which values a device uses and whether its `.env` files exist: `devices/<device>.md`.

## Rule

Every credential lives in `~\.secrets\<Service>.env`, one file per service, `KEY=value` lines, no quotes. Never in this repo, a ledger, a log or chat. Why: each key is accepted as the only gate on that app's API, and a key printed into a log is a key leaked.

## Sourcing

Enumerate the directory rather than naming files. Read the values into the process and never print one.

```powershell
$secrets = @{}
Get-ChildItem "$HOME\.secrets\*.env" | ForEach-Object {
    Get-Content $_ | Where-Object { $_ -match '^\s*[^#=\s][^=]*=' } | ForEach-Object {
        $k, $v = $_ -split '=', 2
        $secrets[$k.Trim()] = $v.Trim()
    }
}
```

Python: `arr_scripts.secrets_env()`. The key getters (`get_arr_api_key`, `get_sab_api_key`, `get_bazarr_api_key`) prefer it and fall back to the app's own config file.

## Files

`<ProgramData>` is `%ProgramData%`, `<APPDATA>` is `%APPDATA%`, `<LOCALAPPDATA>` is `%LOCALAPPDATA%`.

| File                | Must contain                                                         | Live value comes from                                                                |
| ------------------- | -------------------------------------------------------------------- | ------------------------------------------------------------------------------------ |
| `Sonarr.env`        | `SONARR_API_KEY=<32-hex>`                                            | `<ProgramData>\Sonarr\config.xml` `ApiKey`                                           |
| `Radarr.env`        | `RADARR_API_KEY=<32-hex>`                                            | `<ProgramData>\Radarr\config.xml` `ApiKey`                                           |
| `Prowlarr.env`      | `PROWLARR_API_KEY=<32-hex>`                                          | `<ProgramData>\Prowlarr\config.xml` `ApiKey`                                         |
| `SABnzbd.env`       | `SABNZBD_API_KEY=<32-hex>`                                           | `api_key` in `[misc]` of `sabnzbd.ini` (`device-fetch.md` step 4)                    |
| `qBittorrent.env`   | `QBITTORRENT_USERNAME=<name>`                                        | `web_ui_username` from `GET /api/v2/app/preferences`                                 |
| `Bazarr.env`        | `BAZARR_API_KEY=<32-hex>`                                            | `auth.apikey` in `<ProgramData>\Bazarr\config\config.yaml`                           |
| `Emby.env`          | `EMBY_API_KEY=<32-hex>`                                              | `Tokens_2.AccessToken` in `<APPDATA>\Emby-Server\programdata\data\authentication.db` |
| `OpenSubtitles.env` | `OPENSUBTITLES_USERNAME=<name>`, `OPENSUBTITLES_PASSWORD=<password>` | provider account (Bazarr `opensubtitlescom`)                                         |
| `Addic7ed.env`      | `ADDIC7ED_USERNAME=<name>`, `ADDIC7ED_PASSWORD=<password>`           | provider account (Bazarr, provider disabled)                                         |
| `SubDL.env`         | `SUBDL_API_KEY=<key>`                                                | provider account (Bazarr `subdl`)                                                    |

## Checks

- Verify a copy: compare the `.env` value with the live value in-process and print only the boolean. Then prove it works: an authenticated call with the `.env` value answers 200, a wrong key answers 401.
- qBittorrent stores no password here. Its WebUI skips auth for localhost and the tailnet ranges, and the password exists only as a PBKDF2 hash in `qBittorrent.ini`. Why: there is no plaintext to copy. If a login is ever needed, set one with `setPreferences` and add `QBITTORRENT_PASSWORD` to `qBittorrent.env`.
- Emby: its key can be the arr-named token already in `Tokens_2`, or a dedicated one from `POST /emby/Auth/Keys?App=<name>`. Mint a dedicated key when the arr key should not be shared.
- Servarr `External` auth: the API key is the only gate on the API. SABnzbd has no web login (`username = ""`) but still requires `apikey` for its API.
- Provider accounts (`OpenSubtitles`, `Addic7ed`, `SubDL`) are external logins, not app logins. Leave them as they are.
