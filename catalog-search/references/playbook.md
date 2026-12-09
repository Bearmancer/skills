# Retrieval playbook — source stack, dated numbers, session gotchas

Distilled from the 2026-12-09 session: one performer's full titled filmography plus a clause taxonomy for scene-type retrieval. This file owns every dated number and conflict from that session; per-site routes and walls live in `sources.md`. Routes change; re-verify a field before relying on it.

## Stack by question type

| Question                                                    | First source                                                                                                          | Then                                                      | Session evidence (Rena Fukiishi 吹石れな)                                                                                                                                                                                                                                                         |
| ----------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Scene-level retrieval ("the right scene at the right time") | Scenedex                                                                                                              | StashDB once keyed                                        | 633 cataloged works + 57 scenes; debut 2012-10-25 STD-003; maker split Madonna 6% / セレブの友 4% / KMP 4%; co-stars Kazama, Sasaki, Hatano                                                                                                                                                       |
| Freshness, upcoming dating                                  | AVBASE `works?q=`                                                                                                     | —                                                         | results included a 2027-01-08 dated work (`takara:MGHT-411`)                                                                                                                                                                                                                                      |
| Tagged browsable filmography                                | JAVSimilar                                                                                                            | JAVDatabase                                               | 712 videos with English tag facets and a Solo filter; 573 movies with codes + titles                                                                                                                                                                                                              |
| Alias union                                                 | JavCup + Boobpedia                                                                                                    | IAFD if reachable                                         | JavCup lists 10 names, Boobpedia 7; the union (11) is required before any all-works claim                                                                                                                                                                                                         |
| Body facts, real-or-fake                                    | Babepedia + Boobpedia for quick checks; the real-or-fake trust order is `performer-filter.md`'s (StashDB keyed first) | `scripts/cups.mjs` cross-checks FreeOnes + Babepedia only | Babepedia 30F (its stated conversions: UK 30E, EU 65F, AU 8F, JP 65F), Real/Natural; Boobpedia JP G metric, 90-58-86; JavCup Gカップ — the JP letter differs by source (F vs G): recorded, not averaged. Height 165 cm (Boobpedia, JavCup, JAVSimilar, Scenedex) vs 155 cm (CodeWiki, unreliable) |
| Single-work official tags and samples                       | NUKIPICK                                                                                                              | FANZA                                                     | work page carries the official sample player and rating (KSBJ-419: 5.00/5, 6 votes)                                                                                                                                                                                                               |
| Clause hunting                                              | genre-tagged or scene-level DB for retrieval                                                                          | AVBASE name-scoped `q=` verifies vocabulary with counts   | baselines below                                                                                                                                                                                                                                                                                   |

## Clause baselines

AVBASE `works?q=吹石れな <term>`, 2026-12-09: オイル 15 · エステ 25 · ビキニ 2 · 知らず 1 · 気づか 1 · 睡姦 0 · 泥酔 0 · 催眠 0 · 目隠し 0.

Reading: title/blurb search carries settings and occasional unwitting-turn phrases, while 睡姦/泥酔/催眠/目隠し scored zero. Inference (not measurement): if those scenes exist, their tags must live in genre tags — genre-tagged sources were unprobed this session. For retrieval, query a genre-tagged or scene-level source first; use AVBASE `q=` afterwards to verify the vocabulary with counts.

## Count spread is provenance, not truth

AVBASE 880 (search spans title + blurb + cast, so it overcounts a cast-only filmography; no cast-confirmation pass was run) · JAVSimilar 712 · Scenedex 633 (cataloged) · JAVDatabase 573 · JAV Cafe 440 · JavCup 327 (incl. uncensored) · CodeWiki 178 (unreliable). Never merge the numbers; carry source and date with each.

## Conflicts: record, never average

Birthdate 1980-06-07 (Boobpedia, JavCup, JAVSimilar) vs 1980-07-07 (Scenedex). Height 165 cm (Boobpedia, JavCup, JAVSimilar, Scenedex) vs 155 cm (CodeWiki, unreliable). Record both with sources; a later measurement, not an average, resolves them.

## Session gotchas (2026-12-09)

- Tavily multi-URL extract returns ONE concatenated string, not per-URL results — one URL per call.
- Parsing a rendered list page: split entries on id-line anchors first (for AVBASE, a line matching `/^[a-z]+:[A-Z]{2,6}-\d{2,5}$/m`), then extract fields inside each chunk. Bounded lazy regexes run over concatenated entries silently mispair fields — measured: a 10-page pull produced 247 rows / 175 unique ids with maker–title pairs crossed between entries; the same parse on single-page chunks is clean.
- Per-site walls on this date (IAFD, StashDB, JAVDB, JAVBus, TMDB, and the minnano-av actress page) are recorded in `sources.md`'s blocked-or-partial table.

## Worked example (2026-12-09)

- **Intent**: full titled filmography for one performer, plus a clause taxonomy so scene types (blindfolded, oiled, bikini-from-behind, unwitting) are retrievable — "massage" alone was the insufficient seed.
- **Verified**: AVBASE counts and per-page work entries read; JAVDatabase's 573 read off the idol page (tavily advanced); JAVSimilar's 712 read off the actress page (exa fetch); JAV Cafe's 440 read off the actor page (tavily advanced); JavCup's 327 and its alias list read from exa search content; CodeWiki's page read (and classified unreliable); Boobpedia and Babepedia bio rows read; Scenedex performer page read; clause counts read off AVBASE search pages.
- **Inferred**: alias-union completeness (union of listed names — JavCup's reached us via search content, not a page fetch; no external check); clause-family coverage (title/blurb nulls do not prove the scenes absent — genre-tagged sources unprobed this session).
- **Calibration**: held-out seed retrieval was not run; no style card saved yet.
