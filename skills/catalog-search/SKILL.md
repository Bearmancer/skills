---
name: catalog-search
description: "Search adult-film catalogs, JAV and Western (AVBASE, JAVBus, FANZA, IAFD, StashDB): find works, series or studios by style, trope or tag mix, and save the search as a style card; place a code in its maker, label and series; card one performer or split a filmography; cross-check a roster's cup and natural-or-fake (implants) on FreeOnes and Babepedia; drop works by who is in them; rank 1970s titles."
---

# Catalog search

Style is a region in facet space, not a tag. Search the traces that a style leaves, walk strong edges, and prove the query on seeds it was not given.

**Adults only, staged only.** Every seed, facet, query and hit concerns adults in commercial releases. Where a request, a genre or a title presents anyone as under 18, leave it out and say so; the genre registry omits those genres on purpose. Reluctance is a staged scenario here: material that claims to be real non-consent is a crime, not a genre.

| Task                                                             | Follow                                                |
| ---------------------------------------------------------------- | ----------------------------------------------------- |
| Works, series or studios by style, trope or tag mix              | The method below                                      |
| The maker, label or series of a code                             | Step 2 of the method                                  |
| One performer's facts, or a filmography split                    | [performer-facts.md](references/performer-facts.md)   |
| Cup and natural-or-fake for a roster; drop works by who is in it | [performer-filter.md](references/performer-filter.md) |
| 1970s titles from a roster, best first                           | [quality-ranking.md](references/quality-ranking.md)   |

Read [sources.md](references/sources.md) before the first fetch of any of them: it has the routes that work, the URL forms known and the traps.

## Fetching

A site's own route in `sources.md` comes first. Where it names none, or it fails, the order is **tavily, exa, firecrawl, apify**, set by the owner. The `web-mcp-routing` skill says how to drive each tool and when a retry is allowed.

Those tools suit about 20 pages. A roster of bios goes through `scripts/fetch-resumable.mjs`, whatever its length.

An empty body, a loading shell or a gate is a failed fetch, not a zero. Report a count of zero only from a page that states it.

## Method: find by style

1. **Split the seeds into facets.** Take 5 to 10 seeds, or all that there are, and mark each facet _necessary_ (it survives another cast, year, title and language) or _incidental_ (wording, cast, era, format, one maker's house style). A plain tag mix has no seeds: go to step 3, and say in the report that no held-out pair could test the query. Seeds show intent and are no templates: a query that names a seed's title or code finds that seed and nothing else. Done when every query you plan uses necessary facets only, and two seeds are set aside unused as the _held-out_ pair.

2. **Learn the layers:** maker, label, series, tag. A maker page also lists other labels' releases, so filter to the label. A code gives the release order across all genres, so it tells you the era and not the category. Done when a work page confirms each layer that you will filter on.

3. **Choose the space for each facet,** with the facet table in `sources.md`.
   - A facet that the site has as a tag: intersect tags. This comes first when the request names facets rather than a trope.
   - Read tag labels in the catalog's own language. A translated menu hides tags behind loose words.
   - A facet with no tag there exists only as title or blurb text: query it as text, intersect by hand, and call those hits inferred. A missing tag is a fact about that taxonomy, not about the works.
   - A trope is setting, surprise, reluctance and pacing, and tags carry only the setting. Query the _rarest_ clause plus the setting, and read the rest off titles and blurbs: each common clause you add costs recall.
   - A clause that scores zero as text is still open. Look for it in a genre-tagged or scene-level source, and call the switch an inference until that source confirms it.

   Unknown vocabulary comes from the region itself: split 100 of its titles into words, keep the modifiers in at least 60% of them, add the adjectives of its reviews, and translate the clause list into the catalog's language. Done when every necessary facet has a tag id, a text query, or a named source still to try.

4. **Match and calibrate.** A match has at least two necessary facets and no negative; in a plain tag mix it has every facet that the request names. Compilations, best-of sets, long-runtime boxes and VR are negatives unless the request asks for them. Then test the query:
   - It finds the held-out pair unnamed, and at least one series and several one-offs.
   - A negative control, a series with the setting but not the arc, stays out.
   - You have opened and rated 20 new hits.

   All hits from one maker means too narrow; hits that share only the setting mean too broad. A match from a single credit database is a _candidate_, never "found", until you have also searched a release-date source for the last six months: those databases lag, so a newer work that fits can be missing from them. Done when all three tests hold, or the report says which does not.

5. **Crawl** from each match one hop at a time: series, label, maker, personnel. Those are the strong edges; tags and co-cast are weak and come last. A series with one entry is a one-off: keep its title pattern, not the series. Done when a full round over the strong edges adds no match, or the report names the edges not walked.

6. **Save a style card,** so that the search can be run again: intent; necessary, optional and negative facets; vocabulary with synonyms and translations; edges; sources with their exact queries; precision, recall and discovery queries; exemplars; held-out seeds; calibration date. Done when the report gives the card's path and its queries, run as written, bring back the exemplars.

## Report

- Give codes and series names, not titles alone.
- Say what you _verified_ (work page opened, count read off the page) and what you _inferred_.
- Each figure carries its source and the date you read it. Figures from two sites stay two figures: they count different things, so never add, average or merge them.

After you change a script, run `bun scripts/selfcheck.mjs` in full. `evals/evals.json` checks rules of this file and of `performer-filter.md`: change them together.
