# Routing table (generated)

Generated from `registry/registry.yaml` by `rr gen-routing`.

Per surface the route order is: MCP tool the host carries, then vendor CLI, then POST script, then HTTP or a local tool. A server's key pool rotates
inside the server (SKILL.md, "Key rotation: single home"); a fallback inside a server is never a new surface.
Only agent-answered surfaces carry MCP routes (ADR 0035). A `tools.x.y` route is live only where the
host configures server `x`; `Wired` below means enabled in the registry, not host-reachable — check your tool catalog before trying an MCP route.

## Rounds

| Round | Paradigms |
|---|---|
| R1 | keyword |
| R2 | semantic, answer-agent |
| R3 | scholarly-archive, crawl-map, browser-unlocker (fetch ladder only), structured-extraction (fetch ladder only) |

## Pick by capability

| Capability | Surfaces, cheapest first, last-resort servers last |
|---|---|
| actor | `apify.actor` (high) |
| agent | `exa.agent` (high) |
| answer | `exa.answer` (med) |
| crawl | `tavily.crawl` (med), `scrapegraph.crawl` (high) |
| docs | `microsoft-learn.docs` (low) |
| extract | `tavily.extract` (low) |
| fetch | `direct.fetch` (low), `exa.fetch` (low), `wayback.fetch` (low), `tinyfish.fetch` (med), `zenrows.fetch` (med), `firecrawl.fetch` (med) |
| fulltext | `internet-archive.fulltext` (low) |
| lookup | `unpaywall.lookup` (low) |
| map | `firecrawl.map` (low) |
| query | `wikidata.query` (low) |
| rag-web-browser | `apify.rag-web-browser` (med) |
| read | `ocr.read` (low) |
| research | `tavily.research` (high) |
| scrape | `scrapegraph.scrape` (med), `brightdata.scrape` (high) |
| search | `arxiv.search` (low), `crossref.search` (low), `exa.search` (low), `openalex.search` (low), `semantic-scholar.search` (low), `tavily.search` (low), `wikisource.search` (low), `brightdata.search` (med), `scrapegraph.search` (med), `tinyfish.search` (med), `firecrawl.search` (low) |
| transcript | `ytdlp.transcript` (low) |
| xmlapi | `bgg.xmlapi` (low) |

## Bot-block chain

Walk in order per URL; the first step that returns the target content wins. Bot-blocked means 401, 403, 429, 503, a
challenge page or an empty body. A credit or auth failure rotates that server's key first, then the walk moves on.
Every step exhausted: the URL is blocked; never guess its content.
Never script login POSTs to sites that count failed logins; a captcha is an owner step.

1. `direct.fetch` - http: `GET <url>`
2. `tavily.extract` - mcp: `tools.tavily.tavily_extract`; cli: `tvly extract <url...(max 20)> --json -o <file>`
3. `exa.fetch` - mcp: `tools.exa.web_fetch_exa`; post: `uv run <skill dir>/rr.py vendor exa POST /contents --body <json|@file>`
4. `wayback.fetch` - http: `GET archive.org/wayback/available`, `GET web.archive.org/cdx/search/cdx`
5. `scrapegraph.scrape` - mcp: `tools.scrapegraph.smartscraper`, `tools.scrapegraph.markdownify`
6. `zenrows.fetch` - mcp: `tools.zenrows.scrape`; cli: `zenrows fetch <url>`
7. `tinyfish.fetch` - mcp: `tools.tinyfish.fetch_content`; cli: `tinyfish fetch content get <url>`
8. `brightdata.scrape` - mcp: `tools.brightdata.web_fetch`; cli: `brightdata scrape <url> --zone cli_unlocker`
9. `apify.rag-web-browser` - mcp: `tools.apify["apify--rag-web-browser"]`; cli: `apify actors call apify/rag-web-browser`
10. `firecrawl.fetch` - mcp: `tools.firecrawl.firecrawl_scrape`; cli: `firecrawl scrape <url>`

## Key policy

The active key is the User-scope env var; `rr keys` rotates it. A running shell keeps the old value, so run
every keyed CLI route through the key loader: `uv run <skill dir>/rr.py keys --service <pool> --run <cli ...>`.
It reads the key from User scope (the process environment when User scope has none), prints `<VAR>: set` or
`<VAR>: unset` to stderr, never the value, and starts the CLI with it. The calling shell is left unchanged.
`<pool>` is the Pool column below. A pool marked `(mcp, cli)` is spent by those routes only: that server's HTTP
route uses no key.
POST scripts read HKCU themselves and send the key only in the vendor auth header. An MCP route follows rotation only
when the host config reads the key as `${<VAR>}`; a literal key in that config is out of `rr keys`'s reach. A rotation
reaches such an MCP route only after Claude Code restarts, because the server reads the variable at launch: until then the
rotated-out key keeps failing on that route and the ask falls back.
Zenrows caps concurrent requests: serialize its calls. Parallel calls answer `AUTH006` 429 `Too many concurrent requests`, a cap, not a key fault, so no rotation.

| Server | Env var | Pool | POST auth header | CLI auth | MCP key (rr keys rotation) | Wired |
|---|---|---|---|---|---|---|
| direct | `-` | `-` | - | - | keyless (no rotation) | yes |
| tavily | `TAVILY_API_KEY` | `tavily` | `Authorization: Bearer <key>` | MCP tools read TAVILY_API_KEY from the host config; the tvly CLI is the fallback | `TAVILY_API_KEY` env reference | yes |
| exa | `EXA_API_KEY` | `exa` | `x-api-key: <key>` | MCP tools read EXA_API_KEY from the host config; the POST scripts are the fallback | `EXA_API_KEY` env reference | yes |
| scrapegraph | `SGAI_API_KEY` | `scrapegraph` | `SGAI-APIKEY: <key>` | MCP launched through rr keys --run reads SGAI_API_KEY at each start | `SGAI_API_KEY` env reference | yes |
| firecrawl | `FIRECRAWL_API_KEY` | `firecrawl` | `Authorization: Bearer <key>` | MCP tools read FIRECRAWL_API_KEY from the host config; the firecrawl CLI is the fallback (`firecrawl --status` reports auth and credits) | `FIRECRAWL_API_KEY` env reference | yes |
| apify | `APIFY_TOKEN` | `apify` | `Authorization: Bearer <key>` | APIFY_TOKEN (`apify info` reports token source env; no ~/.apify/auth.json: never run `apify login`) | `APIFY_TOKEN` env reference | yes |
| zenrows | `ZENROWS_API_KEY` | `zenrows` | - | MCP tools read ZENROWS_API_KEY from the host config; the zenrows CLI is the fallback (no ~/.zenrows/secrets.json: a stored key would win; never run `zenrows login`) | `ZENROWS_API_KEY` env reference | yes |
| tinyfish | `TINYFISH_API_KEY` | `tinyfish` | - | TINYFISH_API_KEY (overrides a key saved with `tinyfish auth set`); check `tinyfish auth status` | `TINYFISH_API_KEY` env reference | yes |
| brightdata | `BRIGHTDATA_API_KEY` | `brightdata` | - | BRIGHTDATA_API_KEY plus a Web Unlocker zone: pass --zone or `brightdata config set default_zone_unlocker cli_unlocker` | `BRIGHTDATA_API_KEY` env reference | yes |
| microsoft-learn | `-` | `-` | - | - | keyless (no rotation) | yes |
| openalex | `-` | `-` | - | - | keyless (no rotation) | yes |
| crossref | `-` | `-` | - | - | keyless (no rotation) | yes |
| semantic-scholar | `-` | `-` | - | - | keyless (no rotation) | yes |
| arxiv | `TINYFISH_API_KEY` (mcp, cli) | `tinyfish` (mcp, cli) | - | - | keyless (no rotation) | yes |
| unpaywall | `-` | `-` | - | - | keyless (no rotation) | yes |
| wayback | `-` | `-` | - | - | keyless (no rotation) | yes |
| internet-archive | `-` | `-` | - | - | keyless (no rotation) | yes |
| wikisource | `TINYFISH_API_KEY` (mcp, cli) | `tinyfish` (mcp, cli) | - | - | keyless (no rotation) | yes |
| wikidata | `TINYFISH_API_KEY` (mcp, cli) | `tinyfish` (mcp, cli) | - | - | keyless (no rotation) | yes |
| bgg | `-` | `-` | - | - | keyless (no rotation) | yes |
| ytdlp | `-` | `-` | - | - | keyless (no rotation) | yes |
| ocr | `-` | `-` | - | - | keyless (no rotation) | yes |

## Error classes

| Server | Class | Codes | Verified |
|---|---|---|---|
| tavily | bad_key | - | no |
| tavily | out_of_credit | - | no |
| tavily | blocked | `failed to fetch url` | yes |
| tavily | rate_limit | - | no |
| exa | bad_key | `401` | yes |
| exa | out_of_credit | `402` | yes |
| exa | blocked | `source_not_available` | yes |
| exa | rate_limit | `429` | yes |
| scrapegraph | bad_key | `401`, `auth_missing_key`, `403`, `auth_invalid_key` | yes |
| scrapegraph | out_of_credit | `402`, `insufficient_credits` | yes |
| scrapegraph | blocked | - | no |
| scrapegraph | rate_limit | `429`, `rate_limited` | yes |
| firecrawl | bad_key | `401` | yes |
| firecrawl | out_of_credit | `402` | yes |
| firecrawl | blocked | - | no |
| firecrawl | rate_limit | `429` | yes |
| apify | bad_key | `401`, `invalid-token`, `token-not-provided` | yes |
| apify | out_of_credit | `402`, `not-enough-usage-to-run-paid-actor`, `monthly-usage-limit-too-low` | yes |
| apify | blocked | - | no |
| apify | rate_limit | `429`, `rate-limit-exceeded` | yes |
| zenrows | bad_key | - | no |
| zenrows | out_of_credit | - | no |
| zenrows | blocked | - | no |
| zenrows | rate_limit | - | no |
| tinyfish | bad_key | - | no |
| tinyfish | out_of_credit | - | no |
| tinyfish | blocked | - | no |
| tinyfish | rate_limit | - | no |
| brightdata | bad_key | `401`, `api key required`, `No API key found` | yes |
| brightdata | out_of_credit | - | no |
| brightdata | blocked | - | no |
| brightdata | rate_limit | - | no |
