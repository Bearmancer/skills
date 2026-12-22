# qBittorrent

Base `http://<host>:<port>/api/v2`; `qbt_base()` gives this PC's. Each PC and each box has an instance of its own.

| To                          | Call                                                                                                                                                          |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| List torrents               | `GET /torrents/info`                                                                                                                                          |
| Add `.torrent` files        | `POST /torrents/add`, multipart, a `torrents` part per file, with `savepath`, `category`, `stopped`                                                           |
| Stop, start                 | `POST /torrents/stop`, `/start` with `hashes`                                                                                                                 |
| Move the files of a torrent | `POST /torrents/setSavePath` with `id=<torrent hash>&path=<folder>`; it answers 200 and moves nothing while the torrent has automatic management (`auto_tmm`) |
| Make or change a category   | `POST /torrents/createCategory`, `/editCategory` with `category`, `savePath`                                                                                  |
| Read or change settings     | `GET /app/preferences`; `POST /app/setPreferences` with the form field `json={"<name>": <value>}`                                                             |

Code: `add_qbt_torrents`, `set_qbt_category_dir`.

- **A wrong parameter name is ignored without a word.** `torrents/add` takes `savepath`, not `save_path`, and puts the torrent into the default folder otherwise. From version 5 on, `paused`, `pause` and `resume` are `stopped`, `stop` and `start`.
- **Judge an upload by the list of torrents,** not by the HTTP code. Older versions answer 200 to files that they already have or cannot read; newer ones answer 409 when none was added, and 200 when only some were. `add_qbt_torrents` compares infohashes before and after, and names what is missing. A 405 means that the call went out as a `GET`, as curl's does with nothing to send.

## Pick files inside a torrent

1. Add it with `stopped=true`.
2. `GET /torrents/files?hash=<hash>` lists the files, with `index` and `priority`.
3. `POST /torrents/filePrio` with `hash`, `id=<index>|<index>|...` and `priority`: 0 leaves files out, 7 comes first.
4. `setSavePath`, then `start`.

How much is there: `progress` per file. A file set to 0 needs no recheck, since qBittorrent drops its pieces by itself.

## Who may call

No login is asked of localhost while "bypass for localhost" is on, or of the ranges in `bypass_auth_subnet_whitelist` while `bypass_auth_subnet_whitelist_enabled` is on; on with an empty list lets nobody in. Otherwise the answer is 403. Then log in with `POST /auth/login` and send its cookie back, or send an API key as `X-API-Key` where the version has one (Web API 2.14.1).

`web_ui_domain_list` holds the names it answers to, split by `;`, with `*` as a wildcard. By default that is `*`, any name. A shorter list needs `localhost` as well, for the apps on the same PC and for `qbt_remote_add.py`.

A `Host` header whose port is not the WebUI's own gets a 401, so a tunnel needs `Host: localhost:<remote port>`.

`web_ui_username` keeps its case.

## A remote box

Where the box's WebUI answers only the box itself:

```powershell
uv run scripts/qbt_remote_add.py <ssh alias> <folder of .torrent files> <WebUI port on the box>
```

Done when it exits 0: it counts a torrent only once the box lists it. The port is in the box's `qBittorrent.conf`. For a WebUI that the tailnet can reach, pass `base="http://<tailnet name>:<port>"` to `add_qbt_torrents`.
