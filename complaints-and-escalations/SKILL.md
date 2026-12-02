---
name: complaints-and-escalations
description: Draft complaint letters to companies and government bodies in India and plan the escalation ladder after them. Cross-examines the user first, cites only current law (BNS, BNSS, BSA, Consumer Protection Act 2019, TRAI and RBI rules), scrapes the company's own grievance chain, then maps the external doors (regulator, CPGRAMS, Consumer Commission, ombudsman). Use for any complaint, refund or compensation demand, "write a letter to X", "they are not responding", "how do I escalate" or "can I sue" over a product, ISP, mobile, bank, wallet, airline, order, utility or government service.
---

# Complaints and escalations

The user is one person with one set of papers against a company with a legal team. A complaint letter is the first dated exhibit the next forum reads: factual, complete, consistent with every later filing.

Chat replies follow the active caveman mode. The letter, case files and everything on disk are plain formal prose.

## Rules

1. **No blank fields, placeholders or AI wording in a letter.** The reader discounts it at once and the company can use it. Every field comes from the user (question tool) or from a source you fetched and cite. Unknown fact: ask or cut the sentence. `scripts/build_letter.py` refuses a PDF while any leftover remains.
2. **Current law only.** Criminal references use BNS, BNSS and BSA 2023. IPC, CrPC and Evidence Act appear only to translate an old reference the user holds. Cite a section only after checking `references/law-map.md` or an official text. Cite a case only after reading the judgment on an official or reporter site. A wrong citation costs more than a missing one.
3. **Never threaten.** "Pay or I will file an FIR" can be criminal intimidation or extortion under BNS and gives the company a counter-complaint. A company letter states facts, relief and a deadline, and reserves rights in neutral words. A police or Magistrate complaint is a separate document, written only after the ingredient test in `law-map.md` passes.
4. **Strength gate.** Do not draft until the phase 3 audit gives green or amber. On red, say why in plain words and turn to evidence-gathering.
5. **Ask with the question tool**: two to four options, likeliest first, free text always open, up to four related questions per batch. Look up what can be looked up (clause, regulator timeline, appellate authority) and show the source.
6. **Consistency.** Every door gets the same facts, dates and amounts. A mismatch across filings is the cheapest attack on credibility.
7. **Each fact names its exhibit.** No exhibit: drop it or list it as still to obtain.

## Workflow

Create `~/Desktop/complaints/<yyyy-mm-dd>-<company>-<subject>/` with `case.md` (facts ledger, the only memory across turns), `sources/` (captured policy and regulator text), `evidence/` (numbered papers), `tracker.md` (door, date, channel, acknowledgement number, next unlock date) and `letters/`.

### Phase 0. Intake

Ask for each item, one batch at a time, and record answers verbatim in `case.md`:

- Company legal name, brand, and the entity on the invoice (platform, seller and bank are often three parties).
- What was bought or promised, price, payment mode, date, order or account number.
- What went wrong, on which dates, what the user did each time (call, chat, email, ticket numbers).
- Desired outcome: refund of a stated amount, replacement, repair, compensation, correction, an end to a practice. Money asked for must be justifiable line by line.
- Where the user lives and where the transaction happened (decides forum); name, address, email and mobile for the signature block.
- Any case, complaint or notice already running (most portals refuse sub judice matters).
- Anything the company will call the user's breach (late payment, misuse, damaged goods, rooted device, skipped step).

### Phase 1. Sources of truth

Order of weight: statute and rule, regulator direction, the company's published policy and contract, the user's invoice and confirmations, the user's messages with the company.

Fetch the company's own documents (terms, privacy, warranty, return, refund, cancellation, service level, grievance policy, customer charter, mandated disclosures) with the available scrapers (firecrawl, zenrows, fetch, browse for pages needing a real browser). Save clause text, URL and capture date in `sources/`. Compare with the version in force on the purchase date; if the page changed, use a Wayback copy and say so. A clause the company relies on that was absent at purchase helps the user. Note the clause that helps and the clause that hurts; the hurting ones go into the audit.

When grounds depend on a judgment or section number, follow `references/case-law.md`: Firecrawl MCP only (the `firecrawl` CLI is allowed while the host has not picked up a rotated key), no API client, token or hand-built HTTP call. Check the case is still good law and record each authority in `case.md`. Use one or two authorities per company letter.

### Phase 2. Find the escalation ladder

1. Map the company site (firecrawl map); search the URLs for grievance, escalation, nodal, appellate, ombudsman, redressal, contact, legal, policy, terms, refund, sla, charter, compliance, investor.
2. Scrape the best hits; extract tier, designation, email, postal address, timeline and the stated condition for moving up, verbatim.
3. Cross-check each officer or timeline against a second source (regulator's list, annual report, regulatory filing). Single-source items are marked so in `tracker.md`.
4. Operator pages go stale. Where page and regulation disagree, the regulation controls and the letter cites it.
5. `references/escalation-maps.md` is the starting ladder per sector and the fallback when a site hides its chain.

Present the ladder as a table: tier, who, channel, what to file, the day it opens, the reply timeline. Ask which tiers to start with.

### Phase 3. Case audit

Read `references/stress-test.md` and run it: elements, evidence holes, the company's three best defences (ask the user how each is answered), the user's own fault, law check (consumer status, limitation, forum, mandatory prior steps), relief check. Do not accept "I think" for a date, amount or document: ask for the paper.

Verdict: green proceed; amber proceed on the narrowed claim with a gap list; red do not file, list the evidence to collect and from whom. State verdict and reasons plainly. The user decides, knowing.

### Phase 4. Draft

Read `references/letter-template.md` for the fixed spine and writing rules. Write `<case folder>/letters/<nn>-<addressee>.md`, then run

`uv run ~/.agents/skills/complaints-and-escalations/scripts/build_letter.py <letter.md>`

Fix every reported line and rerun until it prints `ok <pdf path>`. For a police or Magistrate complaint add `police` as second argument. Hand over the `.md` and `.pdf`; re-read the PDF once.

Before the script, check: every fact has an exhibit; facts, dates and amounts match `case.md` and every other filing; each section was read in the bare Act and each case in full; relief is one amount with its calculation and one date; no sentence threatens, accuses a crime or concedes a point; the addressee is the phase 2 officer; enclosures match exhibit numbers. A formal legal notice uses the variant in `letter-template.md`; say a lawyer's signature is not needed for a consumer complaint.

Tell the user how to send: email to the officer plus speed post or registered post with acknowledgement; record date and receipt number in `tracker.md`.

### Phase 5. What next (always say this)

After every letter, scrape or reply, list the next option, the date it opens and what it needs. Never leave "wait and see".

- **Stack grievance doors.** Sector regulator portal, CPGRAMS (reaches the PMO), NCH 1915, AirSewa, state IGRS. They put the company on record and run together after the internal tier has had its time. File them before any adjudicator, since a pending case closes some.
- **One adjudicator per relief.** Consumer Commission, ombudsman, Permanent Lok Adalat or civil court. Two on the same relief risks dismissal and bad-faith findings; say so once.
- **Keep each door honest.** One filing per door, same facts, no flooding of officials, no public posts accusing the company of crimes (defamation risk).
- Verify every timeline in `escalation-maps.md` against the official page before quoting it.

When the company replies, assess it against the phase 3 defences, update the ledger, draft the next rung. On silence, count days from proof of delivery.

### Phase 6. Follow through

Maintain `tracker.md`. Offer a reminder for the next unlock date. When a tier is exhausted, show the new ladder.

## When the user wants more force

Decline threats, mass emails, public posts and criminal complaints used as leverage. Offer the lawful version: documented demand, simultaneous grievance portals, consumer complaint, and where the ingredients exist a separate fact-only criminal complaint. Reason in one sentence: extortion, intimidation, defamation and false-complaint provisions bind the complainant too.

## Limits

Not legal advice; the letter never says so. Say it once in chat. On high stakes or a red case point to free legal aid (District Legal Services Authority) or a lawyer. Never invent facts, officers, numbers, sections or judgments. If a source cannot be fetched, say so and give the official page.

## Files

- `references/law-map.md`: verified sections, limitation, forum values, BNS/BNSS ingredients, complainant's risks, old-to-new map.
- `references/escalation-maps.md`: ladders per sector, PG Portal route, generic fallback. Add new sectors after mapping them.
- `references/case-law.md`: reading Acts and judgments through the Firecrawl MCP.
- `references/stress-test.md`: cross-examination bank.
- `references/letter-template.md`: spine, example, delivery.
- `scripts/build_letter.py`: leftover scan and PDF render. `tests/run_tests.py`: checks it.
