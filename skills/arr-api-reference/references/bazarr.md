# Bazarr

Header `X-API-KEY`, or `apikey` in the query or the form. `bazarr_base()` gives the address, and `get_bazarr_api_key()` the key, which is under `auth:` in `config.yaml` and not under `general:`. It works with Sonarr and Radarr only; `wire_bazarr()` points it at both. Prowlarr and Emby are nothing to it.

- **Settings:** `GET /api/system/settings` gives all of them, every key and password in clear, so print single values. `POST` takes **form fields** named `settings-<section>-<key>`, only those that change, and answers 204. A JSON body also answers 204, and saves nothing. The route is not in its API page, and neither is `POST /api/system?action=restart`.
- **A list** takes the same field once per item. Joined with commas, it is stored as one item.
- **A value out of range** answers 406 with the allowed ones, and nothing is saved.
- **No restart is needed** after a change to the Sonarr or Radarr settings.
- **Answers differ in shape:** some routes wrap their rows in `data`, others do not. Print the shape before you index into it.
- **Providers:** `GET /api/providers` lists those that are both turned on and still part of this version. So turn one on, in `general.enabled_providers` with the whole list, and look: one that is missing then was dropped, though `config.yaml` may go on naming it. When you turn one off because it times out, write down how to turn it on again.
- **`allowed_hosts`** under `general`, where the version has it: whole names, and `.<domain>` for everything under a domain. Empty takes any name. Bazarr adds only an address that it is bound to, so with a wildcard bind the list needs `127.0.0.1` and `localhost` too, or every call from the PC itself is refused. A list that would refuse the caller answers 400 and is not saved.
