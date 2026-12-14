# Failure triage and error signatures

Lessons measured in `research-rigorously` runs and archived findings (2026-12-02 to 2026-12-12), stripped of site names. Read it when a route fails, returns something thin, or you are about to call a page unreachable.

## Triage order

1. **Is the domain alive?** Before blaming a fetcher, resolve it over DNS-over-HTTPS (`dns.google/resolve`). In one audit, 9 of 14 "failed to get" results were dead or parked domains. Read the answer: NXDOMAIN is dead; NOERROR with zero A records is no site; a registrar placeholder with HTTP 200 is a parked page, not the target.
2. **What did the route say?** Classify by the table below before choosing the next route.
3. **Is the body the target?** A 200 is not success. Check length and that the text names the thing you asked for (see "False successes").
4. **Different route family, once.** Never repeat the failed route on the same page. Record each failure in the ledger (`briefing.md`).

## Classes and actions

| Class           | Signs                                                                                                    | Action                                                                                                                                           |
| --------------- | -------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `blocked`       | 403 or 503 from the page, a challenge page, an empty body, "failed to fetch url", `SOURCE_NOT_AVAILABLE` | Next route family, no retry. A 403 from a plain client is a transport block, not proof the URL is invalid or dead: use a reader or render route. |
| `rate_limit`    | 429, "rate limited", `AUTH006` (ZenRows concurrency)                                                     | Wait and retry once; serialize calls on ZenRows.                                                                                                 |
| `out_of_credit` | 402, "insufficient credits", `AUTH012` on a plan feature, "monthly usage limit too low"                  | The account or plan, not the page. Check the usage tool, then switch account or route. Do not conclude the site is dead.                         |
| `bad_key`       | 401 on a keyed API, "api key required", "invalid token", "no API key found", missing-key errors          | Fix the key or account.                                                                                                                          |
| `empty`         | answered with no readable text, a stub                                                                   | Next route family.                                                                                                                               |
| `unknown`       | no status, no code, a vendor-failure page                                                                | Next route; do not rotate keys on it.                                                                                                            |

Rotate or switch an account only on explicit auth or quota evidence. A run once marked all nine keys of a pool exhausted from unknown fetch errors while usage showed credit left.

## Vendor signatures

| Server          | Signature                                                                                      | Meaning                                                     |
| --------------- | ---------------------------------------------------------------------------------------------- | ----------------------------------------------------------- |
| ZenRows         | `REQS004` on any domain                                                                        | forced `js_render` or `premium_proxy` and the plan lacks it |
| ZenRows         | `AUTH006` 429                                                                                  | too many concurrent requests: serialize                     |
| ZenRows         | `AUTH012` 402 on the browser lane                                                              | plan limit                                                  |
| ZenRows         | 413 on a download over about 5 MB                                                              | trial size cap: use another source or route                 |
| ZenRows         | `RESP002`                                                                                      | target answered 404                                         |
| ZenRows         | `RESP001` stuck, or batch jobs stalled with no progress                                        | cancel the job; the platform may have no route to that page |
| ZenRows         | live API "Network error contacting ... fetch failed" while the batch API works                 | service-side fault: use the other lane                      |
| ZenRows browser | `ERR_CONNECTION_CLOSED`                                                                        | not recovered by retrying the same route                    |
| Exa             | `SOURCE_NOT_AVAILABLE`                                                                         | the source blocks Exa: next family                          |
| Exa             | `CRAWL_NOT_FOUND` 404 or `CRAWL_LIVECRAWL_TIMEOUT` 504 on a URL with a dash date               | retry with slash dates (`2026/12/04`)                       |
| Tavily          | "failed to fetch url"                                                                          | blocked or JS-only: render route                            |
| Apify           | `NOT_FOUND`, `rate-limit-exceeded`, `token-not-provided`, `not-enough-usage-to-run-paid-actor` | 404 target, rate, key, plan                                 |
| Apify           | a run stuck `processing`, or sitemap-and-glob runs returning zero rows                         | the Actor has no route to the site: stop                    |
| Bright Data     | "Bright Data didn't accept the credentials"                                                    | key                                                         |

The `mcp-key-rotation` skill classifies the same signatures from its `rotation/pools.json` (`references/rotation.md`): a code in this table that names a key (`token-not-provided`, "Bright Data didn't accept the credentials") is a `bad_key` phrase there, and a 402 or plan code is `out_of_credit`. A selfcheck (`rotate.py selfcheck`) fails when this table and `pools.json` disagree.

`rotation/pools.json` in `mcp-key-rotation` is the one home of these signatures, and `research-rigorously` classifies through it (`rotate.py classify`): a numeric 403 is never a `bad_key` status without a recorded body shape, and a 403 from a page is a block. This table is for an agent calling a tool by hand.

## False successes

- A fetch that returns about 1,000 characters is usually a stub, not the page. Treat short, boilerplate or navigation-only text as `empty`.
- A 200 with a registrar or hosting placeholder is a parked domain.
- Several guessed paths that return the same short soft-404 body (one case: 195 characters) mean the paths are wrong, not that the site is gone. Find the real path from the site's own links.
- An archive or reader can return generic site text instead of the page: check the text names the target.
- A render reported as the thing you wanted after a weak check (status only) is unverified. Read the content.
- A saved "PDF" that does not start with `%PDF` is an HTML wrapper.
- A search-index snippet is not the live page. Re-read before quoting a number.
- A result list cut at a row limit (for example 700 rows) is not "no results": page on.
- A no-response error (`URLError`) on a page that loads in a browser: retry once before marking it broken.

## Route facts

- A page too large for a fetch tool's download limit comes back omitted: prefer a smaller source, or save the binary where the tool offers it.
- A login-gated or unsupported source (an authenticated drive page, a forum that redirects to login) fails on every route: take a public source and check the extracted text.
- Do not fetch an authenticated page through a hosted route; there is no session. Use the user's own browser or a local copy.
- A Cloudflare 403 on a reference site read through a plain client: use a search-extract route (Exa) or the site's own raw API.
- General search engines vary: one blocked automated clients and another ignored `site:`. Prefer a search MCP.
- Wayback: the availability and CDX endpoints list captures; a capture is an HTML wrapper unless you request the raw file.
- An Apify website crawler Actor is a good verification tier after the browser routes: it rendered live sites a ZenRows plain batch could not.
- `"Nothing obtainable"` needs every connected route family tried, document hosts included. A prior verdict of nothing obtainable was wrong because a search route found the pages.
- Never script login POSTs to sites that count failed logins. A captcha is the user's step.
- Code Mode has no `setTimeout`: wait with an awaited call, not a timer.
- Apify API: `fields` is a comma-separated string, a run has no `defaultDatasetId` in some responses, and an empty `datasetId` is rejected.
