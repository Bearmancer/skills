---
name: complaints-and-escalations
description: "Indian consumer complaints: refund demands and escalation letters, as PDF, to a company, grievance or nodal officer, regulator, CPGRAMS, ombudsman, Consumer Commission or police. Use when a company cheats or will not refund. Not B2B or contracts."
license: CC-BY-4.0
metadata:
    author: Lance
---

# Complaints and escalations

The user is one person with one set of papers against a company with a legal team. A complaint letter is the first dated **exhibit** the next forum reads: factual, complete and consistent with every later filing. A **door** is any place a complaint can be filed; the **ladder** is the order in which the doors open.

The letter, the case files and everything else on disk are plain formal prose.

## Rules

1. **Every field is real.** It comes from the user or from a source you read and cite; for an unknown fact, ask, or cut the sentence. A blank, a placeholder or a sign of AI writing makes the reader discount the letter and gives the company something to use.
2. **Current law, read first.** Cite a section only from [law-map.md](references/law-map.md) or after reading the official text, and a case only after reading the judgment ([case-law.md](references/case-law.md)): a wrong citation costs more than a missing one. When a source will not open, say so, give the official page and record the attempt under Gaps in `case.md`. Criminal references use the BNS, BNSS and BSA; an older code appears only where [the date rules](references/law-map.md#old-to-new-codes) call for it or to translate a reference the user holds.
3. **State facts, relief and a deadline, and reserve rights in neutral words.** "Pay or I will file an FIR" hands the company a counter-complaint for [extortion or criminal intimidation](references/law-map.md#the-complainants-own-risks). A police or Magistrate complaint is a separate document, written only after the [ingredient test](references/law-map.md#criminal-ingredients) passes.
4. **Strength gate.** Draft only after the phase 3 audit gives green or amber.
5. **Look it up, or ask with the question tool.** Look up what can be looked up (a clause, a regulator's timeline, an appellate authority) and show the source. Ask the rest in batches of up to four related questions, each with two to four options, likeliest first, and free text always open. When the host has no question tool, ask the same batch as a numbered list in chat.
6. **One set of facts.** Every door gets the same facts, dates and amounts: a mismatch across filings is the cheapest attack on credibility.
7. **Each fact names its exhibit.** With no exhibit, drop the fact or list the paper as still to obtain.

## Start or resume a case

- **New case:** create `~/Desktop/complaints/<yyyy-mm-dd>-<company>-<subject>/` holding `case.md` (a copy of [case-template.md](assets/case-template.md)), `tracker.md` (a copy of [tracker-template.md](assets/tracker-template.md)), `sources/` for captured policy and regulator text, `evidence/` for numbered papers, and `letters/`.
- **Existing case** (the folder already exists): read `case.md` and `tracker.md` before anything else and answer from them. Ask only for what they mark unknown or list under Gaps.

`case.md` is the only memory across turns: write each new fact into it in the turn it is learned, in the user's own words.

## Phase 0. Intake

Fill `case.md` from its first heading to "What the company may call the user's breach", one batch of questions at a time. Points the template cannot show:

- The platform, the seller and the bank are often three parties. Take the legal name from the invoice.
- For each date something went wrong, ask what the user did: call, chat or email, with its ticket number.
- The relief is a refund of a stated amount, a replacement, a repair, compensation, a correction or an end to a practice, and money must be justifiable line by line.
- Where the user lives and where the transaction happened decide the forum.
- CPGRAMS and both ombudsmen refuse a matter already before a court, so ask about any case, complaint or notice under way.
- Ask outright about late payment, misuse, damage, a rooted device or a skipped step: the company will.

Done when each of those fields holds an answer or the word `unknown`, and every `unknown` is listed under Gaps.

## Phase 1. Sources of truth

Weigh sources in this order: statute and rule, regulator's direction, the company's published policy and contract, the user's invoice and confirmations, the user's messages with the company.

1. Capture the company's own documents: terms, privacy, warranty, return, refund, cancellation, service level, grievance policy, customer charter, mandated disclosures. Save the clause text, URL and capture date in `sources/`.
2. Compare each with the version in force on the purchase date; if the page has changed, use an archived copy and say so. A clause that the company relies on and that was absent at purchase helps the user.
3. Record every clause that helps or hurts in `case.md`. The hurting ones go into the audit.
4. When a ground rests on a judgment or on a section outside `law-map.md`, follow [case-law.md](references/case-law.md).

Done when every ground the letter will use has a saved source.

## Phase 2. Find the ladder

1. Start from the sector's ladder in [escalation-maps.md](references/escalation-maps.md); a sector it lacks uses its [generic ladder](references/escalation-maps.md#generic-ladder). After mapping a new sector from its regulator's own text, give the user the section to add to this skill's repo: an edit to the installed copy is lost at the next update.
2. Find the company's own pages on grievance, escalation, nodal, appellate, ombudsman, redressal, contact, legal, policy, terms, refund, SLA, charter, compliance and investors. Take each tier's designation, email, postal address, timeline and stated condition for moving up, verbatim.
3. Check each officer and timeline against a second source (the regulator's list, an annual report, a regulatory filing), and mark a single-source item as such in `tracker.md`.
4. Company pages go stale. Where a page and a regulation disagree, the regulation controls and the letter cites it.

Present the ladder as a table: tier, who, channel, what to file, the day it opens, the reply timeline. Ask which tiers to start with.

## Phase 3. Audit

Run [stress-test.md](references/stress-test.md) in full: standing and forum, elements, evidence, the user's own conduct, the company's three best defences and the money. "I think" is not an answer for a date, an amount or a document: ask for the paper.

Its [verdict](references/stress-test.md#verdict) decides what happens next:

- **Green:** draft.
- **Amber:** draft the narrowed claim and give the user the gap list.
- **Red:** do not draft, even when the user insists. Say why plainly, give the [evidence plan](references/stress-test.md#gather-the-missing-evidence), and offer the letter again on the day the missing paper arrives.

State the verdict and its reasons in chat, and record them in `case.md` with the user's decision.

## Phase 4. Draft

1. Write `letters/<nn>-<addressee>.md` in the case folder to the spine and writing rules in [letter-template.md](references/letter-template.md), using its [variant](references/letter-template.md#variants) for an appeal, a lender, a regulator, a legal notice or the police.
2. Check the letter against the case. Every fact has an exhibit; facts, dates and amounts match `case.md` and every other filing; each section and each case was read in full; the relief is one amount with its calculation and one date; in a company letter, no sentence threatens, alleges a crime or concedes a point; the addressee is the officer phase 2 found; the enclosures match the exhibit numbers.
3. Render it. The base directory is the one the loader names when this skill loads:

   ```powershell
   uv run <base directory>/scripts/build_letter.py <letter.md>
   ```

   Add `police` as a second argument for a police or Magistrate complaint. Fix every line it reports and rerun until it prints `ok <pdf path>`. A failed run falls into one of these:
   - **A rejected line:** fix the letter, never the checks. Reserving the right to go to the appellate authority, the regulator, an ombudsman or the Consumer Commission passes; naming the police, an FIR, criminal proceedings, arrest or the media does not, so those words go. A product or course called AI passes; a notice that the letter was generated does not.
   - **`No module named 'reportlab'`:** run `uv pip install reportlab` once, then rerun.
   - **The Nirmala fonts are missing:** the PDF step runs on Windows only. Hand over the `.md`, say that the PDF could not be made here, and leave the machine's fonts alone.
4. Open the PDF with the host's PDF reader and compare the sender block, the dates and the amounts with `case.md`. When the host cannot read PDFs, ask the user to check those three.
5. Hand over the `.md` and the `.pdf`, and tell the user [how to send it](references/letter-template.md#sending-and-proof).

## Phase 5. What next

After every letter and every reply, name the next option, the date it opens and what it needs. "Wait and see" is never the answer.

- **Put the short deadlines first.** An appeal, a baggage complaint and an ombudsman's filing window can close while other doors are running: enter each last date in `tracker.md` before stacking anything.
- **Stack the grievance doors.** The sector regulator's portal, CPGRAMS, the National Consumer Helpline (1915), AirSewa and the state's IGRS put the company on record and run together once the internal tier has had its time. File them before any adjudicator, because a pending case closes some of them.
- **One adjudicator per relief:** the Consumer Commission, an ombudsman, a Permanent Lok Adalat, SEBI's Smart ODR or a civil court. Two on the same relief risk dismissal and a finding of bad faith; say so once. The [order between them](references/escalation-maps.md#order-of-the-doors) matters.
- **Keep each door honest.** One filing per door, no flooding of officials, and no public post that accuses the company of a crime, because that risks defamation.
- **Count from proof of delivery,** and check a timeline on its official page before quoting it.

When the company replies, test the reply against the phase 3 defences, update `case.md` and draft the letter for the next tier. On silence, move when the days run out.

## Phase 6. Follow through

Keep `tracker.md` current, and offer a reminder for the next opening date through the host's scheduler. When a tier is exhausted, show the new ladder.

## When the user wants more force

Decline threats, mass emails, public posts and a criminal complaint used as leverage. Give the reason in one sentence: the extortion, intimidation, defamation and false-complaint provisions bind the complainant too. Offer the lawful version: a documented demand, simultaneous grievance doors, a consumer complaint and, where the ingredients exist, a separate criminal complaint that states only facts.

## Limits

This is not legal advice: say so once in chat, never in the letter. On high stakes or a red case, point to free legal aid (the District Legal Services Authority) or a lawyer.
