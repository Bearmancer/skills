# Apify

Read 2026-12-11 (15 tools); this host's live list on 2026-12-12 has no `report-problem` and adds `fetch-actor-details-widget` and `search-actors-widget` (use the widgets only when the user asks to browse Actors). Pricing is per Actor.

**Two modes.** The web pair (`apify--web-search`, `apify--web-fetch`) needs no Actor and starts no run in your account: use it for a quick search or one page. Find and run an Actor (`search-actors`, `fetch-actor-details`, `call-actor`) when the job names a platform, needs a dataset, or is a long crawl.

**Start with:** the web pair for quick reads; `search-actors` for a named platform or data type; `fetch-actor-details` for the exact input schema before any run.

**Skip when:** you already have the URL (search returns no page body); a Server Actor's single-result endpoint would answer (`send-server-actor-request` returns it, no dataset).

## Limits that decide

- `call-actor` `waitSecs` 0-45, default 30: longer runs return non-terminal, so poll `get-actor-run`. `waitSecs` 0 is fire-and-forget.
- `search-actors` `limit` max 10; `offset` does nothing when keywords are set; rental and restricted Actors are excluded.
- Dataset page default 20 rows; over 262,144 bytes returns an error with a download link, not a partial page. A dotted field path through an array returns nothing.
- Web tool and Server Actor response bodies are cut at 262,144 bytes.

## Cost

The web pair is charged per event in a shared tenant. An Actor run bills at the Actor's own pricing: `fetch-actor-details` reports it. `maxItems` and `maxTotalChargeUsd` cap billing, not production, so bound the job through the Actor's own input too.

## Gotchas

- Web search and fetch are a pair, not substitutes. They send once, do not retry and do not follow redirects (a redirect shows as a location). `apify--web-fetch` runs no JavaScript unless `wait` is set.
- Actor names are exact `username/name`: search first, never build one from a description.
- `call-actor` needs an input object even when no field is required; read the schema first. An MCP-server Actor has no input schema: list and call its MCP tools instead (`fetch-actor-mcp-tool-list`, `call-actor-mcp-tool`).
- Dataset and key-value store are different outputs; a run can have both. `get-key-value-store-record` needs the exact key and cannot list keys.
- `abort-actor-run` does nothing to a run that already ended; graceful abort gives the Actor 30 s.
- `search-apify-docs` is documentation, not an Actor search.
- A problem report (where the tool exists) is public to Apify's team and confirms submission, not a fix. No credentials in it.
