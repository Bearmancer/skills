---
name: complaints-and-escalations
description: "Drafts Indian consumer complaint, refund demand, grievance and escalation letters to a company, its grievance, nodal or appellate officer, a regulator, CPGRAMS, an ombudsman, the Consumer Commission or the police, and renders them to PDF. Use when the user says complaint letter, refund, not refunding, money back, escalate, grievance officer, nodal officer, appellate authority, ombudsman, consumer forum, consumer commission, CPGRAMS, legal notice, or names a company that cheated or wronged them. Do NOT use for business-to-business disputes, drafting contracts, or complaints outside India."
license: CC-BY-4.0
metadata:
    author: Lance
    version: 1.1.0
---

# Complaints and escalations

The user is one person with one set of papers against a company with a legal team. A complaint letter is the first dated exhibit the next forum reads: factual, complete, consistent with every later filing.

Chat replies follow the active caveman mode. The letter, case files and everything on disk are plain formal prose.

## Rules

1. **No blank fields, placeholders or AI wording in a letter:** the reader discounts it and the company can use it. Every field comes from the user (question tool) or a source you read and cite; for an unknown fact, ask or cut the sentence. `scripts/build_letter.py` refuses a PDF while any leftover remains.
2. **Current law only.** Criminal references use BNS, BNSS and BSA 2023; IPC, CrPC and Evidence Act appear only to translate an old reference the user holds. Cite a section only after checking `references/law-map.md` or an official text, a case only after reading the judgment on an official or reporter site: a wrong citation costs more than a missing one.
3. **Never threaten.** "Pay or I will file an FIR" can be criminal intimidation or extortion under BNS and gives the company a counter-complaint. A company letter states facts, relief and a deadline and reserves rights in neutral words. A police or Magistrate complaint is a separate document, written only after the ingredient test in `law-map.md` passes.
4. **Strength gate.** Draft only after the phase 3 audit gives green or amber; on red, say why plainly and turn to evidence-gathering.
5. **Ask with the question tool**: two to four options, likeliest first, free text always open, up to four related questions per batch. Look up what can be looked up (clause, regulator timeline, appellate authority) and show the source. When the host has no question tool, ask the same questions as a numbered list in chat, the same batch at a time.
6. **Consistency.** Every door gets the same facts, dates and amounts: a mismatch across filings is the cheapest attack on credibility.
7. **Each fact names its exhibit.** No exhibit: drop it or list it as still to obtain.

## Starting or resuming a case

- **New case:** create `~/Desktop/complaints/<yyyy-mm-dd>-<company>-<subject>/` with `case.md` (copy of `assets/case-template.md`), `sources/` (captured policy and regulator text), `evidence/` (numbered papers), `tracker.md` (copy of `assets/tracker-template.md`) and `letters/`. `case.md` is the only memory across turns.
- **Existing case** (a later turn or a new session, when the folder already exists): read `case.md` and `tracker.md` before anything else, answer from them, and do not ask again what they already record. Ask only for what is marked unknown or listed under Gaps. Write every new fact into `case.md` in the turn it is learned.

## Workflow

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

The company's own documents (terms, privacy, warranty, return, refund, cancellation, service level, grievance policy, customer charter, mandated disclosures). Save clause text, URL and capture date in `sources/`. Compare with the version in force on the purchase date; if the page changed, use an archived copy and say so. A clause the company relies on that was absent at purchase helps the user. Note helping and hurting clauses; the hurting ones go into the audit.

When grounds depend on a judgment or section number, find sources per `references/case-law.md`, check the case is still good law, and record each authority in `case.md`. One or two authorities per company letter.

### Phase 2. Find the escalation ladder

1. Find the company's pages on grievance, escalation, nodal, appellate, ombudsman, redressal, contact, legal, policy, terms, refund, sla, charter, compliance, investor.
2. From the best pages, take tier, designation, email, postal address, timeline and the stated condition for moving up, verbatim.
3. Cross-check each officer or timeline against a second source (regulator's list, annual report, regulatory filing). Single-source items are marked so in `tracker.md`.
4. Operator pages go stale. Where page and regulation disagree, the regulation controls and the letter cites it.
5. `references/escalation-maps.md` is the starting ladder per sector and the fallback when a site hides its chain.

Present the ladder as a table: tier, who, channel, what to file, the day it opens, the reply timeline. Ask which tiers to start with.

### Phase 3. Case audit

Read `references/stress-test.md` and run it: elements, evidence holes, the company's three best defences (ask the user how each is answered), the user's own fault, law check (consumer status, limitation, forum, mandatory prior steps), relief check. Never accept "" for a date, amount or document: ask for the paper.

Verdict: green proceed; amber proceed on the narrowed claim with a gap list; red do not file, list the evidence to collect and from whom. State verdict and reasons plainly; the user decides, knowing. Record the verdict and the user's decision in `case.md`.

### Phase 4. Draft

Read `references/letter-template.md` for the fixed spine and writing rules. Write `<case folder>/letters/<nn>-<addressee>.md`, then run the script from this skill's base directory. The loader names that directory when the skill is loaded (the line "Base directory for this skill"); use it and never guess a home-directory path:

`py -3.15 <base directory>/scripts/build_letter.py <letter.md>`

It needs Python 3.15 with reportlab, installed once with `py -3.15 -m pip install reportlab` (a project that must run on Python 3.13 installs it with `uv pip install --python 3.13 reportlab`).

Fix every reported line and rerun until it prints `ok <pdf path>`. For a police or Magistrate complaint add `police` as second argument. The PDF step runs on Windows only: `build_letter.py` loads the Nirmala fonts from the Windows fonts folder. Hand over the `.md` and `.pdf`, then open the PDF once with the host's PDF reading tool and compare the sender block, the dates and the amounts with `case.md`; when the host cannot read PDFs, say so and ask the user to check those three items.

Before the script, check: every fact has an exhibit; facts, dates and amounts match `case.md` and every other filing; each section was read in the bare Act and each case in full; relief is one amount with its calculation and one date; no sentence threatens, accuses a crime or concedes a point; the addressee is the phase 2 officer; enclosures match exhibit numbers. A formal legal notice uses the variant in `letter-template.md`; say a lawyer's signature is not needed for a consumer complaint.

Tell the user how to send: email to the officer plus speed post or registered post with acknowledgement; record date and receipt number in `tracker.md`.

### Phase 5. What next (always say this)

After every letter or reply, list the next option, the date it opens and what it needs. Never leave "wait and see".

- **Stack grievance doors.** Sector regulator portal, CPGRAMS (reaches the PMO), NCH 1915, AirSewa, state IGRS put the company on record and run together once the internal tier has had its time. File them before any adjudicator: a pending case closes some.
- **One adjudicator per relief.** Consumer Commission, ombudsman, Permanent Lok Adalat or civil court. Two on the same relief risks dismissal and bad-faith findings; say so once.
- **Keep each door honest.** One filing per door, same facts, no flooding of officials, no public posts accusing the company of crimes (defamation risk).
- Verify every timeline in `escalation-maps.md` against the official page before quoting it.

When the company replies, assess it against the phase 3 defences, update the ledger, draft the next rung. On silence, count days from proof of delivery.

### Phase 6. Follow through

Maintain `tracker.md`. Offer a reminder for the next unlock date through the host's scheduler. When a tier is exhausted, show the new ladder.

## Examples

### Example 1: Broadband deposit not refunded

User says: "Airtel closed my connection in October and still has not refunded my router deposit."
Actions: intake batch one (account number, closure date, deposit receipt, calls made with docket numbers); ladder from `escalation-maps.md` section 2 (deposit refund 45 days from closure with interest at 10% a year if late, QoS clause 7.1.7); audit; letter to the Nodal Officer naming the account, the closure date and the deposit amount, each with its exhibit.
Result: `letters/01-airtel-nodal-officer.md` and its PDF, plus the dates on which the appellate authority and then the Consumer Commission open.

### Example 2: Used phone sold as new

User says: "An online store sent me a used phone and refuses to take it back."
Actions: ask for the order number, the listing, the invoice and unopened photographs; keep the phone and packaging unaltered; write to the seller and the platform as two parties (platform grievance officer: acknowledge within 48 hours, redress within one month); note NCH 1915 and the Consumer Commission on e-Daakhil, where the value of the phone fixes the forum.
Result: two letters with the same facts and exhibits, and a tracker row for each door.

### Example 3: Legal notice requested

User says: "Send a legal notice to the builder."
Actions: explain once that a lawyer's notice is not required before a consumer complaint and that the user's own demand letter in the same spine does the same work; run intake and the audit for real estate through the generic ladder in `escalation-maps.md` section 8.
Result: a demand letter, or a lawyer's notice when the user still wants one after hearing this.

## Troubleshooting

### `ModuleNotFoundError: No module named 'reportlab'`

The library is not installed. Run `py -3.15 -m pip install reportlab`, then the script again.

### The script rejects a letter that reads fine

Each rejection names its check and line. Fix the letter, never the checks. A sentence that reserves the right to go to the appellate authority, the regulator, an ombudsman or the Consumer Commission passes; a rejection for threat wording means the sentence also names the police, an FIR, criminal proceedings, arrest or the media, and those words must go. A product or course called AI passes; a notice that the letter was generated does not.

### The letter has no PDF and the script says the Nirmala fonts are missing

The PDF step needs Windows with the Nirmala fonts installed. Hand over the `.md`, say plainly that the PDF step could not run here, and do not install fonts yourself.

### A source will not open

Say so and give the official page. Never cite a section or a case from memory; record the attempt in `case.md` under Gaps.

### The audit is red and the user insists on a letter

Do not draft. Record the user's decision in `case.md`, give the evidence-gathering plan from `stress-test.md` section 8, and offer the letter again on the day the missing paper arrives.

## When the user wants more force

Decline threats, mass emails, public posts and criminal complaints used as leverage. Offer the lawful version: documented demand, simultaneous grievance portals, consumer complaint, and where the ingredients exist a separate fact-only criminal complaint. Reason in one sentence: extortion, intimidation, defamation and false-complaint provisions bind the complainant too.

## Limits

Not legal advice: say it once in chat, never in the letter. On high stakes or a red case point to free legal aid (District Legal Services Authority) or a lawyer. Never invent facts, officers, numbers, sections or judgments. If a source cannot be read, say so and give the official page.

## Files

- `assets/case-template.md`: the ledger copied to `case.md` at case start.
- `assets/tracker-template.md`: the door table copied to `tracker.md` at case start.
- `references/law-map.md`: verified sections, limitation, forum values, BNS/BNSS ingredients, complainant's risks, old-to-new map. Read when a letter cites a section or a criminal ingredient.
- `references/escalation-maps.md`: ladders per sector, PG Portal route, generic fallback. Read in phase 2. Add new sectors after mapping them.
- `references/case-law.md`: sources for Acts and judgments, and how to check them. Read when a judgment or an unread section is needed.
- `references/stress-test.md`: cross-examination bank. Read in phase 3.
- `references/letter-template.md`: spine, example, delivery. Read in phase 4.
- `scripts/build_letter.py`: leftover scan and PDF render. `tests/run_tests.py`: checks it and the references.
