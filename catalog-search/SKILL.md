---
name: catalog-search
description: "Use when finding works or series in a catalog of commercial releases (maker, label, series, tag fields; AVBASE, FANZA, IAFD) by a style or trope no tag names, or when building a studio roster, enriching performers with cup size or natural-versus-enhanced flags (FreeOnes, Babepedia, StashDB), or eliminating works by a performer rule."
---

# catalog-search

Style is a region in facet space, not a tag. Search the traces a style leaves, walk strong edges, prove the query on seeds it was not given. Worked sources and measured failures are in `references/`.

## 1. Deanchor first

Seeds are evidence of intent, not templates. Before querying, list 5 to 10 seeds and mark each facet:

- **Necessary:** survives a change of cast, year, title and language.
- **Incidental:** exact wording, cast, era, format, one maker's house style.

Query the necessary facets. A query that names a seed's title or code is a precision lookup only.

## 2. Resolve the layers

Maker, then label, then series, then tag. Codes number release order across all genres, so a code tells you the era, not the category. A maker page lists other labels' pickups; filter to the label. Confirm every layer on a work page before trusting a list.

## 3. Search the rarest clause

A trope is a sequence of clauses: setting, surprise, reluctance, pacing. Tags only carry the setting. Query the rarest clause plus the setting, then read the rest off the title and blurb. Adding common clauses kills recall.

Vocabulary you do not know comes from the seeds: tokenize 100 titles from the region and keep modifiers present in at least 60 percent; mine review adjectives. Translate the clause list into the catalog's own language before querying.

## 4. Match rule and calibration

- Match = at least two necessary facets and zero negatives. One facet is noise; all facets returns duplicates.
- Negatives always include repackaging: compilations, best-of, long-runtime boxes, VR.
- Hold out two seeds. The query must retrieve them unnamed, plus at least one series and several one-offs.
- All hits from one maker means too narrow. Setting-only hits means too broad. Pacing-only hits means one clause matched.
- Sample 20 new results and rate them before reporting.
- Keep negative controls: a series that matches setting but not the arc proves the query is not setting-only.

## 5. Crawl, then save a card

Walk work, series, label, maker, personnel, works, one hop at a time. Strong edges (series, label, personnel) before weak ones (tags, co-cast). A series with one entry is a one-off: keep the title pattern, not the series.

End with a style card so the search repeats instead of being re-derived: intent, necessary, optional, negative, vocabulary (canonical, synonyms, translations), strong and weak edges, sources with query syntax, precision/recall/discovery queries, exemplars, held-out seeds, calibration date.

## 6. Performer rules (eliminate a work by who is in it)

Read `references/performer-filter.md` before writing any elimination logic. The rule is fail-open: eliminate only on proof, unknown is HOLD, never infer from cup size, title or a generic tag. Compilations are separated first because scene reuse breaks any all-scenes rule. Cup and real-or-fake values come from `scripts/cups.mjs` over two fetched sources.

## 7. Fetching

- One-off pages (about 20 or fewer): fetch MCPs (`brightdata.web_fetch`, then zenrows, firecrawl, exa); they spend credits, and `references/sources.md` records which route worked on which site.
- Bulk (a roster, a series walk): `scripts/fetch-resumable.mjs <freeones|babepedia> <roster.json> <outdir>`. It runs concurrency 1 at 1.5 s, shares one backoff deadline across 429s, merges into the existing file keeping only ok rows (a rerun fetches only what is missing), saves every 10 rows, prints one line per row to stderr and lists failures by name at the end. A new site is one new entry in its `SITES` map, not a new script. Run it in the background and read its output file.
- One writer per output file. Before consuming a result file, check its row count, schema keys and modified time; `cups.mjs` does this for its inputs.

## 8. Reporting

Report codes and series names, not titles alone. Say what was verified (work page opened, count read) and what was inferred. The material is staged commercial content; real non-consent is a crime, not a genre, and the search is for staged scenarios only.
