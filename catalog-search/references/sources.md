# Sources: what each exposes and what failed

Per-site state only: what each source gives, the route that worked, and walls. Dated measurements, clause baselines, the count spread and the worked example live in `playbook.md`; the method lives in `SKILL.md`. Measured 2026-12-02 and 2026-12-09 (marked per row). Re-verify before relying on a field.

## AVBASE (avbase.net) — 2026-12-02, re-checked 2026-12-09

- Best structure: maker page, label, series page (volumes in release order with dates), work page (tags, cast, description).
- Title and blurb search `works?q=<urlencoded>` states its result count; exact phrases work (`最初は抵抗` 9 works, `最初は嫌がる` 1 work). The count spans title + blurb + cast — treat it as discovery breadth, not a cast-confirmed filmography size. Name-scoped keyword baselines: `playbook.md`.
- Work-page tags stop at the setting (`エステ・マッサージ`, `マッサージ・リフレ`): no reluctance, surprise or pacing tags (2026-12-02). The 豊胸 tag 404s.
- Freshest checked source: a 2027-01-08 dated work appeared in results (2026-12-09).
- Work id form: `<maker-prefix>:<CODE>`, for example `peachdp:PTS-499`, `gos:GS-1877`, `faleno:FTK-012`. A bare code also resolves (`NASK-476`).
- Fetching: the 2026-12-02 note said static fetch was enough; on 2026-12-09 a static fetch returned the shell — client-rendered now, extract through a rendering fetcher (tavily advanced worked). Parse result lists by splitting on the id-line anchor first — the failure notes live in `playbook.md`.

## JAV performer and filmography sites — 2026-12-09

| Source                            | Gives                                                                                     | Route that worked       | Limit                                                                            |
| --------------------------------- | ----------------------------------------------------------------------------------------- | ----------------------- | -------------------------------------------------------------------------------- |
| Scenedex                          | scene-level DB: works AND scene counts, debut work/date, maker % share, co-stars, tattoos | exa fetch renders fully | its birthdate row conflicts with other bio sources (see `playbook.md` conflicts) |
| JAVSimilar                        | filmography with English tag facets, Solo filter                                          | exa fetch               |                                                                                  |
| JAVDatabase                       | idol page with codes + titles                                                             | tavily advanced         | both `/idols/` and `/idiols/` resolve                                            |
| JavCup                            | filmography incl. uncensored; alias list; physical profile                                | exa search content      | richest alias list of the checked sites                                          |
| JAV Cafe                          | filmography; states release-date range                                                    | tavily advanced         |                                                                                  |
| NUKIPICK                          | per-work FANZA official sample player + rating; per-actress 出演作 count                  | tavily advanced         | content id lowercased in path (`ksbj00419`)                                      |
| avsagashi                         | works newest-first with 別名義 labels                                                     | exa search              |                                                                                  |
| avactress.net                     | actress works list                                                                        | exa search              | URL-level evidence only                                                          |
| JAV CodeWiki                      | profile + filmography                                                                     | exa search              | UNRELIABLE: measurement outlier + severe undercount — pointer only               |
| javhdnow, jav.do, Javhub, JAVTool | filmography counts in search-result titles                                                | tavily search           | search-hit evidence only; pages not opened                                       |

Blocked or partial — 2026-12-09:

| Source  | Wall                                                                    | Note                                                                                                                                   |
| ------- | ----------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| IAFD    | 17-char extract on tavily advanced and TinyFish                         | route-specific: served a full studio crawl on 2026-12-02; the `performer-filter.md` pipeline depends on it — re-check before depending |
| StashDB | same wall (login)                                                       | keyed GraphQL path per `performer-filter.md` is the intended route                                                                     |
| JAVDB   | age gate passes; `f=actor` cards don't render                           | actor pages need a rendered browser or API                                                                                             |
| JAVBus  | JS search modal                                                         | needs rendered browser                                                                                                                 |
| TMDB    | one performer-name probe returned only an unrelated person (2026-12-09) | coverage beyond that single probe untested; do not use                                                                                 |

## Other catalogs — 2026-12-02, carried; not re-checked 2026-12-09

| Source              | Use                                                                                                      | Limit                                                          |
| ------------------- | -------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------- |
| minnano-av          | maker and series pages with full runs and counts                                                         | actress-page works list lazy-loads (2026-12-09); no style tags |
| JAV-A               | series page states "N works", numbered run                                                               | search by site only                                            |
| FANZA               | official store, maker then genre filter; content id `h_021pts` + 5 digits (`PTS-499` is `h_021pts00499`) | genre filter keeps esthetic and massage separate; combine both |
| MissAV, JavTrailers | English titles, label pages                                                                              | no series grouping; verify any hit back on AVBASE by code      |
| javinfo.dev         | cast, cup filter                                                                                         | no natural-versus-enhanced flag                                |

## Quality signals for 1970s titles — 2026-12-03, one performer's filmography sampled

| Source                          | Route that worked                                                                                                                                                                                                                                          | Gives                                                                                                                                                                                                             | Limit                                                                                                                                                                                                                                                            |
| ------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| IAFD title page                 | search `GET https://www.iafd.com/ramesearch.asp?searchtype=comprehensive&searchstring=<name>` (path-style search 404s); person `https://www.iafd.com/person.rme/id=<uuid>`; title `.../title.rme/id=<uuid>`; `perfid=<Name>` redirects for some names only | `Magazine Reviews` (Adam Film World, Hustler Erotic Video), `Honors and Awards` (AVN awards, AVN 500 Greatest Adult Films), `External Reviews` (RAME, Adult DVD Talk). Year and minutes by regex on stripped text | no user rating; 1970s coverage sparse; per-signal coverage on a 98-title sample (2026-12-11) in `quality-ranking.md`. Plain fetch returns a JS shell; the TinyFish fetch renders search and title pages                                                          |
| Wikipedia canon and award lists | static GET, 200: `Golden_Age_of_Porn` (names the canon titles), `XRCO_Hall_of_Fame`, `XRCO_Award`                                                                                                                                                          | canon and hall-of-fame lists                                                                                                                                                                                      | `AVN_500_Greatest_Adult_Films` 404s; AVN 500 is readable per title on IAFD only; `XRCO_Hall_of_Fame` lists people, not titles (2026-12-11); the `Adult_Film_Association_of_America` page exists and notes an annual awards ceremony, its title list was not read |

Stub and JS-shell pages do not count as coverage.

## Performer attribute sources — 2026-12-02, Babepedia re-confirmed 2026-12-09

| Source       | Gives                                                                                                                             | Notes                                                                                                                                                                                                                                                                                                                                                     |
| ------------ | --------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| StashDB      | `breast_type`, `cup_size`, `band_size` per performer                                                                              | needs an invite and an API key; see `performer-filter.md`                                                                                                                                                                                                                                                                                                 |
| FreeOnes bio | `Boobs fake` or `natural`, `Bust`, `Cup`, `Bra`, `Butt` as text                                                                   | `https://www.freeones.com/<Slug>/bio`; slug is `First_Last` with every letter after the first lowercased (`A.j._Applegate`); some slugs 404                                                                                                                                                                                                               |
| Babepedia    | `Boobs: Real` / `Natural` / `Fake` (an `Enhanced` label is parsed by `fetch-resumable.mjs` but not yet seen), `Bra/cup size: 34C` | `https://www.babepedia.com/babe/<Slug>`; the bare `/<Slug>` 404s. Slug keeps case (`A.J._Applegate`). A 404 means no page under that slug, not that the performer has no page; `sitemapmain.xml` to `sitemapmain5.xml` list 250,000 `/babe/` URLs for slug lookup. Re-confirmed live 2026-12-09 on one performer (conversions shown, Real/Natural stated) |
| Boobpedia    | performer cup type, aliases, measurements                                                                                         | no scene data                                                                                                                                                                                                                                                                                                                                             |

Measured on 1,573 roster names (2026-12-02): FreeOnes returned a page for nearly all but only 1,273 of the first 1,477 carried a `Boobs` line; Babepedia returned 1,572 rows with 1,473 carrying one. A value can be a bare cup (`B`, `DD`) rather than band plus cup, so compare cup letters only. Re-run 2026-12-10 on the 1,572-name GF roster: FreeOnes 404 on nearly every name through `fetch-resumable.mjs` (slug form unchanged) — route regressed, re-check before depending; Babepedia 1,572/1,572 ok, 1,473 parsed.

## Rate limits — 2026-12-02

- FreeOnes: 96 of 1,573 failed with 429 at concurrency 4, 100 ms delay.
- Babepedia: 119 of 1,573 failed at concurrency 2, 300 ms; a retry at the same rate fetched 0 of 119. Concurrency 1, 1.5 s delay and a shared backoff did the 1,098 remaining rows with 0 failures.
- A plain GET of an unrelated site's page can return an analytics script as the first text; slice around the field names instead of reading the head.

Shell and Bun path pitfalls live in `shell-gotchas`.
