# Case law and law lookup

Use this when the grounds of a letter or complaint rest on a past judgment, or when a section number must be checked. A judgment is cited only after its text has been read from a source below and its facts, holding and date checked against the user's case.

Contents: 1 What is available, 2 Procedure for a case, 3 Indian Kanoon API, 4 Section lookup, 5 Free bulk sources, 6 Citation format, 7 What to record.

## 1. What is available (checked 2 December 2026)

| Need | Source | Cost | Notes |
| --- | --- | --- | --- |
| Search and read judgments, citations, cited-by graph | Indian Kanoon API, api.indiankanoon.org | Prepaid: search Rs 0.50, document Rs 0.20, fragment Rs 0.05, metadata Rs 0.02; Rs 500 free on signup; non-commercial use Rs 10,000 a month after site approval | Needs a token. Script: `scripts/kanoon.py` |
| Read a judgment without a token | indiankanoon.org website, sci.gov.in, the High Court's own site, NCDRC's site | free | Browse with the scraping tools; screenshot or save the page with its URL and date |
| Bulk Supreme Court and High Court judgments | AWS Open Data, buckets `indian-supreme-court-judgments` (1950 to 2025) and `indian-high-court-judgments` (25 courts), region ap-south-1, `aws s3 ls --no-sign-request`; metadata in parquet | free, CC-BY-4.0 | For analysis, not for quick lookup; prefer tar and parquet prefixes |
| Statute text | indiacode.nic.in, egazette.gov.in | free | No official API. The free IndiaCode JSON API run by eCourtsIndia answered "gone" on 2 December 2026 |
| Statute sections with old to new mapping and case links | eCourtsIndia Acts and Sections API | paid credits; Rs 200 free on signup | Court-case endpoints at webapi.ecourtsindia.com need a Bearer token. Treat the Gazette as the authority |
| Case status of a live case | services.ecourts.gov.in (CNR number) | free, captcha | Human step |
| DPDP Act, IT Act, Aadhaar Act as open data | NyayKosh (NeGD), Law as Code | free | Covers a few digital laws only |

No free full-corpus statute API is known to exist. Official text is read from indiacode.nic.in or the Gazette PDF, and the section number is copied from that page.

## 2. Procedure for a case

1. State the proposition the case is meant to support, in one sentence, using the user's facts.
2. Search with the legal question and the facts together, not the case name from memory. Prefer Supreme Court and the user's own High Court; for consumer matters add NCDRC and the State Commission.
3. Read the full judgment. Confirm: court and bench, date, the facts, the question decided, the holding, and whether it is a majority, per curiam or a bench of two.
4. Check it is still good law: open the cited-by list, search for later judgments that "overrule", "distinguish" or "not followed" and read the ones from a larger bench.
5. Check that the facts are close to the user's. If they differ on a point the company will raise, say so in `case.md`.
6. Cite it with court, date and a reporter citation (section 6), and quote at most one operative sentence. Put the paragraph number in the letter.
7. A case found only through a search snippet, a blog or a summary is not cited. Drop it or read the judgment.
8. Before a criminal reference, confirm which Act applied on the date of the act: offences before 1 July 2024 are judged under IPC, CrPC and the Evidence Act; cases decided under them are still read, with the BNS, BNSS or BSA number added in brackets from the bare Act.

A company letter rarely needs more than one or two authorities. Statute, regulation and the company's own clause carry the letter; a judgment is added for a point the company will contest, such as the consumer definition, an arbitration clause or a deficiency standard.

## 3. Indian Kanoon API

Endpoints, read 2 December 2026 at api.indiankanoon.org/documentation: `/search/?formInput=<query>&pagenum=<n>` (pages start at 0, `maxpages` returns several pages in one call and bills only the pages returned), `/doc/<docid>/`, `/origdoc/<docid>/` (court copy), `/docfragment/<docid>/?formInput=<query>`, `/docmeta/<docid>/`. Header `Authorization: Token <token>`; JSON or XML by the `Accept` header; a bad token answers 403. Search filters used by public clients: `doctypes`, `fromdate` and `todate` (DD-MM-YYYY), `title`, `cite`, `author`, `bench`, `sortby`, `maxcites`.

Token: create one on the API site and set the user-scope environment variable `INDIANKANOON_TOKEN`. Never write the token into a case file or a repository.

```
uv run ~/.agents/skills/complaints-and-escalations/scripts/kanoon.py search "deficiency in service broadband refund consumer commission" 1
uv run ~/.agents/skills/complaints-and-escalations/scripts/kanoon.py meta <docid>
uv run ~/.agents/skills/complaints-and-escalations/scripts/kanoon.py frag <docid> "deficiency"
uv run ~/.agents/skills/complaints-and-escalations/scripts/kanoon.py doc <docid>
```

Run `meta` first to confirm court and date for 2 paise, then `frag`, then `doc` only for the cases that will be cited. The script was written from the published documentation and public client behaviour; if a call fails with an unexpected status, read the documentation page again before changing the script.

## 4. Section lookup

1. Open the Act on indiacode.nic.in and read the section text. Copy the number and heading.
2. For an old reference, read `law-map.md` section 7. For one not listed, search the old section on the Ministry of Home Affairs comparison tables or a section-finder and then confirm the new number in the bare Act. Section finders are a pointer, not a source.
3. If the Act was amended, read the amended text and its date. If a rule or regulation applies, read the regulator's current PDF.
4. Record the URL, the section and the capture date in `sources/`.

## 5. Free bulk sources

For pattern questions ("how often do Commissions award compensation for broadband outage?") download the parquet metadata from the open-data buckets and query with DuckDB. The metadata names court, date and title; the text is in the PDFs. Treat any outcome statistic as a lead, and confirm by reading the judgments.

## 6. Citation format

- Supreme Court Cases: (2020) 5 SCC 123. AIR: AIR 2020 SC 1234. SCALE: 2020 (4) SCALE 56.
- Without a reporter: Party v Party, Civil Appeal No. 123 of 2020, decided on 4 March 2021 (Supreme Court of India).
- Consumer Commissions: add the forum, for example NCDRC, Revision Petition No. 1234 of 2019, decided on 12 May 2021, and the Indian Kanoon document id in `case.md`.
- Statute: the Consumer Protection Act, 2019, section 2(7). Rule: the Consumer Protection (E-Commerce) Rules, 2020, rule 4(5).

## 7. What to record

For each authority in `case.md`: the proposition it supports, court, date, citation, paragraph, how it was read (source and capture date), whether later cases changed it, and how its facts differ. If any field is blank, the authority is not used.
