# Indexers

Sonarr and Radarr get every indexer from the Prowlarr on their own PC, at `http://<prowlarr>:<port>/<indexer id>/`. Add or repair one in Prowlarr, then sync: `POST /command {"name":"ApplicationIndexerSync","forceSync":true}`, and follow the command.

An indexer in an app whose `baseUrl` points at another Prowlarr is **outside the sync**: nothing updates or removes it. It may be the only working copy, so test it before you delete it.

## Prowlarr's own rules

- **Applications** (`/applications`, by schema) have the settings `prowlarrUrl`, `baseUrl`, `apiKey` and `syncCategories`. Turn one on or off with `syncLevel` (`fullSync`, `addOnly`, `disabled`). `enable` is derived from it: a `PUT` that changes only `enable` answers 202 and does nothing. `PUT /applications/bulk` changes only `syncLevel` and tags.
- **A 429 that comes from Prowlarr's address** is Prowlarr's, not the site's. After a failure it answers 429 for that indexer until `disabledTill` in `GET /indexerstatus`; it does the same past a query or grab limit set on the indexer. `POST /indexer/test`, with the whole indexer object, brings the site's own answer: a bad key, a 403, a ban, a name that does not resolve.
- **Turn off an indexer whose key is dead** (`enable: false`) before the next sync. Syncing it again and again got one PC's network banned by the site for a week.
- **Saving an indexer logs in to its site,** and so does testing it: while the login fails, it cannot be saved.
- **One indexer keeps vanishing from an app at each sync:** two of Prowlarr's indexers point at one of the app's, and each sync writes one over the other. Delete that indexer in the app and sync again, and Prowlarr makes both anew. To confirm, look for doubles in a copy of `prowlarr.db`: table `ApplicationIndexerMapping`, `GROUP BY AppId, RemoteIndexerId HAVING count(*) > 1`.
- **Proxies** are at `/indexerProxy`, by schema, with a `name`. A proxy serves the indexers that share a tag with it (`/tag`); there is no other link.

## Indexers missing or failing

The signs: "No indexers available with RSS sync enabled" in Sonarr's or Radarr's health, fewer indexers in an app than in Prowlarr, or `Validation failed` in the sync's log.

1. Read the `--` lines under `Validation failed` in the app's debug log ([servarr.md](servarr.md#logs)). `429:TooManyRequests` with Prowlarr's address is the backoff above. `Name: Should be unique` means that the app has an indexer of that name outside the sync.
2. Test each indexer in Prowlarr for the site's own answer. A bad key, a 403 or a ban needs new credentials from the user: turn that indexer off until then.
3. Read each app indexer's `baseUrl`. Test one that points at the other PC with a real search, `<baseUrl>api?t=tvsearch&apikey=<that Prowlarr's key>`. To bring it over, copy the indexer's key into the local Prowlarr ([masked secrets](servarr.md#writing)), sync, and delete the foreign entry.
4. Done when every app indexer points at the local Prowlarr, `POST /indexer/testall` is valid throughout, and both apps' health is empty after one more sync.

## Sites that guard their login

- **Probe a site that counts failed logins with `GET` only,** never with a login, not even a made-up one: each failure raises the count and makes the lockout worse. RuTracker is one.
- **Passing Cloudflare is not logging in.** A login captcha is a second gate, and Prowlarr's RuTracker settings have no field for a captcha or a cookie. Jackett's RuTracker asks for the captcha and keeps the cookie.
- **Cloudflare judges the client's network stack,** not only its address. A `cf_clearance` cookie works only from the same address, with the same User-Agent and TLS stack, for about half an hour.
- **Searching RuTracker** means reading `/forum/tracker.php`, since its JSON API is gone. Parameters: `nm` the words (Windows-1251), `f` forum ids, `o` the order (`1` registered, `2` title, `4` downloads, `7` size, `8` last post, `10` seeders, `11` leechers), `s` its direction (`1` up, `2` down), `start` the offset, 50 to a page. Rows are `#tor-tbl tr.tCenter.hl-tr`, with the link in `a.tLink` and the size in `td.tor-size`.
