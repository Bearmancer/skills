# Letter spine

Use this order for a complaint letter to a company or a grievance officer. Every line below is filled with real data before the file is saved. If a part does not apply, the part is cut, not left empty. The script `scripts/build_letter.py` rejects any file that still has brackets, braces, three dots, "and so on", or placeholder wording, and any file without a full date, an email address and a ten-digit mobile number that sits on the same line as an email address (the sender block and the sign-off both do this, and an account or reference number on that line is not taken for the mobile). Change the script, this template and `tests/run_tests.py` together: the scan rejects `|`, `{..}`, `<..>` and links (`build_letter.py`, the `checks` table), so a template line that uses one fails every letter.

Contents: 1 Layout, 2 A filled example, 3 Writing rules, 4 Variants, 5 Sending and proof.

## 1. Layout

1. Sender block: full name, full postal address with PIN, email, mobile, and the account, order, connection or booking number the company knows the user by.
2. Date: written in full, for example 2 December 2026.
3. Mode line: "By email to X and by speed post with acknowledgement due" (names the actual address and, once posted, the postal receipt number goes in the tracker, not the letter).
4. Addressee: the officer found in phase 2 (designation, company, address). If only a designation is published, use the designation. Never "Customer Care" when a grievance officer, nodal officer or appellate authority exists.
5. Subject line: one line, with the reference numbers and the relief, for example: "Complaint ticket 48210937 on non-delivery of order 408-9921: refund of Rs 4,299 requested".
6. Summary: three lines. What happened, what the user asks, by when.
7. Chronology: numbered, one dated fact each, each ending with its exhibit reference. Facts only.
8. Grounds: the company's own clause or promise, then the rule that applies, in a few short numbered points. Cite the rule by its full name and the section or regulation number.
9. Answers to expected objections: only those the case audit found real, stated as facts with exhibit references.
10. Relief: the exact amount and how calculated, the action required, and the date.
11. Deadline: the company's own published time, or the regulator's time, with the source named. If the next tier opens on a date, say so in neutral words.
12. Reservation: one sentence that the user will approach the appellate authority, the regulator or the consumer forum as the rules permit if the matter is not resolved.
13. Enclosures: numbered list matching the exhibit numbers.
14. Sign-off: "Yours faithfully," then full name, again mobile and email.

## 2. A filled example (invented facts, for shape only)

Meera Iyer
14 Green Park Lane, Indiranagar, Bengaluru 560038
meera.iyer@example.in, 9812345670
Account number 7745120093

2 December 2026

By email to nodalofficer@fastnetbroadband.in and by speed post with acknowledgement due

The Nodal Officer
Fastnet Broadband Private Limited, 22 Residency Road, Bengaluru 560025

Subject: Complaint docket 55012873 on repeated broadband outage at account 7745120093: rent rebate and refund of Rs 1,499 requested

I have had no working connection for 11 of the last 30 days. I ask for a rebate of Rs 550 and a refund of the router deposit of Rs 1,499 with interest, within 15 days of this letter, as the Telecom Consumers Complaint Redressal Regulations 2012 and the Standards of Quality of Service Regulations 2024 provide.

1. On 3 November 2026 the connection failed. I reported it on the same day by the customer care number and received docket 55012873 (exhibit 1).
2. The fault was not repaired by 6 November 2026, the third working day (exhibit 2, the engineer's visit message of 5 November).
3. On 9 November 2026 I wrote to the complaint centre again (exhibit 3).

The chronology continues with one dated fact a line, each ending with its exhibit number.

Grounds

1. Clause 4.2 of the Customer Agreement, accepted by me on 12 August 2026, promises repair within 72 hours (exhibit 8).
2. Clause 7.1.2 of the Standards of Quality of Service of Access and Broadband Service Regulations 2024 requires repair of a fault within 3 working days.

Yours faithfully,
Meera Iyer
9812345670, meera.iyer@example.in

Enclosures

1. Docket message of 3 November 2026.

The enclosure list continues with one paper a line, numbered as the exhibits are.

## 3. Writing rules

- Short sentences. A date, an amount or a number in every paragraph that can carry one.
- "I request" and "I ask", not "I demand". No adjectives such as "shocking" or "fraudulent". "Misled" and "cheated" are conclusions: state what the company said and what happened and let the reader draw it.
- Do not allege a crime in a company letter. A civil failure is called a failure to perform, a deficiency, or a breach of the stated terms.
- One request per letter section; money, action, date.
- No threats, no "or else", no mention of FIR, arrest or media. The reservation sentence is neutral.
- No notices about artificial intelligence, no legal disclaimers, no "without prejudice" unless a lawyer advises. No Latin.
- Facts match the ledger and the exhibits exactly. Dates, amounts, numbers copied, not retyped from memory.
- Keep the whole letter to two pages where possible; add the chronology as an annexure if longer.

## 4. Variants

- **Appeal to the appellate authority (telecom).** Same spine; the subject names the docket number and the date the complaint timeline ran out; the chronology adds the date of the first complaint and of the company's closure or silence; the relief repeats the original relief; the deadline is the appeal decision time in the current regulation; cite the regulation. Check the current appeal window in `escalation-maps.md` before sending.
- **Bank or non-bank lender.** Address the grievance redressal officer then the principal nodal officer; give account number, transaction id and amounts; cite the RBI direction by its number; state that the thirty-day reply period ran out on a stated date before moving to the Ombudsman.
- **Regulator or PG Portal text.** Shorter: facts, reference numbers, steps already taken with dates, what is asked. Same facts as the company letter, no new allegation. Fit the portal's character limits.
- **Legal notice.** Only when the user wants the formality. It is not required before a consumer complaint. If a lawyer is not engaged, the user's own pre-complaint demand letter does the same job.
- **Police or Magistrate complaint.** A separate document, built only after the ingredient test in `law-map.md` passes. Build with the script's `police` argument.

## 5. Sending and proof

- Email to the officer with the PDF attached; keep the sent copy with headers. Copy the company's general grievance address too.
- Speed post or registered post with acknowledgement due; keep the receipt and the tracking page saved as a PDF.
- If the company has an online portal that gives an acknowledgement number, file there too and record the number.
- Update `tracker.md`: door, date, mode, receipt or acknowledgement number, due date.
