# Sonarr, Radarr and Prowlarr

Header `X-Api-Key`. Base `http://<host>:<port>/api/v3`, and `/api/v1` for Prowlarr: `arr_base_and_headers(app)` gives both. Indexers have [their own page](indexers.md).

| To                            | Call                                                                                                                               |
| ----------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| List or add library folders   | `GET`, `POST {"path": ...}` `/rootfolder`; `DELETE /rootfolder/{id}`                                                               |
| Test every download client    | `POST /downloadclient/testall` gives `[{id, isValid, validationFailures}]`, with HTTP 400 when one fails                           |
| Search one series again       | `POST /command {"name":"SeriesSearch","seriesId":<id>}`                                                                            |
| Find episodes and their files | Sonarr: `GET /episode?seriesId=<id>` (400 without the id), then `GET /episodefile/<id>`                                            |
| Follow a command              | `GET /command/{id}` until its `status` is neither `queued` nor `started`                                                           |
| See the live queue            | Sonarr, Radarr: `GET /queue` (`status`, `trackedDownloadStatus`, `errorMessage`). Prowlarr has none: look in the app or in SABnzbd |
| Read the health checks        | `GET /health`                                                                                                                      |

## Writing

- **A 400 says why:** `[{propertyName, errorMessage, attemptedValue}]`. "Path already configured as a root folder" means that it is there, so look instead of trying again.
- **Secrets come back as `********`** in the items: clients, indexers, applications, notifications. `/config/host` shows the app's own `apiKey` in clear, and in some versions the hash of the password. Sent back like that they stay as they were, so a `GET`, a change and a `PUT` are safe; copying an item to another PC is not, because the mask goes with it. The clear values are in the app's SQLite database, as JSON in the item's `Settings`: copy the database with its `-wal`, read the copy read-only, put the key into the target, and delete the copy, which holds every secret.
- **`apiKey` has no `value` in a schema template.** Add it to the field.
- **A field can appear twice** in an item that was fetched and sent back, with two different values. `merge_arr_fields` keeps the last of each name.
- **A `GET` right after a restart can be empty** though the database has the row. Wait about 5 seconds and look again.
- **A file edited while the app runs is lost:** the app writes `config.xml` again. Stop it, edit, start it. A change through the API needs no restart, apart from `allowedHosts`.

## Who may call

`GET` and `PUT /config/host` hold the login, the bind, the port, `launchBrowser` (a new tab at every start) and `allowedHosts`. Send the whole object back.

- **`allowedHosts`:** names, split by commas; `*.<domain>` takes every name under it. The app always takes loopback and the PC's own Windows name besides. An empty list takes any name, and is allowed only while a login is required. A change counts from the next start of the app: `/health` clears at once, but until then the old list still applies. Then call the app by its Tailscale name, to prove that nobody is locked out.
- **Letting the tailnet in without a login:** `authenticationRequired: disabledForLocalAddresses` counts Tailscale's IPv6 as local, but not its IPv4, whose clients still get the login page. Either set `trustCgnatIpAddresses` to true beside it, where `GET /config/host` shows that field, or drop the login altogether: stop the app, set `<AuthenticationMethod>External</AuthenticationMethod>` in `config.xml`, start it. The firewall is then the only gate on the web page. The API wants its key either way.
- **Username:** stored in lowercase whatever you send. To change it alone, `PUT` the object back with `password` as `GET` gave it: the mask or the hash keeps the old password, and anything else becomes the new one.

## Download clients

`add_arr_download_client` and `set_prowlarr_category_map` do these. The category chain is in `SKILL.md`.

- Prowlarr's client has its map in `categories`, beside `fields`: send both.
- `POST` tests the client first and refuses one that it cannot reach.

## Queue and imports

- **A row with `downloadClientUnavailable`** is a release that waits for its client, not a download. Once the client is back, `POST /queue/grab/bulk {"ids": [...]}` sends it (`/queue/grab` answers 405), or search the series again.
- **Deleting:** one `DELETE /queue/{id}` removes every row with the same `downloadId`, and a second for a sibling answers 404. Delete once per `downloadId`.
- **`GET /manualimport` with a `seriesId` or `movieId`** and no `downloadId` lists the library's files, and ignores `folder`. Check that the paths it returns are in the folder you asked for before you act on them.
- **Read an import plan before you apply it.** Pairing files to episodes by length alone matched a clip of three minutes to an episode, and skipped four real parts. Pair on length and title.
- **`useSceneNumbering` of a series** is set from XEM's data: a `PUT` answers 202, and the app then writes it over. Leave it.
- **Rejected extensions:** Sonarr refuses `.iso` there, since it counts as a video. Block it with a custom format on the title, and read the setting back.

## Logs

`<app>.txt` is the current log and `<app>.0.txt` the one before it; higher numbers are older. `<app>.debug.txt` is written only at `LogLevel` `debug`, and only there are the reasons under `Validation failed`, on lines that start with `--`.
