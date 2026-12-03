# Sources: what each exposes and what failed

Measured on 2026-12-02. Re-verify before relying on a field.

## AVBASE (avbase.net)

- Best structure: maker page, label, series page (volumes in release order with dates), work page (tags, cast, description).
- Title and blurb search: `https://www.avbase.net/works?q=<urlencoded>`; the page states the result count. Exact phrases work (`最初は抵抗` 9 works, `最初は嫌がる` 1 work).
- Tags stop at the setting (`エステ・マッサージ`, `マッサージ・リフレ`). No tags for reluctance, surprise or pacing. No 豊胸 tag (404).
- Work id form: `<maker-prefix>:<CODE>`, for example `peachdp:PTS-499`, `gos:GS-1877`, `faleno:FTK-012`. A bare code also resolves (`NASK-476`).
- Static fetch is enough; `js_render: false` worked.

## Other catalogs

Rows below AVBASE, IAFD, FreeOnes and Babepedia are carried from earlier notes and unverified this session; re-check before relying on them.

| Source              | Use                                                                                                      | Limit                                                          |
| ------------------- | -------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------- |
| minnano-av          | maker and series pages with full runs and counts                                                         | no style tags                                                  |
| JAV-A               | series page states "N works", numbered run                                                               | search by site only                                            |
| FANZA               | official store, maker then genre filter; content id `h_021pts` + 5 digits (`PTS-499` is `h_021pts00499`) | genre filter keeps esthetic and massage separate; combine both |
| MissAV, JavTrailers | English titles, label pages                                                                              | no series grouping; verify any hit back on AVBASE by code      |
| javinfo.dev         | cast, cup filter                                                                                         | no natural-versus-enhanced flag                                |
| Boobpedia           | performer cup type                                                                                       | no scene data                                                  |
| IAFD                | cast, scene breakdown tables, studio rosters                                                             | no natural-versus-enhanced field, only measurements            |

## Performer attribute sources

| Source       | Gives                                                                                                    | Notes                                                                                                                                                                                                                                                             |
| ------------ | -------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| StashDB      | `breast_type`, `cup_size`, `band_size` per performer                                                     | needs an invite and an API key; see `performer-filter.md`                                                                                                                                                                                                         |
| FreeOnes bio | `Boobs fake` or `natural`, `Bust`, `Cup`, `Bra`, `Butt` as text                                          | `https://www.freeones.com/<Slug>/bio`; slug is `First_Last` with every letter after the first lowercased (`A.j._Applegate`); some slugs 404                                                                                                                       |
| Babepedia    | `Boobs: Real` / `Natural` / `Fake` (an `Enhanced` label is parsed but not yet seen), `Bra/cup size: 34C` | `https://www.babepedia.com/babe/<Slug>`; the bare `/<Slug>` 404s. Slug keeps case (`A.J._Applegate`). A 404 means no page under that slug, not that the performer has no page; `sitemapmain.xml` to `sitemapmain5.xml` list 250,000 `/babe/` URLs for slug lookup |

Measured on 1,573 roster names: FreeOnes returned a page for nearly all but only 1,273 of the first 1,477 carried a `Boobs` line; Babepedia returned 1,572 rows with 1,473 carrying one. A value can be a bare cup (`B`, `DD`) rather than band plus cup, so compare cup letters only.

## Rate limits

- FreeOnes: 96 of 1,573 failed with 429 at concurrency 4, 100 ms delay.
- Babepedia: 119 of 1,573 failed at concurrency 2, 300 ms; a retry at the same rate fetched 0 of 119. Concurrency 1, 1.5 s delay and a shared backoff did the 1,098 remaining rows with 0 failures.
- A plain GET of an unrelated site's page can return an analytics script as the first text; slice around the field names instead of reading the head.

Shell and Bun path pitfalls live in `shell-gotchas`.
