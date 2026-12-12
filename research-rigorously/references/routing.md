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

Keys, pool state, env vars, resets and vendor error signatures belong to the web-mcp-routing skill
(`uv run <web-mcp-routing dir>/rotate.py ...`, its `references/rotation.md`). Run every keyed CLI route through
its key loader: `uv run <web-mcp-routing dir>/rotate.py --service <pool> --client cli --run <cli ...>`, which starts the CLI
with the active key, never printing it. `<pool>` is the Pool column below. A pool marked `(mcp, cli)` is spent by those
routes only: that server's HTTP route uses no key.
POST scripts read the active key themselves and send it only in the vendor auth header.
Zenrows caps concurrent requests: serialize its calls. Parallel calls answer `AUTH006` 429 `Too many concurrent requests`, a cap, not a key fault, so no rotation.

| Server | Pool | POST auth header | CLI auth | Wired |
|---|---|---|---|---|
| direct | `-` | - | - | yes |
| tavily | `tavily` | `Authorization: Bearer <key>` | MCP tools read TAVILY_API_KEY from the host config; the tvly CLI is the fallback | yes |
| exa | `exa` | `x-api-key: <key>` | MCP tools read EXA_API_KEY from the host config; the POST scripts are the fallback | yes |
| scrapegraph | `scrapegraph` | `SGAI-APIKEY: <key>` | MCP launched through web-mcp-routing rotate.py --run reads SGAI_API_KEY at each start | yes |
| firecrawl | `firecrawl` | `Authorization: Bearer <key>` | MCP tools read FIRECRAWL_API_KEY from the host config; the firecrawl CLI is the fallback (`firecrawl --status` reports auth and credits) | yes |
| apify | `apify` | `Authorization: Bearer <key>` | APIFY_TOKEN (`apify info` reports token source env; no ~/.apify/auth.json: never run `apify login`) | yes |
| zenrows | `zenrows` | - | MCP tools read ZENROWS_API_KEY from the host config; the zenrows CLI is the fallback (no ~/.zenrows/secrets.json: a stored key would win; never run `zenrows login`) | yes |
| tinyfish | `tinyfish` | - | TINYFISH_API_KEY (overrides a key saved with `tinyfish auth set`); check `tinyfish auth status` | yes |
| brightdata | `brightdata` | - | BRIGHTDATA_API_KEY plus a Web Unlocker zone: pass --zone or `brightdata config set default_zone_unlocker cli_unlocker` | yes |
| microsoft-learn | `-` | - | - | yes |
| openalex | `-` | - | - | yes |
| crossref | `-` | - | - | yes |
| semantic-scholar | `-` | - | - | yes |
| arxiv | `tinyfish` (mcp, cli) | - | - | yes |
| unpaywall | `-` | - | - | yes |
| wayback | `-` | - | - | yes |
| internet-archive | `-` | - | - | yes |
| wikisource | `tinyfish` (mcp, cli) | - | - | yes |
| wikidata | `tinyfish` (mcp, cli) | - | - | yes |
| bgg | `-` | - | - | yes |
| ytdlp | `-` | - | - | yes |
| ocr | `-` | - | - | yes |
