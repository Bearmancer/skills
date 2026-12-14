---
name: web-mcp-routing
description: "Route web search, fetch, scrape, crawl across Firecrawl, TinyFish, Tavily, Exa, ZenRows, Bright Data, Apify, ScrapeGraph; also key rotation (402, quota, rotate.py). Use before any web MCP call or when a route fails."
---

# web-mcp-routing

Choose by the job, start at the cheapest tool that can do it, escalate only on a named failure, stop when the answer is in hand. Eight servers cover the same jobs with different prices, walls and return shapes; a wrong pick costs credits or returns a shell.

## Precedence

1. The user's instruction.
2. A domain skill's or pipeline's own route order (`music-lookup-artists`, `catalog-search`, and the `research-rigorously` registry inside a run): it holds the sites and measured walls. Follow it, using this skill for tool mechanics; when it is used up, continue on this ladder with routes not yet tried.
3. This skill's defaults.

Per-site facts and measured dead routes go in the domain skill that owns the site, never here.

## Firecrawl is last

Order for every web job: the built-in tool (`WebSearch`; `WebFetch` or the `web-fetch` agent), then another provider, then Firecrawl. In Claude Code `hooks/ladder-gate.mjs` enforces the last step: the session's first Firecrawl search, scrape, crawl, map, agent, interact or Alexandria call is denied until both cheaper tiers have returned (on the same URL for a call that names one); once one has run, later calls are not checked, so keep the order yourself. The human opts out with `fc-ok` in the prompt; `FC_GATE=off` switches the gate off. Firecrawl preloaded or recommended by a server's own instructions is not a reason to start there.

## Procedure

1. **Classify the job.** Match it to a row in `references/routing.md` (goal, first tool, then, avoid, why). A job with no URL is a search; a known URL is a fetch; a click, form or login is an operation; many entities, many pages or a cited report each have their own row.
2. **Confirm the server is connected.** Canonical id is `server/tool`. In Claude Code the tool is `mcp__<server>__<tool>`, and its schema loads only after `ToolSearch` selects it; in Code Mode it is `tools.<server>.<tool>`. Tool names drift between server versions: match by job, not by name (ScrapeGraph is the hosted v2 server, see `references/scrapegraph.md`). A server that is not connected is skipped, not retried.
3. **Read the server card before the first call on that server** (`references/<server>.md`): what it bills, what it caps, where it bites.
4. **Start at the cheapest credible tool** (ladder below). One URL per call unless the card says batches return per-URL results.
5. **Escalate only on a named failure** (shell, wall, empty body, timeout, wrong shape). First classify the failure and check the domain is alive (`references/failures.md`); write it to the ledger, then move one rung up or sideways to a different route family. Never repeat a failed route on the same page.
6. **Stop** at the first source that answers, with the value, its URL and the supporting line. A search snippet is a lead, not evidence: read the page before quoting a number from it.

## Ladder (default, cheapest first)

| Rung | Job                     | Tools                                                                                                                                                                                                                                                           |
| ---- | ----------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0    | Plain read              | built-in `WebFetch` or the `web-fetch` agent first; then `fetch/fetch`; `tinyfish/fetch_content` (free, renders JS)                                                                                                                                             |
| 1    | Find pages              | built-in `WebSearch` first; then `tinyfish/search` (free); then `tavily/search`, `exa/web_search_exa`, `brightdata/search_engine`, `apify/apify--web-search`; last `firecrawl/search`                                                                           |
| 2    | Read known URL          | `tavily/extract`, `exa/web_fetch_exa`, `brightdata/web_fetch`, `apify/apify--web-fetch`                                                                                                                                                                         |
| 3    | Render or beat a wall   | `zenrows/scrape`, `firecrawl/scrape` (`maxAge` 0, proxy auto), `scrapegraph` read or extract (metered). Pick by wall type; Firecrawl is the dearest here and the two owner orders in this repo put it last (`references/zenrows.md`, `references/firecrawl.md`) |
| 4    | Operate a page          | `tinyfish/run_web_automation`, `zenrows/browser_*`, `brightdata/scraping_browser_*`; last `firecrawl/interact`                                                                                                                                                  |
| 5    | The user's real browser | `browse/execute`: for a page that needs the user's own sign-in or session, or as the final escalation on a wall every other rung failed                                                                                                                         |

Specialists sit beside the ladder: Firecrawl code, law, paper, people, job and provider indexes; Bright Data site scrapers, marketplace datasets and LinkedIn search; Apify Actors; TinyFish datasets, deep research and monitors; Exa and Firecrawl research agents. Use them when the job names their corpus.

## Worked chains

- **Unknown URL, one answer.** Search (rung 1), read the best hit (rung 0 or 2), stop. Do not crawl.
- **Page returns a shell, a challenge or nav text.** Fetch fails, so render it (rung 3). Still walled, or the data hides behind a click: operate it (rung 4). Ledger each failure; the next route is a different family.
- **Many pages from one site.** Map the URLs first (`tavily/map`, last `firecrawl/map`), choose the section, then crawl with path filters, depth and a page limit set before the call. Thousands of known URLs are a ZenRows batch, not a crawl.
- **Table of many entities.** `tinyfish/plan_dataset` then `create_dataset`, polled with `get_dataset`; grow it with `populate_dataset`, never a second dataset. A known provider's typed records come from a Bright Data marketplace dataset, last `firecrawl/alexandria_library_*`, instead.
- **Cited report across sources.** One `run_deep_research_async`, `exa/agent_run` or `firecrawl/agent` call with every sub-question in it. Keep the id, poll it, never start a duplicate. A single fact or known URL is not research.

## Anti-patterns

- Crawling when one page answers; mapping when you need content; crawling when you need only the URL list.
- `scrapeOptions` on a Firecrawl search to "be thorough": it scrapes and bills every result.
- Treating a search result as a page. Search returns snippets; fetch reads.
- Forcing `js_render` or `premium_proxy` on ZenRows by habit: automatic mode charges only what worked.
- Retrying an automation, research or crawl after a timeout. The first may still run: poll its id.
- Starting a second dataset, agent run or monitor to extend the first.
- Asking a people search for a named person (use enrich), or presenting an employer-mismatch email as verified.
- Calling a job `open` from a job-site row; only a board-confirmed posting is open.
- Using a headless fetch for a page that needs a click, or a browser for a page a fetch returns.
- Declaring a site unreachable while a connected route family is untried, or blaming a fetcher before a DNS check.
- Counting a 200 as success: a stub of about 1,000 characters, a parked-domain placeholder, navigation-only text or a login redirect is a failure.
- Reading a 403 from a plain client as a dead URL: it is a block. A 402 or plan code is the account, not the page.
- Rotating keys or switching accounts on an unknown error: only explicit auth or quota evidence counts.
- Guessing paths on a site: identical short 404 bodies mean the paths are wrong. Find the real path from the site's links.
- Putting credentials, passwords or personal data in a prompt, a briefing or a problem report.

## Key rotation

Each keyed server draws from a pool of accounts, and `rotate.py` owns the pools, the active key and the launcher: `uv run <this skill's dir>/rotate.py --service <pool> --client claude|opencode|cli --run <program> [args...]` starts a program with the active key read afresh. Every keyed MCP server launches through `rotate.py`, directly (stdio) or through the shared broker; `hooks/mcp_gate.py` enforces it. Rotate only on explicit credit or key evidence (402, "insufficient credits", a vendor-anchored bad-key code), never on a page's 401 or 403.

- Out of credits: `rotate.py --service <pool> --usage` shows each key's headroom, `--next` or `--set <ACCT>` switches by hand. A server launched without `--follow` keeps the key it started with: reconnect it, or use the CLI through `--run`. A server launched with `--follow` (the proxy) respawns on the new key at the next request, so retry the call; the respawn ends that server's browser and interact sessions, so open the session again.
- Every keyed server launches through `rotate.py`, either directly (stdio) or through the shared broker (`references/rotation.md`, Shared broker): one local `mcp-proxy` runs each server's `rotate.py --follow` launch once for all Claude windows.
- `rotate.py handle-failure` is the one place a client decides to rotate, with guards against a stale server and double rotation; the hook, plugin and gate (`hooks/`) call it.
- `research-rigorously` no longer has a key command: `rr keys` exits 2 with a notice naming `rotate.py`, and the pipeline asks this skill by name through its `rotation_client.py` (ADR 0051 in its `references/design.md`).
- Tables, guard order, bad-key safety layers and limits: `references/rotation.md`. Check bar: `uv run <this skill's dir>/rotate.py selfcheck`.

## Delegating to a search agent

Every delegation carries the goal, the failed routes so far, the next routes to try and a stop condition: `references/briefing.md`.

## Files

- `references/routing.md`: goal table, with the first tool, the follow-on, the wrong turn and why.
- `references/briefing.md`: failure ledger and delegation briefing.
- `references/failures.md`: triage order, failure classes, vendor error signatures, false successes, route facts.
- `references/rotation.md`: key rotation commands, pool tables, guard order, bad-key safety, follow mode (the respawn proxy), limits.
- `references/<server>.md`: one card per server (use it for, start with, skip when, limits, cost, gotchas): `firecrawl`, `tinyfish`, `tavily`, `exa`, `zenrows`, `brightdata`, `apify`, `scrapegraph`.
- Keep the goal table in `references/routing.md` and the ladder here in step: a tool moved on one moves on the other.
- Cards carry decisions only (taxonomy and per-tool parameters are the live tool descriptions' job) and name no site; a measured wall on a named site goes in the owning domain skill.

Distilled on 2026-12-12 from `~/.agents/references/mcp/` (server pages dated 2026-12-11; limits and prices are those figures), tool names checked against this host's live lists. Limits and prices drift: re-read a tool's live description before relying on a figure. Regenerate from that set rather than patching a card by hand.
