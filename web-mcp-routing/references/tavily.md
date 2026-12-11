# Tavily

Read 2026-12-11 (5 tools); live names matched on 2026-12-12. The tool descriptions state no billing.

**Use for:** search with source links, text of known URLs, a URL map of a site, content crawl of a section, and a written multi-source research response.

**Start with:** `search` for current facts; `extract` for known URLs; `map` before `crawl`; `research` only for a synthesized answer.

**Skip when:** the page is free through `tinyfish/fetch_content`; the page carries a hard wall (advanced extraction was defeated in measured runs); you need strict per-URL results from a multi-URL extract.

## Limits that decide

- Search `max_results` 5-20, default 5 (a floor of 5); depth `basic`, `advanced`, `fast` or `ultra-fast`; `country` takes a full country name and works only with the `general` topic.
- Map and crawl default to depth 1, breadth 20, `limit` 50: shallow unless raised.
- Research: 20 requests per minute.

## Gotchas

- Multi-URL `extract` returns one concatenated string, not per-URL results. Use one URL per call.
- `map` returns URLs; `crawl` returns content. Wrong choice wastes a run.
- `select_paths` and `select_domains` are regular expressions.
- Use `advanced` extraction for protected sites, tables and embedded content: more latency, more retrieved.
- A `query` on `extract` reranks chunks; it does not change which URLs are fetched.
- `include_raw_content` attaches parsed HTML, which can be large.
- `exact_match` works only from quoted phrases in the query.
- Honors `include_domains` and `exclude_domains` server-side, unlike Exa: prefer it when strict scoping matters.
- Extract of a JS-only page returns a shell; extract of an old table-layout page can return only navigation. Escalate to a render route.
