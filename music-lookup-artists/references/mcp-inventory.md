# MCP route inventory

Every connected web-capable MCP with its fetch/scrape tools, grouped by route tier. The tally gate (`failures.md`) counts a route family as tried when one representative tool of that family ran against the site. Re-verify live before declaring any tally complete: `search({ namespace: "<server>" })` in Code Mode — tool names drift, counts are volatile, never cite them.

## Tier order (owner rulings 2026-12-05 — patch this table, not the ladder prose)

- **T0 fetch**: plain fetch (`fetch.fetch`), tinyfish `fetch_content` (free)
- **T1 search**: tavily `search`, tinyfish `search`, exa `web_search_exa`, brightdata `search_engine`, scrapegraph `search`, firecrawl `search` (credits)
- **T2 extract**: tavily `extract`, zenrows `extract` (domain-gated), exa `web_fetch_exa`, brightdata `web_fetch`
- **T3 render-scrape**: zenrows `scrape` (+ `batch_*`, `crawl_*`), scrapegraph `scrape` / `crawl_*`, brightdata `scrape_batch` / `run_scraper`, apify `call-actor` (e.g. rag-web-browser), **firecrawl_scrape — last of the automated routes**
- **T4 browser automation — absolute last** (only after Firecrawl, only when FC is blocked): browse `*` (the user's real browser), zenrows `browser_*`, brightdata `scraping_browser_*`, tinyfish `run_web_automation` / `create_browser_session`
- Non-web MCPs, never route targets: fibery, github, gh_grep, microsoft-learn, opencode

## Per-server capable tools

| Server      | Fetch           | Search                                              | Extract                                           | Render/scrape                                                  | Browser automation                                                                     |
| ----------- | --------------- | --------------------------------------------------- | ------------------------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| fetch       | `fetch.fetch`   | —                                                   | —                                                 | —                                                              | —                                                                                      |
| tinyfish    | `fetch_content` | `search`                                            | —                                                 | —                                                              | `run_web_automation`(+async), `create_browser_session`                                 |
| exa         | `web_fetch_exa` | `web_search_exa`                                    | —                                                 | —                                                              | — (`agent_run` = multi-step research)                                                  |
| tavily      | —               | `tavily_search`                                     | `tavily_extract`                                  | `tavily_crawl`, `tavily_map`                                   | —                                                                                      |
| zenrows     | —               | —                                                   | `extract` (domain-gated)                          | `scrape`, `batch_*`, `crawl_*`                                 | `browser_*` family                                                                     |
| brightdata  | `web_fetch`     | `search_engine`(+batch), `search_scrapers`          | —                                                 | `scrape_batch`, `run_scraper`(+progress/results)               | `scraping_browser_*` family                                                            |
| scrapegraph | —               | `search`                                            | `extract`                                         | `scrape`, `crawl_*`                                            | —                                                                                      |
| apify       | —               | `search-actors`                                     | `get-dataset-items`, `get-key-value-store-record` | `call-actor`, `send-server-actor-request`                      | —                                                                                      |
| firecrawl   | —               | `firecrawl_search`, developer/gov/research searches | —                                                 | `firecrawl_scrape`, `crawl`, `map`, `parse`, `interact`(+stop) | `interact` = mid-tier click/type automation                                            |
| browse      | —               | —                                                   | —                                                 | —                                                              | `navigate`/`snapshot`/`click`/`fill`/`type`/`press`/`wait_for`/`tabs`… — absolute last |

Provisional (needs measurement before tier promotion): scrapegraph crawl quality, brightdata scraper API fit for classical sites, apify actor fit. Family = one representative call; `browser_*` and `scraping_browser_*` count as the T4 family, not T3.
