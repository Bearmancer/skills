# Case law and law lookup

Use this when the grounds of a letter or complaint rest on a past judgment, or when a section number must be checked. A judgment is cited only after its text has been read and its facts, holding and date checked against the user's case.

Contents: 1 Sources, 2 Reading an Act, 3 Finding and reading a case, 4 Citation format, 5 What to record.

## 1. Sources

| Need                           | Source                                                                                                            |
| ------------------------------ | ----------------------------------------------------------------------------------------------------------------- |
| Statute text                   | indiacode.gov.in, the official Act repository                                                                     |
| Text of record                 | the Gazette, egazette.gov.in, when currency is disputed                                                           |
| Judgments, citations, cited-by | indiankanoon.org                                                                                                  |
| Rules, regulations, directions | the regulator's own site: trai.gov.in, rbi.org.in, dgca.gov.in, irdai.gov.in, sebi.gov.in, consumeraffairs.gov.in |
| Live case status               | services.ecourts.gov.in; captcha, so a human step                                                                 |

Read one Act or one section for the case at hand. India Code's terms allow personal, non-commercial use and forbid bulk harvesting, so no collection is crawled and no site is mapped for download.

## 2. Reading an Act

1. Use the Act's exact title. Titles collide across states, so confirm it is the central Act.
2. Check the text's first lines before citing: `# The <Title>, <year>`, the Act number, an "As on" date. A state notification, a stub or an error page is not the Act.
3. Section bodies sit in numbered paragraphs and in the Schedule. Look for a phrase from the rule, e.g. "three years", rather than an article number, and read the entry you land in.
4. Save the Act text in the case folder under `sources/` with its URL and date, then answer every later section question from that file.
5. If currency is the question, not merely wording, check the Act's amendment history and the Gazette. India Code states its own text is not a substitute for the Gazette.

`law-map.md` section 7 lists old-to-new code mappings already read against both texts. For a mapping not listed, find the new section by reading the new Act for the same words, then confirm the pairing in a published comparison table; a section-finder website is a pointer, not a source.

## 3. Finding and reading a case

1. State the proposition the case is meant to support, in one sentence, using the user's facts.
2. Search with the legal question and the facts, not a case name from memory. Restrict the forum on Indian Kanoon with `doctypes:<consumer|supremecourt|delhi|…>`. Prefer the Supreme Court and the user's own High Court; for consumer matters add the NCDRC and the relevant State Commission.
3. Open `indiankanoon.org/doc/<id>/` and read the judgment in full. Confirm court and bench, date, facts, the question decided, the holding, and the number of judges. Some individual documents are withheld from readers; when one will not open, find another judgment rather than working around it.
4. Check it is still good law: read the "Cited by" list, search for later judgments that overrule or distinguish it, and read any from a larger bench.
5. Check the facts are close to the user's. Where they differ on a point the company will raise, write that in `case.md`.
6. A case known only from a news article, blog, summary or snippet is not cited: read the judgment or drop it.
7. Before a criminal reference, confirm which Act applied on the date of the act: conduct before 1 July 2024 is judged under the IPC, CrPC and Evidence Act. Read such a case as it is and add the Sanhita number in brackets only after reading it in the new Act.

A company letter rarely needs more than one or two authorities. Statute, regulation and the company's own clause carry it; a judgment is added for a point the company will contest, such as the consumer definition, an arbitration clause or the standard for deficiency in service.

## 4. Citation format

- Reporter: (2020) 5 SCC 123, or AIR 2020 SC 1234, or 2020 (4) SCALE 56.
- Without a reporter: Party v Party, Civil Appeal No. 123 of 2020, decided on 4 March 2021 (Supreme Court of India).
- Consumer Commissions: add the forum, for example NCDRC, Revision Petition No. 1234 of 2019, decided on 12 May 2021.
- Statute: the Consumer Protection Act, 2019, section 2(7). Rule: the Consumer Protection (E-Commerce) Rules, 2020, rule 4(5).
- Quote at most one operative sentence, with its paragraph number.

## 5. What to record

For each authority in `case.md`: the proposition it supports, court, date, citation, paragraph, the URL and date it was read from, whether later cases changed it, and how its facts differ. If any field is blank, the authority is not used.
