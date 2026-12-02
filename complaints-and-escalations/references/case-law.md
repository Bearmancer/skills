# Case law and law lookup

Use this when the grounds of a letter or complaint rest on a past judgment, or when a section number must be checked. A judgment is cited only after its text has been read and its facts, holding and date checked against the user's case. All lookups go through the Firecrawl MCP (`firecrawl_search`, `firecrawl_scrape`, `firecrawl_map`) or the `firecrawl` CLI. No API client, no token and no hand-built HTTP call.

Contents: 1 Sources, 2 Reading an Act, 3 Finding and reading a case, 4 Cost and key, 5 Citation format, 6 What to record.

## 1. Sources (checked 2 December 2026)

| Need | Source | How |
| --- | --- | --- |
| Statute text, official | indiacode.gov.in (replaced indiacode.nic.in in 2026) | `firecrawl_search` with `site:indiacode.gov.in <Act name>` returns the Act page and a full-text bitstream URL; scrape it |
| Text of record, as published | egazette.gov.in PDFs | `firecrawl_scrape` the PDF URL when a section must be checked against the Gazette |
| Judgments, citations, cited-by | indiankanoon.org | `firecrawl_search` for the legal question; `firecrawl_scrape` of `indiankanoon.org/search/?formInput=<query>+doctypes:<type>` and of `indiankanoon.org/doc/<id>/` |
| Rules, regulations, directions | the regulator's own site (trai.gov.in, rbi.org.in, dgca.gov.in, consumeraffairs.gov.in) | `firecrawl_search`, then scrape the PDF |
| Live case status | services.ecourts.gov.in | captcha: a human step |

The India Code terms allow personal, non-commercial use and forbid automated bulk harvesting. Read one Act, one section or one page for the case at hand; never crawl a collection or map the site for bulk download.

Not used: the Indian Kanoon paid API, the eCourtsIndia API and its former free IndiaCode API (answers "gone"), local copies of Act PDFs. They add a key or a parser to maintain and were dropped on the owner's ruling to use MCP only.

## 2. Reading an Act

1. Search: `firecrawl_search` query `site:indiacode.gov.in <full Act name and year> <section topic>`. The hits include the Act page `indiacode.gov.in/act/<uuid>/sections` and a `.../server/api/core/bitstreams/<id>/content` URL that holds the whole Act as markdown with each section as a bold heading (`**69\. Limitation period.**—(1) ...`).
   - Confirm the bitstream is the Act before trusting it: check the title in the first lines. A search for the Bharatiya Nyaya Sanhita returned a bitstream that was a Government of Goa Home Department notification, not the Act (2026-12-02).
   - `/act/<uuid>/sections` is only a heading index. Scraping the Consumer Protection Act page returned 3,744 characters ending at "Section 2 Definitions." and no s.69; the full text came only from the bitstream URL (139,307 characters, s.69 verbatim). Use the index to find a section title, the bitstream to read it.
2. Scrape the bitstream URL with `onlyMainContent`. For a long Act, scrape once and keep the result in the case folder under `sources/` with the URL and the date; search that file for the section number instead of scraping again.
3. Copy the section number, heading and the exact words. Read the whole section including its provisos and sub-sections, not the snippet.
4. If the question is whether text is current, check the Act page's amendment history and the Gazette. India Code states its own text is not a substitute for the Gazette.
5. Record the URL, section and capture date in `sources/`.

For an old reference, `law-map.md` section 7 lists mappings already read against both texts. For one not listed, find the new section by reading the new Act's text for the same words, then confirm the pairing in a published comparison table; a section-finder website is a pointer, not a source.

## 3. Finding and reading a case

1. State the proposition the case is meant to support, in one sentence, using the user's facts.
2. Search with the legal question and the facts, not a case name from memory. `firecrawl_search` for the question; then `firecrawl_scrape` an Indian Kanoon search URL, adding `doctypes:<consumer|supremecourt|delhi|...>` to restrict the forum. Prefer the Supreme Court and the user's own High Court; for consumer matters add NCDRC and the State Commission.
3. Scrape the judgment page `indiankanoon.org/doc/<id>/` and read it in full. Confirm: court and bench, date, facts, the question decided, the holding, and whether the bench was one judge, two or larger.
4. Check it is still good law: the judgment page lists "Cited by" documents; search for later judgments that overrule, distinguish or do not follow it, and read any from a larger bench.
5. Check the facts are close to the user's. If they differ on a point the company will raise, write that in `case.md`.
6. Cite with court, date and reporter citation (section 5), give the paragraph number, and quote at most one operative sentence.
7. A case known only from a news article, blog, summary or search snippet is not cited: drop it or read the judgment.
8. Before a criminal reference, confirm which Act applied on the date of the act: conduct before 1 July 2024 is judged under the IPC, CrPC and Evidence Act. Read such cases as they are and add the BNS, BNSS or BSA number in brackets after reading it in the new Act.

A company letter rarely needs more than one or two authorities. Statute, regulation and the company's own clause carry it; a judgment is added for a point the company will contest, such as the consumer definition, an arbitration clause or the deficiency standard.

## 4. Cost and key

- Every Firecrawl call spends credits. Search is cheap; a scrape of a full Act as a PDF-derived page is not (one Act read plus five small calls cost 49 credits on 2 December 2026). Scrape one Act once, save it, and search the saved file.
- Check the pool before a research session: `uv run ~/.agents/skills/research-rigorously/rr.py keys --service firecrawl --usage`.
- The MCP holds the key it started with. After a rotation (`rr keys --service firecrawl --set <account>`), restart OpenCode. In the meantime run the CLI through the rotated key: `uv run ~/.agents/skills/research-rigorously/rr.py keys --service firecrawl --run firecrawl scrape <url> --only-main-content`.
- When a call answers "Insufficient credits", stop, rotate or report it; do not retry with other parameters.

## 5. Citation format

- Supreme Court Cases: (2020) 5 SCC 123. AIR: AIR 2020 SC 1234. SCALE: 2020 (4) SCALE 56.
- Without a reporter: Party v Party, Civil Appeal No. 123 of 2020, decided on 4 March 2021 (Supreme Court of India).
- Consumer Commissions: add the forum, for example NCDRC, Revision Petition No. 1234 of 2019, decided on 12 May 2021, and the Indian Kanoon document id in `case.md`.
- Statute: the Consumer Protection Act, 2019, section 2(7). Rule: the Consumer Protection (E-Commerce) Rules, 2020, rule 4(5).

## 6. What to record

For each authority in `case.md`: the proposition it supports, court, date, citation, paragraph, the URL and capture date it was read from, whether later cases changed it, and how its facts differ. If any field is blank, the authority is not used.
