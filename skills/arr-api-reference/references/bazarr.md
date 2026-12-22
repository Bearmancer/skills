# Bazarr

Header `X-API-KEY`, or `apikey` in the query or the form. `bazarr_base()` gives the address, and `get_bazarr_api_key()` the key, which is under `auth:` in `config.yaml` and not under `general:`. It works with Sonarr and Radarr only; `wire_bazarr()` points it at both. Prowlarr and Emby are nothing to it.

- **Settings:** `GET /api/system/settings` gives all of them. `POST` takes **form fields** named `settings-<section>-<key>`, only those that change, and answers 204. A JSON body also answers 204, and saves nothing. The route is not in its API page, and neither is `POST /api/system?action=restart`.
- **A list** takes the same field once per item. Joined with commas, it is stored as one item.
- **A value out of range** answers 406 with the allowed ones, and nothing is saved.
- **No restart is needed** after a change to the Sonarr or Radarr settings.
- **Answers differ in shape:** some routes wrap their rows in `data`, others do not. Print the shape before you index into it.
- **Providers:** look at `GET /api/providers` before you set one up. It leaves out those that a new version dropped, though `config.yaml` may still name them. When you turn one off because it times out, write down how to turn it on again.
- **`allowed_hosts`** under `general`, where the version has it: whole names, and `.<domain>` for everything under a domain. Empty takes any name.
