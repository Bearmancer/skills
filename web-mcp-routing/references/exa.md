# Exa

Read 2026-12-11 (3 tools); live names matched on 2026-12-12. Prices below came from Exa's published rates, not the tool descriptions.

**Use for:** semantic search where the ideal page is easier to describe than to keyword; batch fetch of known URLs as clean text; a resumable multi-step research and enrichment agent.

**Start with:** `web_search_exa` to find, `web_fetch_exa` to read known URLs, `agent_run` only for research that spans many searches.

**Skip when:** the job is a single lookup or known URL (no agent run); a hard wall blocks the page (fetch was defeated in measured runs); you need strict domain scoping.

## Limits that decide

- Search `numResults` 1-100, default 10, no pagination.
- Fetch: 1-100 URLs per call; `maxCharacters` default 3000 per page and it truncates.
- Agent: `query` or `runId`, never both; effort defaults to `low`; up to 5 data sources; `budget` applies only to `auto` and `ultra`; `maxDurationSeconds` is ultra-only.

## Cost (2026-12-11)

Search about $7 per 1,000 requests (`auto`), fetch $1 per 1,000 pages. Agent fixed efforts run $0.012 (minimal) to $1.00 (xhigh) per request; `auto` and `ultra` are metered with default caps of $5 and $20. Each data source bills its own rate. The agent result carries `usage` and `costDollars`.

## Gotchas

- Describe the page you want in plain language, not keywords. `category:people` and `category:company` are query prefixes.
- Domain scoping is not enforced server-side: check each hit's domain and discard banned hits unread. Use Tavily when scoping must hold.
- Search content is cached: counts and prices in a snippet can be stale. Re-fetch the live page before quoting a number.
- `web_fetch_exa` reads known URLs only; it cannot discover pages. Raise `maxCharacters` only when the answer is cut.
- `agent_run` returns a `runId`; resume with it. An interrupted call is not a cancellation: the run may still be active. `outputReady` is true only for a completed run. `previousRunId` must name a completed run.
- Grounding is per field. Do not present a consequential structured value without its citation.
