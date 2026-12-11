# MCP playbook: music lookups

How this skill drives the search MCPs. Tool mechanics (what each server bills, caps and returns), the generic escalation ladder, the failure ledger and the briefing skeleton live in the `web-mcp-routing` skill. This file holds only what is specific to music sites and to this skill's owner rulings. Where the two differ, this file wins.

## Owner order for this skill (rulings 2026-12-05)

- **Known URL:** cheapest fetch first (`tinyfish` `fetch_content`, free, or a plain fetch), then Tavily extract, then ZenRows scrape. **Firecrawl scrape is the last of the automated routes**, tried only after every cheaper route has failed, each failed route appended to the ledger.
- **Tally gate.** Before the first Firecrawl call on a site, or before a site is marked unreachable, the ledger carries a tried-and-outcome line for one representative call of each other fetch- or scrape-capable family: tinyfish (search and `fetch_content`), Exa, Tavily (search and extract), ZenRows (scrape and browser), Bright Data (`web_fetch`, `scrape_batch`, scraping browser), ScrapeGraph, Apify, plain fetch. "Unreachable" does not exist while a connected family is untried; a blocked site's row names the routes that remain.
- **The browse extension (the user's real browser) is absolute last**, only after Firecrawl, and only in a window where Firecrawl is blocked.
- Non-web MCPs (Fibery, GitHub, gh_grep, microsoft-learn) are never route targets.

## What each is for, on music sites

- **Exa** finds the page when there is no URL: describe the release ("the Discogs release page for Mehta's Complete Warner Recordings", "a MusicWeb review with recording dates"). Scope to the rank-1 site and exclude the domains in `exclusions.md`; a Discogs-scoped search returned label and retailer hits, so discard banned hits unread.
- **Tavily** search: the answer is often already in the snippet (Presto `Recorded:` lines, MusicWeb `rec.` lines). Extract reads Naxos distributed-label catalogues cleanly. It fails on MusicWeb's table-layout pages (navigation only) and on Discogs release pages ("Failed to fetch url").
- **Firecrawl** `scrape` renders orfeomusic.de and gets past Presto product-page challenges and AllMusic's 403. `search` found the target Discogs release at position 1.

## Decision ladder

| Situation                           | Route                                                                                                |
| ----------------------------------- | ---------------------------------------------------------------------------------------------------- |
| MusicBrainz data                    | `toolbox audio lookup` (`sites.md`); if still blocked, Firecrawl or Tavily on the human release page |
| No URL yet                          | Exa or Tavily search, scoped to the rank-1 site, before any built-in search                          |
| Know the URL, static page           | The known-URL order above                                                                            |
| Discogs release page                | ZenRows scrape first (proven; plain fetch and Tavily extract measured dead); Firecrawl last          |
| Know the URL, JS-only or challenged | ZenRows scrape, then Firecrawl scrape last (retry once on a shell)                                   |
| Old table-layout page (MusicWeb)    | Built-in fetch text mode or Firecrawl; never Tavily extract                                          |
| MCP not connected or route failed   | Built-in web search or fetch as fallback; append the failure to the ledger                           |
| Every route blocked                 | Next rank; append to the ledger; never retry a failed route                                          |

## The delegation briefing (mandatory on every call)

Use the briefing skeleton from the `web-mcp-routing` skill (goal, known, failed so far, try next, stop) and add two music fields. `RELEASE:` carries whatever identifiers are known (artist, title, label, catalogue, barcode, MBID or Discogs id). `BANNED:` carries the streaming domains and banned label sites (`exclusions.md`). `FAILED SO FAR` starts from the relevant seed rows in `failures.md`. `HOST GUARDS:` (this host) reads: no grep; python only as `uv run <file.py>` with no flags; a written file runs in a later command, never the same one.

Worked example, date and venue after MusicBrainz and Discogs failed:

```
GOAL: recording date and venue of Beethoven Symphony No. 9 on the Mehta Complete Warner box
RELEASE: Mehta / Complete Warner Recordings / 21069511 (Discogs), barcode known
FAILED SO FAR (do not retry these routes):
- musicbrainz.org ws/2 via built-in fetch: 503 (this run)
- discogs.com/release/21069511 via tavily extract: empty body (this run)
- europadisc.co.uk: Cloudflare challenge, retry does not help (seed)
- jpc.de: 451 (seed); gramophone.co.uk: Cloudflare (seed)
BANNED: every domain in `exclusions.md` (streaming and label sites); this example bans warnerclassics.com.
TRY NEXT:
1. musicwebinternational.com: search "Mehta Warner box review", read rec. lines in snippets
2. prestomusic.com: product page snippet, Recorded: / Recording Venue: lines
3. warnerclassics.com is BANNED; use a retailer or review that names the label instead
STOP: date and venue for the Ninth from one source; return value + URL + verbatim quote.
```

## Ledger

The ledger rules (append each failure, pass the whole list, a new route family is allowed once, `<field>: not found` with the ledger when every rank is exhausted) are in the `web-mcp-routing` skill. Keep the ledger in the conversation as you go; `failures.md` is its seed.
