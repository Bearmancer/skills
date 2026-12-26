# Firecrawl

Credits are the unit.

**Use for:** one-page scrape in many formats, ranked search, site map and bounded crawl, a live interact session, local document parse, a structured-JSON research agent, monitors, and separate indexes for code, US law and papers; people, company and job lookups; typed provider records (Alexandria).

**Skip when:** the page is free to read with the built-in `WebFetch` or `fetch/fetch`; one fact needs only a search.

## Limits that decide

- Search `limit` 1-100; include and exclude domains are mutually exclusive; the `gov` category cannot combine with others.
- `maxAge` 0 asks for a live fetch; a default scrape may serve recently indexed content.
- Agent: `maxCredits` default 2500; poll `agent_status` every 15-30 s; typical run 1-3 minutes.
- Interact code timeout 1-300 s; about 2 concurrent interact jobs per account, and an open session counts.
- Alexandria read: 1-10 calls. People and company enrich: at most 10 records per call.
- Credit history: last 90 days.

## Cost

Scrape, search, crawl and agent return `creditsUsed`. `scrapeOptions` on a search bills every result as a scrape. People, jobs and Alexandria reads bill per provider call; `alexandria_library_search` is free. Map, interact, parse and monitors state no price: the dashboard is the authority.

Hosted MCP calls draw a separate daily allowance and never move the key's team-credit counter; REST and CLI calls draw team credits. A refused 402 call is not billed.

## Gotchas

- Through the Hub the server is Firecrawl's hosted one: its tools need an `objective`, and it has no research agent (`agent`, `agent_status`).
- Search returns snippets, not bodies. Fetch the chosen URLs.
- `scrapeOptions` on search ignores `maxAge` and bills each result. Do not use it "to be thorough".
- Authenticated search always adds Alexandria matches; they describe capabilities and run nothing until `alexandria_library_read`.
- `map` lists URLs only. `crawl` returns content; set `includePaths`, `excludePaths`, depth and `limit` first.
- Actions on a scrape and anything in `interact` run on the live page: a submit is real. Stop every session.
- Hosted `parse` is two calls: send `filePath`, upload, then send `uploadRef`. A remote URL belongs in `scrape`.
- The agent returns a job id, never the result. A failed run can carry `partial`: best effort, never a finished answer.
- Zero data retention cannot combine with a `threadId`.
- Alexandria terms are accepted by an org admin in the dashboard; gated providers are skipped, not used. Read `exchange.skippedProviders`.
- Monitor: `goal` is required in the simple form; `queries` override `page`; no `timezone` means UTC; `skipped_overlap` is not "unchanged"; delete is permanent.
- Government index: a filter keeps only labeled pages and a hit may be a historical version. No hits does not prove no law exists.
- Paper tools are not the `research` search category. Metadata does not imply full text.
- People search finds unknown entities and refuses a named one; rows carry no emails or phones. Enrich with `domain_match` false is unconfirmed.
- A job is `open` only when board-confirmed.
- A cold scrape can return an empty shell once: retry once. Search results can carry `srsltid` tracking parameters: strip them before citing.
- `credit_usage` cannot attribute credits to a job or URL.
