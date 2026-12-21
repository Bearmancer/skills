# Routing table (generated)

Generated from `registry/registry.yaml` by `rr gen-routing`.

Per surface the route order is: MCP tool the host carries, then a local CLI, then the `rr exa` script, then HTTP or a local tool. A fallback inside a server is never a new surface.
Only agent-answered surfaces carry MCP routes (ADR 0035). For a server the `web-mcp-routing` skill routes, that
skill names the tool for each job, the order among servers and the cost; a `tools.x.y` route is live only where the
host configures server `x`: check your tool catalog before trying an MCP route.

## Rounds

| Round | Paradigms |
|---|---|
| R1 | keyword |
| R2 | semantic, answer-agent |
| R3 | scholarly-archive, crawl-map, browser-unlocker (page reads only), structured-extraction (page reads only) |

## Pick by capability

| Capability | Surfaces |
|---|---|
| actor | `apify.actor` |
| agent | `exa.agent` |
| answer | `exa.answer` |
| crawl | `tavily.crawl` |
| docs | `microsoft-learn.docs` |
| extract | `tavily.extract` |
| fetch | `direct.fetch`, `exa.fetch`, `firecrawl.fetch`, `wayback.fetch`, `zenrows.fetch` |
| fulltext | `internet-archive.fulltext` |
| lookup | `unpaywall.lookup` |
| map | `firecrawl.map` |
| query | `wikidata.query` |
| rag-web-browser | `apify.rag-web-browser` |
| read | `ocr.read` |
| research | `tavily.research` |
| scrape | `brightdata.scrape` |
| search | `arxiv.search`, `brightdata.search`, `crossref.search`, `exa.search`, `firecrawl.search`, `openalex.search`, `semantic-scholar.search`, `tavily.search`, `wikisource.search` |
| transcript | `ytdlp.transcript` |
| xmlapi | `bgg.xmlapi` |

## Page reads

A URL is read once per run, in this order; the first route that returns the page wins, and a refusal page
(a robot check, a paywall or a soft 404) is a failure. Every route failed: the URL is blocked; never guess its
content. Never script login POSTs to sites that count failed logins; a captcha is an owner step.

1. `direct.fetch` - http: `GET <url>`
2. `wayback.fetch` - http: `GET archive.org/wayback/available`, `GET web.archive.org/cdx/search/cdx`
3. A page the searcher already saved, when it is no refusal page.
4. One ask naming `apify`, `brightdata`, `exa`, `firecrawl`, `tavily`, `zenrows`: the agent walks the `web-mcp-routing` read rungs, then its render rungs, in that skill's order and under its wall rule.
