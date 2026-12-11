# ScrapeGraph

Read 2026-12-11 from the hosted v2 server (20 tools). **This host runs the stdio server instead**, with different tool names, so match by job.

| Job                          | Hosted v2                                 | Stdio server (this host, checked 2026-12-12)          |
| ---------------------------- | ----------------------------------------- | ----------------------------------------------------- |
| Read one page as markdown    | `scrape`                                  | `markdownify`, `scrape`                               |
| Extract fields from one page | `extract`                                 | `smartscraper`                                        |
| Search then extract          | `search`                                  | `searchscraper`                                       |
| Crawl a site                 | `crawl_start`, `crawl_get`, `crawl_pages` | `smartcrawler_initiate`, `smartcrawler_fetch_results` |
| Site URL list                | none                                      | `sitemap`                                             |
| Browse with an agent         | none                                      | `agentic_scrapper`                                    |
| Monitors, credits, history   | `monitor_*`, `credits`, `history_*`       | not present                                           |

Do not assume a hosted-v2 name exists here. Confirm with `ToolSearch` before the first call. Pricing below is hosted v2's (official page read 2026-12-11); the stdio server's account may differ.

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
- The legacy package names (`smartscraper`, `searchscraper`, `markdownify`) are the stdio server's, not the hosted server's. A route written against the hosted names breaks on the stdio server and the reverse.
