# Routing table (generated)

Generated from `registry/registry.yaml` by `rr gen-routing`.

Per surface the route order is: MCP tool the host carries, then a local CLI, then the `rr exa` script, then HTTP or a local tool. A fallback inside a server is never a new surface.
Only agent-answered surfaces carry MCP routes (ADR 0035). A `tools.x.y` route is live only where the
host configures server `x`: check your tool catalog before trying an MCP route.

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
| crawl | `tavily.crawl` (med) |
| docs | `microsoft-learn.docs` (low) |
| extract | `tavily.extract` (low) |
| fetch | `direct.fetch` (low), `exa.fetch` (low), `wayback.fetch` (low), `zenrows.fetch` (med), `firecrawl.fetch` (med) |
| fulltext | `internet-archive.fulltext` (low) |
| lookup | `unpaywall.lookup` (low) |
| map | `firecrawl.map` (low) |
| query | `wikidata.query` (low) |
| rag-web-browser | `apify.rag-web-browser` (med) |
| read | `ocr.read` (low) |
| research | `tavily.research` (high) |
| scrape | `brightdata.scrape` (high) |
| search | `arxiv.search` (low), `crossref.search` (low), `exa.search` (low), `openalex.search` (low), `semantic-scholar.search` (low), `tavily.search` (low), `wikisource.search` (low), `brightdata.search` (med), `firecrawl.search` (low) |
| transcript | `ytdlp.transcript` (low) |
| xmlapi | `bgg.xmlapi` (low) |

## Bot-block chain

Walk in order per URL; the first step that returns the target content wins. Bot-blocked means 401, 403, 429, 503, a
challenge page or an empty body.
Every step exhausted: the URL is blocked; never guess its content.
Never script login POSTs to sites that count failed logins; a captcha is an owner step.

1. `direct.fetch` - http: `GET <url>`
2. `tavily.extract` - mcp: `tools.tavily.tavily_extract`
3. `exa.fetch` - mcp: `tools.exa.web_fetch_exa`
4. `wayback.fetch` - http: `GET archive.org/wayback/available`, `GET web.archive.org/cdx/search/cdx`
5. `zenrows.fetch` - mcp: `tools.zenrows.scrape`
6. `brightdata.scrape` - mcp: `tools.brightdata.web_fetch`
7. `apify.rag-web-browser` - mcp: `tools.apify["apify--rag-web-browser"]`
8. `firecrawl.fetch` - mcp: `tools.firecrawl.firecrawl_scrape`
