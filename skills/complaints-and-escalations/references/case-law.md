# Case law and law lookup

How to read an Act or a judgment well enough to cite it. A judgment is cited only after its text has been read and its facts, holding and date checked against the user's case.

Contents: [sources](#sources), [reading an Act](#reading-an-act), [finding and reading a case](#finding-and-reading-a-case), [citation format](#citation-format).

## Sources

| Need                           | Source                                                                                                                        |
| ------------------------------ | ----------------------------------------------------------------------------------------------------------------------------- |
| Statute text                   | the ministry's or regulator's own copy; `indiacode.gov.in`, the official Act repository, opened by the user                   |
| Text of record                 | the Gazette, `egazette.gov.in`, for the words as enacted                                                                      |
| Judgments, citations, cited-by | `indiankanoon.org`                                                                                                            |
| Rules, regulations, directions | the regulator's own site: `trai.gov.in`, `rbi.org.in`, `dgca.gov.in`, `irdai.gov.in`, `sebi.gov.in`, `consumeraffairs.gov.in` |
| Live case status               | `services.ecourts.gov.in`; the user does this step                                                                            |

India Code's terms allow personal, non-commercial use and forbid automated access without written permission. So read the Gazette or the ministry's copy yourself, and ask the user to open India Code and paste the section when only it has the current text.

## Reading an Act

1. Use the Act's exact title. Titles collide across states, so confirm it is the central Act.
2. Check the first lines before citing: the title and year, the Act number, an "As on" date. A state notification, a stub or an error page is not the Act.
3. Section bodies sit in numbered paragraphs and in the Schedule. Search for a phrase from the rule, such as "three years", rather than an article number, and read the entry you land in.
4. Save the text in the case folder under `sources/` with its URL and date, and answer every later section question from that file.
5. When the question is currency and not only wording, check the Act's amendment history against the amending Acts in the Gazette.

To translate an old section that the [old-to-new table](law-map.md#old-to-new-codes) lacks, find the same words in the new Act, then confirm the pair in a published comparison table. A section-finder website is a pointer, not a source.

## Finding and reading a case

1. State the proposition the case must support, in one sentence, using the user's facts.
2. Search with the legal question and the facts, not a case name from memory. Restrict the forum on Indian Kanoon with `doctypes:<consumer|supremecourt|delhi|…>`. Prefer the Supreme Court and the user's own High Court; for a consumer matter add the NCDRC and the relevant State Commission.
3. Open `indiankanoon.org/doc/<id>/` and read the judgment in full. Confirm the court and bench, the number of judges, the date, the facts, the question decided and the holding. When a document will not open, find another judgment.
4. Check it is still good law: read the "Cited by" list, search for later judgments that overrule or distinguish it, and read any from a larger bench.
5. Compare its facts with the user's. Where they differ on a point the company will raise, write that in `case.md`.
6. Drop a case known only from a news article, blog, summary or snippet, unless you can read the judgment.
7. Before a criminal reference, confirm [which code applies](law-map.md#old-to-new-codes): the offence by the date of the act, procedure and evidence by the date of the proceeding. Read an older case as it is, and add the new section number in brackets only after reading it in the new Act.
8. Fill a row of the Authorities table in `case.md`. An authority with an empty cell is not used.

A company letter rarely needs more than one or two authorities. Statute, regulation and the company's own clause carry it; add a judgment for a point the company will contest, such as the consumer definition, an arbitration clause or the standard for deficiency in service.

## Citation format

- **Reporter:** (2020) 5 SCC 123, or AIR 2020 SC 1234, or 2020 (4) SCALE 56.
- **Without a reporter:** Party v Party, Civil Appeal No. 123 of 2020, decided on 4 March 2021 (Supreme Court of India).
- **Consumer Commission:** add the forum, for example NCDRC, Revision Petition No. 1234 of 2019, decided on 12 May 2021.
- **Statute:** the Consumer Protection Act, 2019, section 2(7). **Rule:** the Consumer Protection (E-Commerce) Rules, 2020, rule 4(5).
- Quote at most one operative sentence, with its paragraph number.
