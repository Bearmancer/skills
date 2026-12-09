---
name: catalog-search
<<<<<<< HEAD
description: "Find catalog works, series, studios or performers (AVBASE, FANZA, IAFD, FreeOnes, Babepedia, StashDB) by style, trope or roster rule."
=======
description: "Use when finding works or series in a catalog of commercial releases (AVBASE, FANZA, IAFD, Scenedex) by a style or trope no tag names, hunting scene-level clauses (blindfolded, oiled, unwitting, from behind), resolving a JAV performer's full filmography or alias union, enriching performers with cup size and natural-or-fake body facts (FreeOnes, Babepedia, StashDB, Boobpedia), building a studio roster, picking the right source site for any adult-catalog data question, or eliminating works by a performer rule."
>>>>>>> cb59579 (docs(catalog-search): add retrieval playbook; split sources by concern)
---

# catalog-search

Style is a region in facet space, not a tag. Search the traces a style leaves, walk strong edges, prove the query on seeds it was not given.

## Method

1. **Deanchor first** — seeds are evidence of intent, not templates. List 5–10 seeds; mark each facet **necessary** (survives a change of cast, year, title, language) or **incidental** (wording, cast, era, format, one maker's house style). Query only the necessary. A query naming a seed's title or code is a precision lookup only.
2. **Resolve the layers** — maker, then label, then series, then tag. A code numbers release order across all genres: it tells you the era, not the category. A maker page lists other labels' pickups; filter to the label. Confirm every layer on a work page before trusting a list.
3. **Search the rarest clause** — a trope is setting + surprise + reluctance + pacing; tags only carry the setting. Query the rarest clause plus the setting, then read the rest off the title and blurb. Adding common clauses kills recall. Vocabulary you do not know comes from the seeds: tokenize 100 titles from the region, keep modifiers present in ≥60%, mine review adjectives, translate the clause list into the catalog's own language. A clause family scoring zero in title text must be hunted in genre-tagged or scene-level sources — treat that switch as inference until a genre-tagged source confirms it (measured example in `references/playbook.md`).
4. **Match and calibrate** — match = at least two necessary facets and zero negatives; negatives always include repackaging (compilations, best-of, long-runtime boxes, VR). Hold out two seeds — the query must retrieve them unnamed, plus at least one series and several one-offs. All hits from one maker = too narrow; setting-only hits = too broad. Sample and rate 20 new results; keep a negative-control series that matches setting but not the arc.
5. **Crawl, then save a card** — walk work → series → label → maker → personnel one hop at a time, strong edges (series, label, personnel) before weak ones (tags, co-cast). A series with one entry is a one-off: keep the title pattern, not the series. End with a style card so the search repeats: intent, necessary/optional/negative, vocabulary (canonical, synonyms, translations), edges, sources with query syntax, precision/recall/discovery queries, exemplars, held-out seeds, calibration date.

## Sources and routes

`references/sources.md` holds per-site routes, slug forms and measured rate limits. `references/playbook.md` holds the source stack by question type (scene-level, freshness, filmography, aliases, body facts, clause hunting), the clause baselines, the count spread, conflict discipline, session gotchas and a worked example. Pick routes there before fetching.

## Fetching

- One-off pages (about 20 or fewer, and never a performer roster): fetch MCPs — in this host the owner's 2026-12-09 instruction for this skill sets **tavily → exa → firecrawl → apify** (tinyfish connected separately — used for search plus one IAFD extract; other hosts record their own orders, e.g. music-lookup-artists) — one URL per call. They spend credits; `references/sources.md` records which route worked on which site.
- Performer rosters (FreeOnes/Babepedia bios): `scripts/fetch-resumable.mjs <freeones|babepedia> <roster.json> <outdir>` — concurrency 1 at 1.5 s by default (env-overridable), shared 429 backoff, resumable merge. A new site is one new `SITES` entry in the script plus a `cups.mjs` change before its data reaches the report.
- One writer per output file. Before consuming a result file, check its row count, schema keys and modified time; `cups.mjs` enforces the keys and prints both, and the mtime-vs-fetch check is part of `references/performer-filter.md`'s pipeline.

## Performer rules

Eliminating a work by who is in it is fail-open: read `references/performer-filter.md` before writing any elimination logic or running its roster pipeline — eliminate only on proof, unknown is HOLD, never infer from cup size, title or a generic tag. Cup and real-or-fake values come from `scripts/cups.mjs` over FreeOnes + Babepedia (`/babe/<Slug>`).

## Reporting

Report codes and series names, not titles alone. Say what was verified (work page opened, count read) and what was inferred. The material is staged commercial content; real non-consent is a crime, not a genre, and the search is for staged scenarios only.
