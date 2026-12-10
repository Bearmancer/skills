# Failure ledger: seed and format

Every delegation to Exa, Tavily or Firecrawl enumerates **all sources that have failed so far** and **the new ones to try**. This file is the static seed: routes measured dead on this project. Copy the relevant rows into every briefing, then append this lookup's own failures as they happen. The full briefing template is in `mcp-playbook.md`.

## Seed: measured dead routes

| Site                                                  | Route                                                                                     | Failure                                                                               | What to do instead                                                                                          |
| ----------------------------------------------------- | ----------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| musicbrainz.org                                       | `ws/2` search via a plain web-fetch tool                                                  | 503                                                                                   | Direct API fetch with pacing and 503 retry; else Firecrawl/Tavily on `musicbrainz.org/release/<mbid>`       |
| allmusic.com                                          | plain fetch                                                                               | 403 bot block                                                                         | Firecrawl scrape                                                                                            |
| prestomusic.com (formerly prestoclassical.co.uk)      | product page via plain fetch                                                              | 403 Cloudflare challenge                                                              | Read `Recorded:` lines from the search snippet; else Firecrawl scrape (proven)                              |
| europadisc.co.uk                                      | any fetch                                                                                 | Cloudflare challenge; retrying does not help                                          | Move to the next rank                                                                                       |
| jpc.de                                                | any fetch                                                                                 | 451                                                                                   | Move to the next rank                                                                                       |
| gramophone.co.uk                                      | any fetch                                                                                 | Cloudflare                                                                            | Move to the next rank                                                                                       |
| musicwebinternational.com                             | Tavily extract                                                                            | Returns navigation menus and sidebars only                                            | Built-in fetch in text mode, or Firecrawl scrape                                                            |
| orfeomusic.de                                         | cold scrape                                                                               | JS shell, zero catalogue links (same fetch empty once, full later)                    | Firecrawl scrape, retry once before calling it empty                                                        |
| worldcat.org                                          | any fetch                                                                                 | JS-rendered + sign-in wall                                                            | Leave OCLC blank; never guess                                                                               |
| coverartarchive.org                                   | `/release/<mbid>`                                                                         | 404 for many new releases                                                             | Next cover rank                                                                                             |
| discogs.com                                           | API search                                                                                | Needs `DISCOGS_TOKEN`, the one permitted credential (`SKILL.md`); anonymous gets 401  | Exa/Tavily scoped search + page scrape                                                                      |
| discogs.com                                           | release page via Tavily extract                                                           | basic depth: "Failed to fetch url"                                                    | zenrows `scrape` (proven), else Firecrawl scrape (last resort); Tavily `advanced` gets metadata only        |
| firecrawl                                             | any scrape while out of credits                                                           | "Insufficient credits" until the daily reset (~10:43Z)                                | Next render slot: zenrows `scrape`, then built-in fetch                                                     |
| Exa search                                            | `includeDomains` scope                                                                    | Returned out-of-scope and banned domains anyway                                       | Check every hit's domain client-side; discard banned hits unread                                            |
| Unscoped long search phrases                          | Exa/Tavily without include-domains                                                        | MapQuest / LinkedIn noise                                                             | Scope to the rank-1 site                                                                                    |
| lddb.com                                              | zenrows + tinyfish: Anubis bot wall; Exa: empty; Tavily: fetch error; plain fetch: robots | Unreachable as of 2026-12-05; Firecrawl untested (out of credits) — retry after reset |                                                                                                             |
| ml.naxos.jp                                           | Exa 403, tinyfish 403, plain fetch robots 403                                             | Needs a render route (untested)                                                       |                                                                                                             |
| tower.jp                                              | tinyfish 503, plain fetch 503                                                             | Move on                                                                               |                                                                                                             |
| hmv.co.jp product pages                               | Exa: CRAWL_EMPTY_CONTENT                                                                  | Tavily `extract` (Shift-JIS mojibake, readable)                                       |                                                                                                             |
| billboard-japan.com                                   | tinyfish: empty shell (362 chars)                                                         | zenrows `scrape`                                                                      |                                                                                                             |
| auctions.yahoo.co.jp, jp.mercari.com                  | tinyfish: page chrome only (JS listings)                                                  | Read counts from the meta description; marketplace witness only                       |                                                                                                             |
| diskunion.net, musicnews.lflc.jp via tinyfish at 30 s | timeout                                                                                   | Same call at 60 s succeeds                                                            |                                                                                                             |
| Exa search                                            | `site:` and brand queries                                                                 | Returned 0 rows four times in one lookup (2026-12-04)                                 | Record the zero with its routes in the ledger and take the next route; it is not proof the site has no rows |
| DuckDuckGo, Mojeek                                    | web search                                                                                | Blocked                                                                               | Move to the next rank; do not retry                                                                         |
| Bing                                                  | `site:` operator                                                                          | Ignored; results came from other sites                                                | Scope with `includeDomains` and check every hit's domain                                                    |

Banned domains (streaming + label sites) are not failures — they are never tried at all. List them separately in the briefing (`exclusions.md`).

## Dynamic ledger format

One line per failure, appended in order:

```
<site> via <tool + route>: <reason> (<date or "this run">)
```

Example mid-lookup ledger:

```
FAILED SO FAR (do not retry these routes):
- musicbrainz.org ws/2 search via built-in fetch: 503 (this run)
- discogs.com/release/21069511 via tavily extract: empty body (this run)
- europadisc.co.uk via firecrawl scrape: Cloudflare challenge (seed; retry does not help)
- jpc.de: 451 (seed)
- gramophone.co.uk: Cloudflare (seed)
```

Rules:

- The ledger only grows within a lookup. Carry it whole into every subsequent MCP call.
- A failed route is never re-delegated. The same URL through a different route is a new route, allowed once.
- When every rank is exhausted, report `<field>: not found` with the full ledger. Never guess.
- Escalation tally gate (owner 2026-12-05): Firecrawl, or declaring a site unreachable, requires a ledger line for every other fetch/scrape-capable MCP tool tried on that site first — one representative call per family per the inventory in `mcp-inventory.md` (re-verify live via `search({ namespace })`). Firecrawl is last of the automated routes; the browse extension is absolute last — only after Firecrawl, only when Firecrawl is blocked. There is no "unreachable" while a connected MCP route is untried; a blocked row names the routes that remain instead.
