# Bright Data

Read 2026-12-11 (33 tools); live names matched on 2026-12-12. Billing is per record or run, stated per tool.

**Use for:** live fetch and search; ready-made scrapers for named sites that return structured records; pre-collected marketplace datasets filtered exactly; LinkedIn people and company search; a snapshot-ref scraping browser.

**Ask three questions:** must the data be current (else a marketplace dataset may hold it); does the page need a browser (scraping browser); is it a known site with a recipe (site scraper). Otherwise `web_fetch`.

**Start with:** `web_fetch` for one page, `scrape_batch` for two to five, `search_engine` for search, `search_scrapers` then `get_scraper_details` then `run_scraper` for a known site, `business_search` for LinkedIn, `scraping_browser_navigate` to click or type.

**Skip when:** the page is client-rendered and you used `web_fetch` or `scrape_batch` (no JavaScript runs: you get a shell); you want today's data from `query_dataset` (pre-collected by definition).

## Limits that decide

- `scrape_batch` 1-5 URLs; `search_engine_batch` 1-5 queries; page content cut at 40,000 characters, shared across a batch (continue a cut item with `web_fetch`).
- `query_dataset` returns at most 25 records, 5 filter calls per minute, filter depth 3; jobs take a minute to over an hour.
- `business_search` returns 1-10 records per call; `search_dataset` takes only the three LinkedIn dataset ids.
- Search time range on Bing: `day`, `week`, `year`, `any`.

## Cost

`run_scraper` bills every record. `query_dataset` bills every record. `business_search` bills every call. Catalog and control calls state no price. Fetch, search and browser lanes state none.

## Gotchas

- Collection method names must be exact, including names the catalog misspells. Run `list_dataset_fields` before any filter: an unknown field fails the query. Pass `fields` to `query_dataset`: records carry 100+ fields and each is billed.
- `scraper` runs return a `snapshot_id` while running: poll `get_scraper_progress`, then `get_scraper_results`. `collect_dataset` returns `pending` until done; results over 40,000 characters land in `records_file`.
- LinkedIn: `meta.matched` is a lower bound; `coverage_percent` under 100 is partial; empty `documents` means no stored match, not that the entity is absent; `full` records are large, keep `limit` at 5 or less.
- Browser: refs are snapshot-scoped, so take a new snapshot after any DOM change. A `filtered` snapshot omits page text: use `get_text`. `force: true` still clicks at the coordinates, so an overlay can take the click. The lane has one implicit session and no tab id. Avoid full-page HTML or screenshots.
- `ask_brightdata_assistant` threads only with the previous 24-character `dialog_id`. `chatgpt_ai_insights` is synthesis, not retrieval: fetch the pages first when grounding matters.
- A site can refuse the scraping browser outright (robots restrictions, KYC-gated): record it in the ledger and move to another family.
