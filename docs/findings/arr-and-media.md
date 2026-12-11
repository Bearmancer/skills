# Arr stack, RuTracker and media-server lessons

Archived verbatim from Fibery Findings (Dev/Issue Kind Finding) on 2026-12-11, then removed from Fibery. One section per lesson, ordered by Fibery issue number; "Issue N" is the former Fibery public id.

## Rejected extensions may not include valid media file extensions: .iso (Sonarr API)

Issue 574 · Shared · OpenCode · verified 2026-12-03

Sonarr treats .iso as media. Rule: block by title custom format; read back via API. open.

## work 3 size check FAIL ratio 1.12668484973309

Issue 583 · Shared · OpenCode · verified 2026-12-03

local bitrate above the disc mean; the file was not defective. Rule: do not treat a size ratio alone as a defect. recorded.

## port exclusion add exit 1 'being used by another process'; wizard window hung at the ENTER hold

Issue 584 · Shared · OpenCode · verified 2026-12-03

Bazarr held the port; agent launch did not redirect output. Rule: never add exclusions on a bound port; redirect output on agent launches. recorded.

## dry run paired a 198.7 s file to an episode Sonarr rejects as Sample and skipped four real segments

Issue 585 · Shared · OpenCode · verified 2026-12-03

fixed 1000 s pair threshold plus title match. Rule: review the dry-run plan before import. recorded.

## subtitle upgrade overwrote blocked-for sidecars; later upgrades from another provider

Issue 586 · Shared · OpenCode · verified 2026-12-03

block was per id and per provider, covering only measured ids. Rule: measure every candidate before blocking. recorded.

## Check candidate fit before retrying a subtitle run (E06 ended BAD, rc=3)

Issue 587 · Shared · OpenCode · verified 2026-12-03

The best candidate at offset 0 had framerate drift. Rule: check fit before retrying a subtitle candidate.

## podnapisi absent from GET /api/providers

Issue 600 · Shared · OpenCode · verified 2026-12-03

the provider no longer ships with Bazarr 1.6.2; config still lists the dead name. Rule: read the live provider list before configuring. open.

## GET /api/v3/episode 400; KeyError on bz_series[0] and 'data'

Issue 601 · Shared · OpenCode · verified 2026-12-03

seriesId is required; some Bazarr endpoints wrap in data, others return bare objects. Rule: print the response shape before indexing. fixed.

## POST returned 204 but providers became one list item; 'All providers are throttled'

Issue 602 · Shared · OpenCode · verified 2026-12-03

comma-joined field instead of repeated form fields. Rule: send one form field per item and re-GET. fixed.

## PUT series useSceneNumbering returned 202 but the value did not change

Issue 603 · Shared · OpenCode · verified 2026-12-03

XemService rewrites the flag from XEM data. Rule: treat the flag as server-derived. recorded.

## DELETE of a sibling queue id returned 404

Issue 604 · Shared · OpenCode · verified 2026-12-03

Sonarr deletes every row of the downloadId on the first call. Rule: delete once per downloadId. recorded.

## GET manualimport returned 402 library files instead of the folder contents

Issue 605 · Shared · OpenCode · verified 2026-12-03

controller routes to library files for these parameters. Rule: check the returned paths before acting. recorded.

## save_issue with status:"Done"/"Canceled" returned success but the issue never changed

Issue 606 · Shared · OpenCode · verified 2026-12-03

Old-tracker MCP param is state, not status; unknown params silently ignored. Rule: use state; re-read issue status after every state write; PR-merge auto-close can mask failed writes. fixed.

## curl to addic7ed.com returned 000, exit 28 after about 20 s

Issue 615 · Shared · OpenCode · verified 2026-12-03

site did not respond. Rule: disable the provider; record the revert step. recorded.

## RuTracker official JSON API is dead; search is HTML scraping of /forum/tracker.php

Issue 616 · Specific · Arr-Stack · verified 2026-12-03

api.t-ru.org and api.rutracker.org are NXDOMAIN; api.rutracker.cc/v1/\* answers "Temporarily disabled".

## RuTracker search params: nm (query, Windows-1251), f, o, s, start, 50 per page

Issue 617 · Specific · Arr-Stack · verified 2026-12-03

Sort o: 1 registered, 2 title, 4 downloads, 7 size, 8 last post, 10 seeders, 11 leechers; s 1 asc 2 desc. Rows: #tor-tbl tr.tCenter.hl-tr, link a.tLink to viewtopic.php?t=. Size: read td.tor-size text (the u bytes cell did not match).

## RuTracker Cloudflare managed challenge gates every non-browser stack; gate is stack-based, not IP-based

Issue 618 · Specific · Arr-Stack · verified 2026-12-03

curl, curl_cffi chrome124, Prowlarr .NET all gated; same request from the owner's browser engine from the same IP passes. The rutracker.net mirror is gated too.

## Since July 2026 hardening RuTracker demands a login captcha on every fresh session from Home's IP

Issue 619 · Specific · Arr-Stack · verified 2026-12-03

Even after the owner solved one manually. Failed login POSTs make it worse.

## cf_clearance is bound to IP + exact User-Agent + TLS and lives about 30 minutes

Issue 620 · Specific · Arr-Stack · verified 2026-12-03

Owner's browser is Vivaldi (Chromium 156), not Chrome; a standalone cookie script is fragile. Cookies are valid only with the returned userAgent. Sessions API (sessions.create, session_ttl_minutes) keeps a solved browser. Absorbed from 465.

## Prowlarr proxy routes: /api/v1/indexerProxy (+ /schema); POST needs a non-empty name; tags at /api/v1/tag

Issue 621 · Specific · Arr-Stack · verified 2026-12-03

Learned from the API surface during the session.

## Prowlarr indexer-to-proxy link is a shared integer tag id, not a proxyId field; proxy PUT answers 202

Issue 622 · Specific · Arr-Stack · verified 2026-12-03

No dedicated proxy field on the indexer.

## Prowlarr indexer PUT and test run a live login, so an indexer cannot be saved while login fails

Issue 623 · Specific · Arr-Stack · verified 2026-12-03

Blocked the RuTracker save path.

## Prowlarr RuTrackerSettings is username/password only: no captcha, no cookie field

Issue 624 · Specific · Arr-Stack · verified 2026-12-03

Jackett's RuTracker uses ConfigurationDataCaptchaLogin (captcha in UI, cookies persisted) and has FlareSolverr support.

## FlareSolverr request schema: {cmd: request.get|post, url top-level, options.maxTimeout/postData}

Issue 625 · Specific · Arr-Stack · verified 2026-12-03

Response: solution.response is a string (HTML), plus cookies and userAgent. status ok + "Challenge solved!" proves the solve. Solve takes 15-31 s.

## FlareSolverr listen-address env var is HOST (default 0.0.0.0), not BIND_HOST

Issue 626 · Specific · Arr-Stack · verified 2026-12-03

First probe used the wrong name, so "ignored" was never proven.

## FlareSolverr INFO logging dumps full request bodies including login postData

Issue 627 · Specific · Arr-Stack · verified 2026-12-03

Use LOG_LEVEL=warn.

## Servy heartbeat is process liveness, not an app health probe; --maxRestartAttempts=0 means unlimited

Issue 628 · Specific · Arr-Stack · verified 2026-12-03

Not a readiness check.

## Servy manages only FlareSolverr on this host; ClaudeRemoteControl does not exist

Issue 629 · Specific · Arr-Stack · verified 2026-12-03

Servy manages only FlareSolverr on this host. The ClaudeRemoteControl service does not exist.

## Dummy-credential login probes fed the forum's failed-login counter; probe Cloudflare with GET only

Issue 631 · Specific · Arr-Stack · verified 2026-12-03

Mistake plus retro action 2: never login-POST a captcha-counter site.

## Fibery docs: an after: anchor on a list item nests a new list; delete_document_blocks takes deletions:[{blockId}]

Issue 632 · Specific · Arr-Stack · rule path C:\Users\Lance\.agents\references\fibery-mcp.md · verified 2026-12-03

Append with parent: {blockId: <list id>, position: "end"}. Rich-text fields cannot be updated via update_entities; read them by secret.

## Reclaim context early: stamp each fetched README or doc once extracted

Issue 633 · Specific · Arr-Stack · verified 2026-12-03

Rule: once a fetched README or doc is extracted, stamp it as extracted and drop its full text from context. Check: no extracted document is still held in full after its stamp.
