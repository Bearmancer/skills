# ScrapeGraph

Hosted v2 server (`https://sgai-mcp-main.onrender.com/mcp`), launched on this host as `rotate.py --service scrapegraph --client <claude|opencode> --follow --run uv run --no-project <mcp-key-rotation dir>/rotation/launchers/scrapegraph_hosted.py`. The launcher (stdlib only) runs `npx -y mcp-remote@0.17.2 https://sgai-mcp-main.onrender.com/mcp --transport http-only --header X-API-Key:${SGAI_API_KEY}` with the `${SGAI_API_KEY}` placeholder built inside the script: the host gate bans `${}` in client configs and Claude Code expands `${VAR}` in args itself, so the config cannot carry it. `mcp-remote` expands the placeholder from the environment variable `rotate.py` sets, so the key never reaches argv, a config or a log. The PyPI `scrapegraph-mcp` 1.0.1 calls the dead v1 host (TLS fails) and the local v2 build cannot read the key from the environment, so neither is used.

Tools: `scrape`, `extract`, `search`, `crawl_start`, `crawl_get`, `crawl_pages`, `crawl_stop`, `crawl_resume`, `crawl_delete`, `credits`, `history_list`, `history_get`, `monitor_create`, `monitor_list`, `monitor_get`, `monitor_update`, `monitor_delete`, `monitor_pause`, `monitor_resume`, `monitor_activity`. There is no `sitemap`, `markdownify`, `smartscraper` or `agentic_scrapper`.

| Job                          | Tool                                      |
| ---------------------------- | ----------------------------------------- |
| Read one page as markdown    | `scrape`                                  |
| Extract fields from one page | `extract`                                 |
| Search then extract          | `search`                                  |
| Crawl a site                 | `crawl_start`, `crawl_get`, `crawl_pages` |
| Monitors, credits, history   | `monitor_*`, `credits`, `history_*`       |

Confirm a tool with `ToolSearch` before the first call. Pricing below is the official page read 2026-12-11.

**Use for:** one-page read, AI field extraction, search-and-extract in one call, an asynchronous crawl, scheduled page monitors.

**Start with:** read the page first, extract only when the answer is fields; `search` only when the URL is unknown.

**Skip when:** the URL is known and a read answers (not search); a one-time read (not a monitor); one page (not a crawl).

## Limits that decide

- One synchronous call runs up to 60 s; long work is a crawl or monitor.
- Search returns 3 results by default, maximum 20.
- Crawl defaults: depth 2, 50 pages (maximum 1,000).

## Cost (hosted v2, credits)

Scrape as markdown 1; screenshot 2; branding analysis 25. Extract 5. Search 2 per result, 5 per result with a prompt. Crawl 2 startup plus per-page scrape. Monitor 5 more on each detected change. Stealth adds 4, JS plus stealth 5, auto up to 9. Failed requests are not charged.

## Gotchas

- Branding costs 25 credits: ask for it deliberately.
- JSON format on a scrape needs a prompt; a schema alone is not enough. `extract` takes exactly one of `url`, `html` or `markdown`, and a prompt.
- A crawl is not one call: keep the id, poll, then page the results. `crawl_delete` is permanent.
- A monitor keeps running and bills on every detected change.
- A missing API key or expired OAuth token fails every tool; a credits call is the connection check where it exists.
- The legacy package names (`smartscraper`, `searchscraper`, `markdownify`, `sitemap`) do not exist on this server: a route written against them fails.
