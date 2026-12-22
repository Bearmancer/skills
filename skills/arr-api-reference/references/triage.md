# Something is broken right now

## First, is the app serving?

Look at the listener, before any call to an API:

```powershell
Get-NetTCPConnection -State Listen -LocalPort <port> -ErrorAction Ignore | Select-Object LocalAddress, OwningProcess
```

The port is in the app's config file ([device-fetch.md](device-fetch.md#where-each-value-lives)). Neither the service's state nor the list of processes answers this: all four services have read `STOPPED` while leftover processes still served, and a process can sit there without serving.

- **A process that serves nothing.** It runs, but `Get-NetTCPConnection -State Listen -OwningProcess <pid>` is empty and a call is refused. It also blocks a fresh start: Sonarr, Radarr and Prowlarr quit when another instance runs, even a dead one. `Stop-Process -Id <pid> -Force`, then start the app.
- **Two `SABnzbd.exe`,** neither listening, with a log that ends days ago: one from boot, one by hand. Stop both and start one ([sabnzbd.md](sabnzbd.md#as-a-windows-service)). Check that one process listens before you touch anything else. Sonarr's settings need no change.
- **"API key missing" in an app's health,** after it was down: a call that reached it without a key, not a wrong setting. Leave it.

## "All download clients are unavailable due to failures"

Nearly always the client is down, and its settings are fine.

1. Look at the client's listener, as above, and start it if it is gone.
2. For the cause, read the end of Sonarr's log. SABnzbd being down reads `DownloadClientUnavailableException: Unable to connect to SABnzbd` and "actively refused it".
3. `POST /downloadclient/testall`, then `GET /health`: the error is gone, with no setting changed.
4. Send off what was waiting: `downloadClientUnavailable` rows stay in the queue ([servarr.md](servarr.md#queue-and-imports)).
5. Done when, about 90 seconds later, `sab_api(mode="queue")` shows jobs with `Downloading`.

## Paused jobs

A Sonarr row with `status: paused` mirrors SABnzbd's job, so resume it there: `sab_api(mode="queue", name="resume", value="<nzo_id>")`, with the `nzo_id` from `mode=queue`. Several paused rows for one release can stand for one real job. The others point at jobs lost in a restart, and drop off after the real one resumes.

## Indexers

"No indexers available", a 429, or indexers that are missing after a sync: [indexers.md](indexers.md#indexers-missing-or-failing).
