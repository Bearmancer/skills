# ZenRows

Read 2026-12-11 (63 tools); live names matched on 2026-12-12. Credits are the unit; `account_usage` is free.

**Use for:** a single-page fetch that renders and passes light bot protection (`scrape`), AI field extraction (`extract`), asynchronous batches of many URLs, site crawl, and a stateful hosted browser.

**Start with:** `scrape` for a page, `extract` for fields, `batch_create` for a long URL list, `crawl_create` when the URL list itself is unknown, `browser_navigate` only when the page needs interaction.

**Skip when:** a handful of pages (one `scrape` each beats a batch); `scrape` or `extract` already returns the data (no browser).

## Limits that decide

- Active batch and crawl jobs: 3 per account by default, shared.
- Batch: up to 100,000 tasks per call; results kept 14 days; result URLs expire in 2 hours; partial reruns work for 10 days.
- Crawl: `max_items` and `max_pages` default 100; each fetched page bills as one scrape; no `depth` means no depth limit.
- `wait` max 30,000 ms; `browser_batch` 1-50 actions.

## Cost

Basic request 1 credit, JS rendering 5, premium proxy 10, both 25. Automatic mode bills the configuration that succeeded; forcing `js_render` or `premium_proxy` bills every request at that rate. A failed batch task is not billed, except target 404 and 410. Site-tailored `extract` in auto mode is currently free. A browser session holds one concurrency slot until closed.

## Gotchas

- Do not force `js_render` or `premium_proxy` by habit: when the plan lacks them a forced setting answers `REQS004` on any domain (a plan limit, not a dead site). A download over about 5 MB answers 413. `batch_content` stops near 100k characters with no offset: read the result URLs instead. `wait` and `wait_for` need `js_render`; `proxy_country` with forced `js_render` needs `premium_proxy`.
- `scrape` ignores `response_type` when `autoparse`, `css_extractor`, `outputs` or a screenshot parameter is set. Pick one output shape.
- `extract`: `empty: true` means no field had a value; `noDataExtracted: true` means the page had nothing to extract, is not charged and returns the same on retry. `REQS007` with `domain_not_prepared` needs `prepare_domain` then retry; `page_not_recognised` means another page type or `css`.
- `batch_create` (many URLs in the cloud) and `browser_batch` (a list of actions in one session) are different things.
- Crawl patterns are substrings, not regular expressions. The start page is billed but never a result. `crawl_content` needs `output_format` set at creation. After `crawl_stop`, in-flight pages can still add results for 10 minutes.
- A sparse `batch_results` filter can return fewer rows than `limit` with `next_cursor` set: keep paging.
- Close every browser session; abandoned ones block later work. `browser_type` appends, `browser_fill` replaces. `browser_wait_for_navigation` misses an already finished navigation and fires on no SPA update. `browser_evaluate` can change cookies and storage.
- AUTH006 is a concurrency limit, not credits: serialize calls. HTTP 402 AUTH012 on the browser lane is a plan limit. Check `account_usage` before a large job.
