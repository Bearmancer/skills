# TinyFish

Read 2026-12-11 (43 tools); live names matched on 2026-12-12. A USD wallet meters the paid tools.

**Use for:** free search and free page fetch (the default first two calls for almost any web question), metered web automation, web-built datasets, cited deep research, recurring monitors, raw browser sessions and saved sign-in profiles.

**Start with:** `search` when the page is unknown, `fetch_content` when the URL is known or the snippet is not enough, `run_web_automation` only when the page must be operated.

**Skip when:** the job is a single fact (not deep research or a dataset); the page needs a click (not `fetch_content`); you want Playwright control (that is `create_browser_session`).

## Three products, not one

Reading a page, even a JS-heavy one, is `fetch_content`. Operating a page is `run_web_automation`. Driving the browser yourself over CDP is `create_browser_session`. Confusing them is the usual wrong turn.

## Limits that decide

- Fetch: 1-10 URLs per request, per-URL timeout up to 110 s, up to 20 include and 20 exclude selectors; conditional validators only with one URL.
- Automation: a fresh UUID v4 `session_id` on every call; `max_duration_seconds` 300 or more when set.
- Dataset: at most 10 columns including the key; 1-250 rows, default 40; `get_dataset` waits about 25 s per call.
- Deep research query up to 10,000 characters; `get_deep_research` waits about 25 s.
- Monitor results 1-10 per search run; cron has 5 fields.
- `batch_status` and `batch_cancel` read up to 8 existing run ids; there is no batch creator in this tool set.
- Top-up minimum $10.

## Cost

`search` and `fetch_content` are free. Automation, browser sessions, datasets (per row) and deep research (per run) are metered. A monitor is $0.005 per completed run plus its one search or fetch; failed runs are free. `get_wallet` is the check before an expensive call.

## Gotchas

- `search` returns no page content; `fetch_content` cannot discover pages. A pair, not substitutes.
- `fetch_content` renders but never clicks, types or logs in.
- After an error or timeout, `run_web_automation` may still be running: poll `get_run`; do not retry and do not start an async duplicate. The async tool is only for an explicit background request.
- A wallet-balance refusal is recoverable: show the Add money link from the error and ask the user to open it. Do not silently downgrade to a weaker tool.
- `plan_dataset` first, then `create_dataset` with the returned spec unchanged. `create_dataset` returns ids at once; `get_dataset` reports `output_ready`. Grow a list with `populate_dataset`. Cancellation is explicit and landed rows stay.
- Deep research is not search: one research request is one run, so put every sub-question in one query. `synthesis_failed` means interim findings only. The sync tool can take about ten minutes: continue with `get_deep_research`.
- A monitor's query or URL is immutable. `cancel_monitor` deletes it; use `pause_monitor` to stop reversibly. An include selector that matches nothing fails the run on purpose.
- A profile proves saved cookies, not which account is signed in. Passwords are entered on the TinyFish setup page, never in chat.
- A dataset or research cursor works only with the parameters that produced it.
- `top_up_wallet` settles asynchronously: `pending` and `unconfirmed` both mean do not pay again.
- `guide_next_step` suggests onboarding: ask the user before running what it suggests.
