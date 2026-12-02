# Case law and law lookup

Use this when the grounds of a letter or complaint rest on a past judgment, or when a section number must be checked. A judgment is cited only after its text has been read and its facts, holding and date checked against the user's case. All lookups go through the Firecrawl MCP (`firecrawl_search`, `firecrawl_scrape`, `firecrawl_map`); the `firecrawl` CLI is the same tool and is the fallback while the host still holds an unrotated key. No API client, no token and no hand-built HTTP call.

Contents: 1 Sources, 2 Reading an Act, 3 Finding and reading a case, 4 Cost and key, 5 Citation format, 6 What to record.

## 1. Sources (checked 2 December 2026)

| Need | Source | How |
| --- | --- | --- |
| Statute text, official | indiacode.gov.in (replaced indiacode.nic.in in 2026) | `firecrawl_search` with `includeDomains: ["indiacode.gov.in"]` → `/act/<uuid>/sections`; `firecrawl_scrape` that URL with `formats: ["links"]` → the `pdf-viewer/<act>/<bitstream>` id → scrape `.../server/api/core/bitstreams/<bitstream>/content` for the whole Act |
| Text of record, as published | egazette.gov.in PDFs | `firecrawl_scrape` the PDF URL when a section must be checked against the Gazette |
| Judgments, citations, cited-by | indiankanoon.org | `firecrawl_search` for the legal question; `firecrawl_scrape` of `indiankanoon.org/search/?formInput=<query>+doctypes:<type>` and of `indiankanoon.org/doc/<id>/` |
| Rules, regulations, directions | the regulator's own site (trai.gov.in, rbi.org.in, dgca.gov.in, consumeraffairs.gov.in) | `firecrawl_search`, then scrape the PDF |
| Live case status | services.ecourts.gov.in | captcha: a human step |

India Code is a DSpace 7 repository, but it is not usable as a section API for this skill: `GET /server/api/discover/search/objects` works as plain search and returns per-section items (each carries `dc.identifier.section_number`, `dc.identifier.act_number`, `dc.title` and the section body in `dc.identifier.section_page_note`), while every filtered request with `f.dc.identifier.section_number=equals,318` returned 422 Unprocessable Entity on 2 December 2026, so that facet is not exposed. `indiacode.gov.in/robots.txt` answered HTTP 500 and `/sitemap.xml` 404, so the site offers no discovery file to obey or exploit.

The India Code terms allow personal, non-commercial use and forbid automated bulk harvesting. Read one Act, one section or one page for the case at hand; never crawl a collection or map the site for bulk download.

Not used: the Indian Kanoon paid API, the eCourtsIndia API and its former free IndiaCode API (answers "gone"), local copies of Act PDFs. They add a key or a parser to maintain and were dropped on the owner's ruling to use MCP only.

## 2. Reading an Act

1. Find the Act: `firecrawl_search` with `includeDomains: ["indiacode.gov.in"]` and a query naming the Act exactly, for example `Bharatiya Nyaya Sanhita, 2023 sections`. `includeDomains` returned the Act's own `/act/4bb3e636-.../sections` page; the same search written as `site:indiacode.gov.in ...` returned a Government of Goa Home Department notification bitstream and an unrelated `/details` page on 2 December 2026, so prefer `includeDomains` and check the URL is `/act/<uuid>/...`. The `firecrawl` CLI has no domain flag (`firecrawl search --help` lists `--limit`, `--sources`, `--tbs`, `--domain-tools`), so from the CLI the `site:` operator in the query is the only filter and its results need the same checking.
2. Get the text URL: `firecrawl_scrape` the `/act/<uuid>/sections` page with `formats: ["links"]`. It returns about 7 links, one of them `indiacode.gov.in/pdf-viewer/<act-uuid>/<bitstream-uuid>`; that second uuid is the Act file. Do not guess a bitstream uuid from search hits.
3. Read it: `firecrawl_scrape` `https://indiacode.gov.in/server/api/core/bitstreams/<bitstream-uuid>/content`. This is the whole Act as markdown, each section a bold heading (`**69\. Limitation period.**—(1) ...`); the Consumer Protection Act came back at 139,307 characters with s.69 verbatim.
   - `/act/<uuid>/sections` itself is only a heading index: the same page returned 3,744 characters, stopping at "Section 2 Definitions." with no s.69. Use it to identify a section title, the bitstream to read it.
   - Confirm the title in the first lines before citing anything: "The Consumer Protection Act, 2019 (ACT NO. 35 OF 2019)".
4. Do not re-scrape: `maxAge` defaults to 172,800,000 ms, so a request inside two days serves the cached document (docs: https://docs.firecrawl.dev/advanced-scraping-guide). Re-read the saved file, or re-scrape the same URL with the default `maxAge`, instead of forcing `maxAge: 0`.
5. Copy the section number, heading and the exact words. Read the whole section including its provisos and sub-sections, not the snippet.
6. If the question is whether text is current, check the Act page's amendment history and the Gazette. India Code states its own text is not a substitute for the Gazette.
7. Record the URL, section and capture date in `sources/`.

For an old reference, `law-map.md` section 7 lists mappings already read against both texts. For one not listed, find the new section by reading the new Act's text for the same words, then confirm the pairing in a published comparison table; a section-finder website is a pointer, not a source.

## 3. Finding and reading a case

1. State the proposition the case is meant to support, in one sentence, using the user's facts.
2. Search with the legal question and the facts, not a case name from memory. `firecrawl_search` for the question; then `firecrawl_scrape` an Indian Kanoon search URL, adding `doctypes:<consumer|supremecourt|delhi|...>` to restrict the forum. Prefer the Supreme Court and the user's own High Court; for consumer matters add NCDRC and the State Commission.
3. Scrape the judgment page `indiankanoon.org/doc/<id>/` and read it in full. Confirm: court and bench, date, facts, the question decided, the holding, and whether the bench was one judge, two or larger. A few hundred individual documents are disallowed in `indiankanoon.org/robots.txt` (with `/cached/`), and Firecrawl applies `robots.txt` for `*` and for the `FirecrawlAgent` token, so a disallowed document will not come back; that is the site's rule, not a Firecrawl fault, so find another judgment rather than working around it (https://docs.firecrawl.dev/advanced-scraping-guide).
4. Check it is still good law: the judgment page lists "Cited by" documents; search for later judgments that overrule, distinguish or do not follow it, and read any from a larger bench.
5. Check the facts are close to the user's. If they differ on a point the company will raise, write that in `case.md`.
6. Cite with court, date and reporter citation (section 5), give the paragraph number, and quote at most one operative sentence.
7. A case known only from a news article, blog, summary or search snippet is not cited: drop it or read the judgment.
8. Before a criminal reference, confirm which Act applied on the date of the act: conduct before 1 July 2024 is judged under the IPC, CrPC and Evidence Act. Read such cases as they are and add the BNS, BNSS or BSA number in brackets after reading it in the new Act.

A company letter rarely needs more than one or two authorities. Statute, regulation and the company's own clause carry it; a judgment is added for a point the company will contest, such as the consumer definition, an arbitration clause or the deficiency standard.

## 4. Cost and key

- Published costs (https://docs.firecrawl.dev/billing): scrape 1 credit per page, `+1 credit per PDF page` parsed, search 2 credits per 10 results, map 1 credit per call, and a `json`/`question`/`highlights` format `+4 credits per page`. A 107-page Act therefore bills near 50 credits, which matches the 49 measured on 2 December 2026. Cap it deliberately with `parsers: [{type:"pdf", maxPages: N}]` when only part of a document is needed, or pass `parsers: []` to get the file itself for 1 credit flat.
- A page that comes back as an error is still billed: Firecrawl charges 1 credit whenever it returns a document, including a 403 or 404 body, so read `metadata.statusCode` and stop retrying a blocked URL rather than trying again with other options (https://docs.firecrawl.dev/billing).
- Cache before you spend: default `maxAge` is 2 days and a cache hit is the cheaper path; `maxAge: 0` forces a fresh fetch (https://docs.firecrawl.dev/advanced-scraping-guide).
- Check the pool before a research session: `uv run ~/.agents/skills/research-rigorously/rr.py keys --service firecrawl --usage`.
- The MCP resolves `{env:FIRECRAWL_API_KEY}` once, when its server starts. After `rr keys --service firecrawl --set <account>`, a new terminal only starts a *second* OpenCode: close the older process (compare start times with `wmic process where "name like '%opencode%'" get ProcessId,ParentProcessId,CreationDate`), or run the CLI through the rotated key without restarting: `uv run ~/.agents/skills/research-rigorously/rr.py keys --service firecrawl --run firecrawl scrape <url> --only-main-content`.
- When a call answers "Insufficient credits", stop, rotate or report it; do not retry with other parameters.

## 5. Citation format

- Supreme Court Cases: (2020) 5 SCC 123. AIR: AIR 2020 SC 1234. SCALE: 2020 (4) SCALE 56.
- Without a reporter: Party v Party, Civil Appeal No. 123 of 2020, decided on 4 March 2021 (Supreme Court of India).
- Consumer Commissions: add the forum, for example NCDRC, Revision Petition No. 1234 of 2019, decided on 12 May 2021, and the Indian Kanoon document id in `case.md`.
- Statute: the Consumer Protection Act, 2019, section 2(7). Rule: the Consumer Protection (E-Commerce) Rules, 2020, rule 4(5).

## 6. What to record

For each authority in `case.md`: the proposition it supports, court, date, citation, paragraph, the URL and capture date it was read from, whether later cases changed it, and how its facts differ. If any field is blank, the authority is not used.
