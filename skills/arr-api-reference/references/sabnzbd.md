# SABnzbd

`sab_api(mode=..., ...)` makes a call. By hand: `http://<host>:<port>/api?output=json&apikey=<key>&mode=...`. The key goes in the URL, not in a header, so keep the URL out of logs. A refused call can still answer 200, with `"status": false`.

| To                                 | Parameters                                                                                                                              |
| ---------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| Read settings                      | `mode=get_config&section=misc`, which holds the API key too, or `categories`                                                                                          |
| Change a setting                   | `mode=set_config&section=misc&keyword=<name>&value=<value>`                                                                             |
| Make a category, change its folder | `mode=set_config&section=categories&keyword=<name>&dir=<folder>`                                                                        |
| Delete a category                  | `mode=del_config&section=categories&keyword=<name>`                                                                                     |
| Move a queued job to a category    | `mode=change_cat&value=<nzo_id>&value2=<category>`                                                                                      |
| See the queue                      | `mode=queue`: `queue.slots[]` with `nzo_id`, `status`, `percentage`, `timeleft`, `cat`                                                  |
| See finished jobs                  | `mode=history&limit=<n>`: `history.slots[]` with `name`, `category`, `status`, `storage` (final), `path` (temporary), `fail_message`    |
| Stop or restart it                 | `mode=shutdown`, `mode=restart`                                                                                                         |

Code: `set_sab_category_dir`, `remove_sab_category`, `find_arr_job`.

- **Renaming a category** is a delete and a new one. The fallback category is a literal `*`, which is `%2A` in a URL.
- **A file edited while it runs is lost:** stop SABnzbd before you edit `sabnzbd.ini`.

## Who may call

- **By name:** `host_whitelist` lists whole names, in lowercase, with no wildcard; any other name gets a 403. The API can set it, and it counts at once. An address, `localhost` and a `.local` name always pass, and so does every name while a login is set.
- **By address:** `inet_exposure` says what a caller from outside may do, and `local_ranges` says who is inside. The API leaves both as they are without an error, so stop SABnzbd and edit the file. Without the tailnet's ranges there, tailnet callers are outside.
- **`host = ::`** answers IPv4, IPv6 and loopback on Windows.
- **Its web login** is `username` and `password` in `[misc]`. Empty means none, and the API wants its key either way.

## As a Windows service

- Restart it with `Restart-Service SABnzbd`. Where it is a user's program instead, start it with `explorer.exe "<path to SABnzbd.exe>"`, so that it keeps the user's own rights and does not take yours.
- **Its own service installer refuses in a shell that nobody sits at,** with a `StartServiceCtrlDispatcher` error. Make the service with `sc.exe create`, and give it its settings file through the value `CommandLine` (`REG_MULTI_SZ`: `-f`, then the path of `sabnzbd.ini`) in `HKLM\SYSTEM\CurrentControlSet\Services\SABnzbd`. Without that path, a service that runs as another account starts with empty settings.
