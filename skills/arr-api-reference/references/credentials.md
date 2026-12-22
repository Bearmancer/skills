# Credentials

Every credential lives in `~\.secrets\<Service>.env`, one file per service, as `KEY=value` lines without quotes. Never put one in this repo, a log, a note or the chat: each of these keys is the only gate on its app's API, and a printed key is a leaked one.

## Use one

Open only the file of the service you need, read its values into the process, and print none.

- **Python:** the key functions in `scripts/arr_scripts.py` take the `.env` value first, then the app's own config file. `secrets_env("Sonarr")` returns one whole file.
- **PowerShell:**

  ```powershell
  $secrets = @{}
  Get-Content "$HOME\.secrets\Sonarr.env" | Where-Object { $_ -match '^\s*[^#=\s][^=]*=' } | ForEach-Object {
      $k, $v = $_ -split '=', 2
      $secrets[$k.Trim()] = $v.Trim()
  }
  ```

## The files

| File                | Must hold                                         | The live value                                                                                    |
| ------------------- | ------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| `Sonarr.env`        | `SONARR_API_KEY`                                  | `ApiKey` in the app's `config.xml`                                                                |
| `Radarr.env`        | `RADARR_API_KEY`                                  | the same                                                                                          |
| `Prowlarr.env`      | `PROWLARR_API_KEY`                                | the same                                                                                          |
| `SABnzbd.env`       | `SABNZBD_API_KEY`                                 | `api_key` in `[misc]` of `sabnzbd.ini`                                                            |
| `Bazarr.env`        | `BAZARR_API_KEY`                                  | `auth.apikey` in `config.yaml`                                                                    |
| `Emby.env`          | `EMBY_API_KEY`                                    | a row of `Tokens_2` in `authentication.db` ([emby.md](emby.md#keys))                              |
| `qBittorrent.env`   | `QBITTORRENT_USERNAME`                            | `web_ui_username` in `/api/v2/app/preferences`                                                    |
| `OpenSubtitles.env` | `OPENSUBTITLES_USERNAME`, `OPENSUBTITLES_PASSWORD` | the provider's own account (Bazarr's `opensubtitlescom`)                                          |
| `Addic7ed.env`      | `ADDIC7ED_USERNAME`, `ADDIC7ED_PASSWORD`          | the provider's own account (Bazarr's `addic7ed`)                                                  |
| `SubDL.env`         | `SUBDL_API_KEY`                                   | the provider's own account (Bazarr's `subdl`)                                                     |

Where each config file is: [device-fetch.md](device-fetch.md#where-each-value-lives).

- **Check a copy** by comparing it with the live value inside the process and printing only true or false. Then prove it: a call with it answers 200, and a wrong key answers 401, or 403 from SABnzbd.
- **qBittorrent has no password here.** Its WebUI lets localhost and the tailnet in without a login, and it stores its password only as a hash, so there is nothing to copy. When a login is needed, set a password with `setPreferences` and add it as `QBITTORRENT_PASSWORD`. Newer versions also take an API key ([qbittorrent.md](qbittorrent.md#who-may-call)).
- **Accounts with a provider** are not app logins, so leave them as they are: OpenSubtitles, Addic7ed and SubDL, and the Usenet servers in `[[servers]]` of `sabnzbd.ini`.
