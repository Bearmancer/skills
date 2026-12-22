# Letter spine

The order, the wording and the sending of a complaint letter. Fill every line with real data before saving the file; cut a part that does not apply.

Contents: [layout](#layout), [filled example](#filled-example), [writing rules](#writing-rules), [variants](#variants), [sending and proof](#sending-and-proof).

## Layout

1. **Sender block:** full name; full postal address with PIN; email and mobile on one line; the account, order, connection or booking number the company knows the user by.
2. **Date,** written in full: 2 December 2026.
3. **Mode line:** "By email to X and by registered Speed Post with proof of delivery", with the actual address. The postal receipt number goes in `tracker.md`, not in the letter.
4. **Addressee:** the officer found in phase 2, with designation, company and address; the designation alone if that is all the company publishes. "Customer Care" only when no grievance officer, nodal officer or appellate authority exists.
5. **Subject:** one line with the reference numbers and the relief: "Complaint ticket 48210937 on non-delivery of order 408-9921: refund of Rs 4,299 requested".
6. **Summary:** three lines. What happened, what the user asks, by when.
7. **Chronology:** numbered, one dated fact each, each ending with its exhibit.
8. **Grounds:** a few short numbered points, the company's own clause or promise first, then the rule that applies, by its full name and its section or regulation number.
9. **Answers to expected objections:** only those the audit found real, stated as facts with exhibits.
10. **Relief:** the exact amount and how it is calculated, and the action required.
11. **Deadline:** the company's own published time or the regulator's time, with the source named. If the next tier opens on a date, say so in neutral words.
12. **Reservation:** one neutral sentence that the user will approach the appellate authority, the regulator or the consumer forum, as the rules permit, if the matter is not resolved.
13. **Sign-off:** "Yours faithfully,", the full name, then mobile and email on one line.
14. **Enclosures:** a numbered list that matches the exhibit numbers.

## Filled example

The facts are invented; the rules are real. The provider here has more than 10,000 subscribers, so the telecom regulations apply to it.

Meera Iyer
14 Green Park Lane, Indiranagar, Bengaluru 560038
meera.iyer@example.in, 9812345670
Account number 7745120093

30 December 2026

By email to appeals@fastnet.example and by registered Speed Post with proof of delivery

The Appellate Authority
Fastnet Broadband Private Limited, 22 Residency Road, Bengaluru 560025

Subject: Appeal on complaint docket 55013310 at account 7745120093: rent rebate of Rs 550 requested

My broadband connection was down from 3 to 14 November 2026, and the next bill gave no rebate. My complaint about that bill has had no reply. I ask for a rent rebate of Rs 550 within 15 days of your receiving this appeal.

Chronology

1. On 3 November 2026 the connection failed. I reported it the same day to the customer care number and received docket 55012873 (exhibit 1).
2. On 5 November 2026 the engineer visited, recorded a cut in the line outside my building and left the fault open (exhibit 2).
3. On 14 November 2026 the connection returned, 11 days after I reported the fault (exhibit 3).
4. On 1 December 2026 the bill charged the full monthly rent of Rs 1,500 and showed no rebate (exhibit 4).
5. On 1 December 2026 I complained about the bill and received docket 55013310 (exhibit 5).
6. On 29 December 2026 the four weeks for a billing complaint ended, and the docket was still open (exhibit 6).

Grounds

1. The Standards of Quality of Service of Access (Wireline and Wireless) and Broadband (Wireline and Wireless) Service Regulations, 2024, Schedule I, paragraphs 3.2.2(v) and 6.3.2: a broadband fault pending for more than three working days earns a rent rebate for the actual number of days it was pending.
2. The same Schedule, paragraph 7.1.2: a billing complaint is resolved within four weeks.
3. The Telecom Consumers Complaint Redressal Regulations, 2012, as amended, regulation 9: an appeal lies to you when a complaint is not addressed in time.

Answer to an expected objection

1. The fault was not in my equipment: your engineer recorded the cut outside my building (exhibit 2).

Relief

I ask for a credit of Rs 550 to my account. This is the monthly rent of Rs 1,500 divided by 30 days and multiplied by the 11 days the fault was pending.

Regulation 14 of the 2012 Regulations gives fifteen days from receipt of an appeal for the decision and the action on it. I ask for both within that time. If the matter is not resolved, I will approach the consumer forum as the rules permit.

Yours faithfully,
Meera Iyer
9812345670, meera.iyer@example.in

Enclosures

1. Docket message of 3 November 2026.
2. Engineer's visit report of 5 November 2026.
3. Restoration message of 14 November 2026.
4. Bill of 1 December 2026.
5. Docket message of 1 December 2026.
6. Complaint status page of 29 December 2026.

## Writing rules

- Short sentences, with a date, an amount or a number in every paragraph that can carry one.
- "I request" and "I ask", not "I demand". State what the company said and what happened, and let the reader draw the conclusion: "shocking", "fraudulent", "misled" and "cheated" are conclusions.
- Call a civil failure a failure to perform, a deficiency or a breach of the stated terms.
- One request to a section: money, action, date.
- Plain English, with no Latin and no legal disclaimer; "without prejudice" only on a lawyer's advice.
- Copy dates, amounts and numbers from `case.md` and the exhibits.
- Keep the letter to two pages where possible, with a longer chronology as an annexure.

## Variants

- **Appeal to an appellate authority (telecom).** Same spine, as in the example. The subject names the docket number; the chronology adds the first complaint, the company's closure or silence, and the date its time limit ran out; the relief repeats the original relief; the deadline is the time the regulation gives for the decision. The appeal window is short: check it in [escalation-maps.md](escalation-maps.md#telecom-and-isp) first.
- **Bank or non-bank lender.** Address the grievance redressal officer, then the principal nodal officer. Give the account number, transaction id and amounts, and cite the RBI direction by its number. Before moving to the Ombudsman, state the date the [reply period](escalation-maps.md#banking-payments-and-other-finance) ran out.
- **Regulator or CPGRAMS text.** Shorter: the facts, the reference numbers, the steps already taken with dates, and what is asked, inside the portal's character limit. No new allegation.
- **Legal notice.** Tell the user once that a consumer complaint needs neither a prior notice nor a lawyer's signature, and that their own demand letter in this spine does the same work. Write the notice when they still want the formality.
- **Police or Magistrate complaint.** A separate document that states only facts, one paragraph for each [ingredient](law-map.md#criminal-ingredients) with its exhibit.

## Sending and proof

1. Email the officer with the PDF attached, copy the company's general grievance address, and keep the sent copy with its headers.
2. Send the same letter by Speed Post with the registration and proof of delivery add-ons, which replaced registered post with acknowledgement due. Keep the receipt, and the tracking page saved as a PDF.
3. If the company has a portal that gives an acknowledgement number, file there too.
4. Record each door in `tracker.md`: date, mode, receipt or acknowledgement number, due date.
