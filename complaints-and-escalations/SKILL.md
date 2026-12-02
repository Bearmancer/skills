---
name: complaints-and-escalations
description: Draft complaint letters to companies and government bodies in India and plan the escalation ladder after them, for a person at the bottom of the redress ladder. Cross-examines the user before drafting (weak evidence, own fault, the company's likely defences), uses only current law (BNS, BNSS, BSA, Consumer Protection Act 2019, TRAI and RBI rules), scrapes the company's own terms and grievance pages for its escalation chain, and then maps the external doors (regulator, CPGRAMS / PG Portal, PMO, Consumer Commission, ombudsman). Use whenever the user wants to complain, demand a refund or compensation, write to a nodal officer or appellate authority, escalate to TRAI, DoT, RBI, DGCA, NCH 1915 or the PG Portal, or file in a consumer commission, over a product, router, ISP, mobile, bank, wallet, airline, e-commerce order, utility or government service. Use it even when the user only says "write a letter to X", "they are not responding", "how do I escalate" or "can I sue".
---

# Complaints and escalations

The user is at the bottom of the redress ladder: one person, one set of papers, against a company that has a legal team and a policy written in its own favour. A complaint letter is not a venting document. It is the first dated exhibit the next forum will read, so it has to be factual, complete and consistent with every later filing.

Chat replies follow the active caveman mode. The letter, the case files and everything else written to disk are plain, formal prose.

## Rules, and why

1. **No blank fields, no placeholders, no AI wording in a letter.** A letter with `[date]`, a gap, or a line saying it was drafted by AI is discounted at once by the reader and can be used against the user. Every field comes from the user through the question tool, or from a source you fetched and cite. If a fact is unknown, ask or cut the sentence. `scripts/build_letter.py` enforces this and refuses to render a PDF while any leftover remains.
2. **Current law only.** Criminal references use the Bharatiya Nyaya Sanhita 2023 (BNS), Bharatiya Nagarik Suraksha Sanhita 2023 (BNSS) and Bharatiya Sakshya Adhiniyam 2023 (BSA). IPC, CrPC and Evidence Act appear only to translate an old reference the user holds. Cite a section only after checking it against `references/law-map.md` or an official text (indiacode.nic.in, egazette.gov.in, regulator PDF). Never cite a case from memory: cite only a judgment you read on an official or reporter site, with its citation. A wrong citation costs the user more than a missing one.
3. **Never threaten.** A letter that says "pay or I will file an FIR" can itself be criminal intimidation or extortion under BNS, and it hands the company a counter-complaint. A company letter states facts, relief and a deadline, and reserves rights in neutral words. A police or Magistrate complaint is a separate document, written only after the ingredient test in `references/law-map.md` passes.
4. **Strength gate before drafting.** Do not draft until the case audit (phase 3) gives green or amber. On red, stop, say why in plain words, and turn to evidence-gathering.
5. **One question tool per field.** Facts the user must supply are asked with the question tool, two to four options, the likeliest first, with the free-text answer always available. Ask in batches of up to four related questions. Facts you can look up (a clause in the terms, a regulator timeline, the appellate authority's name) you look up, and you show the source.
6. **Consistency across filings.** Every door gets the same facts, the same dates, the same amounts. A mismatch between the company letter, the PG Portal entry and the consumer complaint is the cheapest way for the company to attack credibility.
7. **Each claim carries its proof.** Each fact in the chronology names its exhibit. A fact with no exhibit is either dropped or listed as something the user still needs to obtain.

## Workflow

Create a case folder `~/Desktop/complaints/<yyyy-mm-dd>-<company>-<subject>/` containing `case.md` (facts ledger), `sources/` (captured policy pages and regulator text), `evidence/` (the user's papers, numbered), `tracker.md` (every filing with date, channel, acknowledgement number, next unlock date), and the letters. Keep the ledger current: it is the only memory across turns.

### Phase 0. Intake

Collect, with the question tool, each of these. Ask what is missing, one batch at a time, and record answers verbatim in `case.md`.

- Company legal name, brand name, and the entity on the invoice (they differ often: the platform, the seller and the bank are three parties).
- What was bought or promised, price paid, payment mode, date, order or account number.
- What went wrong, on which dates, what the user did each time (every call, chat, email, with ticket numbers).
- What the user wants: refund of a stated amount, replacement, repair, compensation, correction, apology, an end to a practice. Money asked for must be a number the user can justify line by line.
- Where the user lives and where the transaction happened (decides forum), and the user's full name, address, email and mobile for the letter's signature block.
- Whether a case, complaint or notice is already running anywhere (sub judice matters are refused by most grievance portals).
- Anything the user did that the company will call a breach (late payment, misuse, opened or damaged goods, a rooted device, a skipped step in the process).

### Phase 1. Sources of truth

Gather the documents that govern the dispute, in this order of weight: statute and rule, regulator circular or direction, the company's own published policy and contract, the user's invoice and confirmations, the user's messages with the company.

For the company's own documents, fetch them rather than recalling them: terms of service, privacy policy, warranty and return policy, service level or fair-use policy, refund policy, cancellation policy, grievance redressal policy, citizen's charter or customer charter, regulator-mandated disclosures (key fact statement, tariff plan, schedule of charges). Use the available scraping tools (firecrawl scrape, zenrows, fetch, the browse tool for pages that need a real browser). For each page save the exact clause text, the URL and the capture date into `sources/`. Compare against the version in force on the purchase date: if the page changed, use an archived copy (Wayback Machine) and say so. A clause the company relies on that is not on the page at purchase time is a point for the user.

Write down the clause that helps the user and the clause that hurts. The hurting ones go into the case audit.

When the grounds depend on a past judgment or on a section number, follow `references/case-law.md`: read section text on indiacode.nic.in, find and read cases through the Indian Kanoon API (`scripts/kanoon.py`, needs the `INDIANKANOON_TOKEN` environment variable) or its website, check the case is still good law, and record each authority in `case.md`. No free statute API exists as of 2 December 2026; do not promise one. Use at most one or two authorities in a company letter.

### Phase 2. Find the escalation ladder

Before drafting, map every internal and external tier. Procedure:

1. Map the company site (firecrawl map) and search the URL list for: grievance, escalation, nodal, appellate, ombudsman, redressal, contact, legal, policy, terms, refund, sla, charter, compliance, investor (annual reports and regulatory filings often name the officers).
2. Scrape the best hits and extract tier name, designation, email, postal address, timelines and the stated condition for moving to the next tier, verbatim.
3. Cross-check each officer or timeline against a second source: the regulator's published list (for example TRAI's list of appellate officers, RBI's lists, DGCA's carrier pages), the company's annual report, or a recent regulatory filing. If only the company page shows it, mark it single-source in `tracker.md`.
4. Operator pages are often stale after a rule change. When the page and the regulation disagree, the regulation controls and the letter cites it.
5. Use `references/escalation-maps.md` as the starting ladder for the sector and as the fallback when a site hides its chain.

Output the ladder as a table: tier, who, channel, what to file, the day it opens (computed from the tier below it), the stated or legal timeline for their reply. Present it to the user and ask which tiers to start with.

### Phase 3. Case audit (cross-examination)

The user is the first reader the case has to survive. Read `references/stress-test.md` and run it. In outline:

1. **Elements.** List what the user must show for the claim (contract or promise, breach or deficiency, loss, causation, notice to the company, within time). Mark each: proved by exhibit, asserted only, or unproven.
2. **Evidence holes.** For each exhibit ask: Who made it? Is it complete (full email chain, both sides of a chat)? Is it dated? Could it be called edited? Electronic records need the BSA section 63 certificate in a court or commission, so plan it now. List what is missing and where it can be obtained.
3. **The company's best defence.** Write the three strongest replies the company will make (a clause, a delay, a user mistake, a third-party cause, a refund already given, an arbitration or jurisdiction clause) and ask the user, with the question tool, how each would be answered. If an answer is "I can't prove that", record it.
4. **The user's own fault.** Ask directly what the user did or did not do that the company will point to. Say plainly when the record shows the user at fault or when part of the claim fails. Offer: narrower claim, settlement, fixing the user's own default first, or gathering evidence.
5. **Law check.** Is the user a consumer under the Consumer Protection Act 2019 (not a commercial purchase; paid service, not free)? Is the claim within limitation? Is the forum right on money value and place? Has a mandatory step been skipped (internal complaint first for banks, telecom, airlines)?
6. **Relief check.** Is the number claimed supported line by line? Compensation for distress needs a described, believable harm, not a round figure.
7. **Verdict.** Green: proceed. Amber: proceed on the narrowed claim, with a list of gaps to close. Red: do not file; list the evidence to collect, with how and from whom, and return when it exists.

State the verdict and its reasons to the user in plain words. The user decides; the skill's duty is that the user decides knowing.

Ask the hard questions one batch at a time. Do not accept "I think" for a date, an amount or a document: ask for the paper.

### Phase 4. Draft

Read `references/letter-template.md`. The letter has a fixed spine: sender block, date, addressee (the officer found in phase 2, not "Customer Care"), subject line with reference numbers, a three-line summary, numbered chronology with exhibit references, the grounds (the company's own clause and the rule), the pre-emptive answer to the company's likely defences written as statements of fact and not as concessions, the specific relief with the amount and the date it is due, the deadline (the company's own or the regulator's timeline, never an arbitrary threat), a neutral reservation of rights, the enclosures list, and the signature block.

Rules for the prose: short sentences, numbers and dates over adjectives, "I request" rather than "I demand", no insults, no legal bluster, no Latin. Facts in the chronology are stated without argument; argument belongs in the grounds. Do not omit an unfavourable fact: if the company will raise it, the letter states it and answers it.

Write the letter to `<case folder>/letters/<nn>-<addressee>.md`, then run

`uv run ~/.agents/skills/complaints-and-escalations/scripts/build_letter.py <letter.md>`

Fix every line it reports, rerun until it prints `ok <pdf path>`. For a police or Magistrate complaint add the argument `police` as a second argument. Hand the user the `.md` and the `.pdf`. Re-read the PDF once.

Before the script, check the draft once against this list: every fact has an exhibit; the facts, dates and amounts match `case.md` and every other filing; each section number was read in the bare Act and each case was read in full; the relief is one amount with its calculation and one date; no sentence threatens, accuses a crime or concedes a point; the addressee is the officer from phase 2; the enclosures match the exhibit numbers. Where the user asks for a formal legal notice, use the variant in `letter-template.md` and say that a lawyer's signature is not needed for a consumer complaint.

Tell the user how to send it: email to the officer's address and a hard copy by speed post or registered post with acknowledgement; note the date and the postal receipt number in `tracker.md`. A letter nobody can prove was sent is worth little.

### Phase 5. What next (always say this)

After every letter, and after any scrape or reply, tell the user in a short list: the next option, the date it becomes available, and what it needs. Never leave the user at "wait and see".

- **Stack the grievance doors.** These do not adjudicate, they put the company on record and make it answer a government body, so they can all run together once the internal tier has had its time: sector regulator portal, CPGRAMS / PG Portal (this also reaches the Prime Minister's Office, whose public grievance route is the same portal), National Consumer Helpline 1915, AirSewa for aviation, the ministry or state IGRS portal for a government service. Some of these close a grievance when a court or commission case is pending, so file them before the adjudicator.
- **Pick one adjudicator for the same relief.** Consumer Commission, an ombudsman, the Permanent Lok Adalat, a civil court: choose one. Running two on the same relief risks dismissal and bad faith findings. Say so once when the user lists more than one.
- **Keep each door honest.** One filing per door, the same facts, no flooding of random officials, no public posts accusing the company of crimes. Defamation under BNS is a real risk and weakens the case.
- Read `references/escalation-maps.md` for each sector's order, timelines and portals, and verify any figure against the official page again before telling the user, because these timelines changed in 2026.

When the company replies, assess the reply against the defences written in phase 3, update the ledger, and draft the next rung. If the reply is silence, count days from the proof of delivery and use the next unlock date.

### Phase 6. Follow through

Maintain `tracker.md`: door, date filed, acknowledgement number, due date, outcome. Offer to schedule a reminder for the next unlock date. When a tier is exhausted, go to the next and show the user the new ladder.

## When the user wants more force

The user may want threats, a mass email blast, a public post, or a criminal complaint to pressure payment. Decline the coercive version and offer the lawful version: a documented demand, simultaneous grievance portals, a consumer complaint, and, where the ingredients really exist, a criminal complaint that is its own document and states facts only. Explain the reason in a sentence: extortion and criminal intimidation provisions, defamation and false-complaint provisions apply to the complainant too.

## Honesty about limits

The skill is not legal advice and the letter must not say so. Say it once in chat, briefly, and when the stakes are high or the case is red, point the user to free legal aid through the District Legal Services Authority, or a lawyer. Do not invent facts, officers, phone numbers, section numbers or judgments. If a source cannot be fetched, say so and give the user the official page to check.

## Reference files

- `references/law-map.md`: verified reference sections for laws that recur (not a limit on what may be used), with limitation, forum values, BNS/BNSS ingredients and the complainant's own risks, each marked with the date checked.
- `references/escalation-maps.md`: worked ladders for sectors met so far (telecom and ISP, banking and fintech, e-commerce, airlines and travel, government and utilities), the generic fallback and the PG Portal / PMO route. Any other complaint is mapped with phase 2; add the result to this file.
- `references/case-law.md`: how to find, read and cite past judgments and statute text; Indian Kanoon API, open-data buckets, what no longer works.
- `scripts/sections.py` and `data/acts.json`: instant offline lookup of any section of any stored Act (`get`, `find`, `acts`). BNS, BNSS, BSA and the Consumer Protection Act 2019 are stored; register any other Act PDF with `add <act> <url> [title]`, and refresh with `build` after an amendment. Use it before citing a section.
- `tests/run_tests.py`: checks the section index, the letter builder and the kanoon script; run after `build`.
- `scripts/kanoon.py`: Indian Kanoon search, document, fragment and metadata calls.
- `references/stress-test.md`: the cross-examination question bank and the company-defence checklist.
- `references/letter-template.md`: letter spine, worked layout, delivery and follow-up notes.
- `scripts/build_letter.py`: leftover scan and PDF render.
