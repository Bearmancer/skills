---
name: catalog-search
description: "Find catalog works, series, studios or performers (AVBASE, JAVBus, FANZA, IAFD, FreeOnes, Babepedia, StashDB) by style, trope, tag intersection or roster rule; look up one performer's facts and split a filmography by studio, genre tag or scene type."
---

# catalog-search

Style is a region in facet space, not a tag. Search the traces a style leaves. Walk strong edges. Prove the query on seeds it was not given.

## Method

1. **Deanchor first** — seeds are evidence of intent, not templates. List 5–10 seeds. Mark each facet **necessary** (survives a change of cast, year, title, language) or **incidental** (wording, cast, era, format, one maker's house style); query only the necessary. A query naming a seed's title or code is a precision lookup only.
2. **Resolve the layers** — maker, then label, then series, then tag. A code numbers release order across all genres: it tells you the era, not the category. A maker page lists other labels' pickups, so filter to the label. Confirm every layer on a work page before you trust a list.
3. **Search the rarest clause** — a trope is setting + surprise + reluctance + pacing. Tags only carry the setting. Query the rarest clause plus the setting and read the rest off the title and blurb; adding common clauses kills recall. Unknown vocabulary comes from the seeds: tokenize 100 titles from the region, keep modifiers present in ≥60%, mine review adjectives, translate the clause list into the catalog's own language. A clause family scoring zero in title text must be hunted in genre-tagged or scene-level sources. Treat that switch as inference until a genre-tagged source confirms it (measured example in `references/playbook.md`). The reverse route: when a request names facets rather than a trope (lesbian, mature, glasses, a studio), intersect them in tag space first. The combination URL of each genre-tagged site is in `references/sources.md`. `references/javbus-genres.tsv` is the JAVBus registry. Read genre labels in the catalog's own language: a UI translation hid an NTR genre from a full-index read. A facet with no tag in that taxonomy (a direction such as reverse NTR) exists there only as title or blurb vocabulary: query it as text and intersect by hand. A missing tag is a fact about the taxonomy, not evidence that the works are absent.
4. **Match and calibrate** — a match needs at least two necessary facets and zero negatives. Negatives always include repackaging: compilations, best-of, long-runtime boxes, VR. Hold out two seeds: the query must retrieve them unnamed, plus at least one series and several one-offs. All hits from one maker means too narrow. Setting-only hits mean too broad. Sample and rate 20 new results. Keep a negative-control series that matches setting but not the arc. A scene-level match drawn from one credit database is a **candidate**, never "found", until a release-date source (a studio page or release index) covering the last 6 months has been checked: credit databases lag, and a recent release missing from them looks like no match.
5. **Crawl, then save a card** — walk work, then series, then label, then maker, then personnel, one hop at a time. Take strong edges (series, label, personnel) before weak ones (tags, co-cast). A series with one entry is a one-off: keep the title pattern, not the series. End with a style card so the search repeats: intent, necessary, optional and negative facets, vocabulary (canonical, synonyms, translations), edges, sources with query syntax, precision, recall and discovery queries, exemplars, held-out seeds and the calibration date. To rank titles from a roster by quality (1970s), follow `references/quality-ranking.md` instead of rederiving the signals.

## Sources and routes

Pick routes before fetching. `references/sources.md`: per-site routes, slug forms, tag ids, the facet-availability table and measured rate limits. `references/playbook.md`: source stack by question type (scene-level, freshness, filmography, aliases, body facts, clause hunting), tag combination, performer facts and splits, clause baselines, the count spread, conflict discipline, session gotchas and worked examples. `references/javbus-genres.tsv` is the complete JAVBus genre registry: grep it, do not read it whole.

Those files record measured results: re-measure rather than edit a figure by hand, and rely on none without a fresh measurement. Each fact lives in one file beside its measurement: method here, per-site routes, walls and figures in `sources.md`, session numbers and gotchas in `playbook.md`.

## Fetching

- One-off pages (about 20 or fewer, and never a performer roster): fetch MCPs, chosen and driven per the `web-mcp-routing` skill. This skill's owner order (2026-12-09) overrides the `web-mcp-routing` ladder: **tavily, then exa, then firecrawl, then apify** (tinyfish connected separately, used for search plus one IAFD extract). `references/sources.md` records which route worked on which site.
- Performer rosters (FreeOnes and Babepedia bios): `scripts/fetch-resumable.mjs <freeones|babepedia> <roster.json> <outdir>`. Concurrency 1 at 1.5 s by default (env-overridable), with a shared 429 backoff and a resumable merge. A new site is one new `SITES` entry in the script plus a `cups.mjs` change before its data reaches the report.
- Shared file contract; change `fetch-resumable.mjs` and `cups.mjs` together: the roster is an array of `{ name }`, the fetcher writes `<outdir>/<site>.json` rows with `name` and `ok`, and `cups.mjs` throws if a row lacks either key. `cups.mjs` reads only `freeones.json` and `babepedia.json`.
- One writer per output file (the fetcher merges into the existing file, and two sessions once wrote different shapes to one). Before you consume a result file, check its row count, schema keys and modified time. `cups.mjs` enforces the keys and prints both, and the mtime-versus-fetch check is part of `references/performer-filter.md`'s pipeline.

## Performer rules

Eliminating a work by who is in it is fail-open. Read `references/performer-filter.md` before you write any elimination logic or run its roster pipeline. Eliminate only on proof; unknown is HOLD; never infer from cup size, title or a generic tag. Cup and real-or-fake values come from `scripts/cups.mjs` over FreeOnes and Babepedia (`/babe/<Slug>`).

## Performer facts and splits

- **Performer facts.** For one performer's identity, debut, body facts and filmography, follow the stack rows in `references/playbook.md`. Write the result as an actress card: names and alias union, birthdate candidates, debut work and maker, body facts, credited-work count per source, maker share, genre split, yearly activity and conflicts. Every value carries its source and date; counts from different sites are never merged; conflicts are recorded, not averaged.
- **Splits.** Splits by studio, genre tag, scene type or year come from different sources with different coverage. A scene-level database gives makers and scenes. A credit-based filmography site gives genre counts and years. A talent page gives the credited total. Report each split with its source and date; never add or average across sites.

## Reporting

Report codes and series names, not titles alone. Say what was verified (work page opened, count read) and what was inferred. The material is staged commercial content: real non-consent is a crime, not a genre, and the search is for staged scenarios only.

`evals/evals.json` assertions restate rules here and in `references/performer-filter.md` (fail-open verdicts, concurrency 1, `/babe/<Slug>` URL form): update them when those rules change.
