# Research, fetching and site-verdict lessons

Archived verbatim from Fibery Findings (Dev/Issue Kind Finding) on 2026-12-11, then removed from Fibery. One section per lesson, ordered by Fibery issue number; "Issue N" is the former Fibery public id.

## 19 claims published "Not checked": gathering asks count toward the ceiling

Issue 424 · Specific · Skills · verified 2026-12-03

155 sources at up to 3 asks each against a 400 ceiling; claims shipped unchecked.

## 15 sources never read: paywalls, JavaScript shells, fetch failures, 429

Issue 425 · Specific · Skills · verified 2026-12-03

Sources listed but unread through the run.

## Fetch "succeeded" with a 1,000-character stub (CNN, Politico through Exa)

Issue 426 · Specific · Skills · verified 2026-12-03

Non-stub content assumed; stub pages passed as successes.

## Dead citation links on a published page; URL audit did not fail on note URLs

Issue 427 · Specific · Skills · verified 2026-12-03

Audit missed footnote links.

## Two models answered one run

Issue 428 · Specific · Skills · verified 2026-12-03

Model pin per run missing.

## "Exa only" needed a shared config file edit

Issue 429 · Specific · Skills · verified 2026-12-03

No provider filter at start.

## A search key pool rotated 8 times

Issue 430 · Specific · Skills · verified 2026-12-03

Rotation without accounting.

## URLs inside a pasted claim list turned it into a new input

Issue 431 · Specific · Skills · verified 2026-12-03

Pasted bullets are the claim list; URLs only candidates.

## A source already on disk was downgraded to failed

Issue 432 · Specific · Skills · verified 2026-12-03

Fetched-ok then fetch-error must stay readable.

## Zenrows REQS004 reinterpreted: trial plan lacks forced js_render/premium_proxy

Issue 433 · Specific · Outreach · verified 2026-12-03

REQS004 on ANY domain when forced; friendicoes.org is separately domain-blocked in plain batch. Absorbed from 36: browser_navigate HTTP 402 AUTH012 (plan limit); live /v1 API 'Network error contacting Zenrows: fetch failed' on all 8 calls in one stretch; batch API healthy.

## Apify website-content-crawler = verification tier after browse

Issue 434 · Specific · Outreach · verified 2026-12-03

No failure: rescued friendicoes (Zenrows-blocked) and rendered every live site; recorded as standing rule after the browse tier.

## Code Mode has no setTimeout: busy-wait with awaited fetch as sleep

Issue 435 · Specific · Outreach · verified 2026-12-03

Workaround recorded.

## tasoindia.org DEAD: DoH NXDOMAIN worldwide; tasoindia.com parked on Hostinger

Issue 436 · Specific · Outreach · verified 2026-12-03

Verified 2026-12-02 via Apify + dns.google DoH.

## Dead source domains (NXDOMAIN): intachmumbai.org, majlisfoundation.org, lightoflife.org.in, adaptmumbai.org

Issue 437 · Specific · Outreach · verified 2026-12-03

intachmumbai.org DEAD (NXDOMAIN); INTACH = intach.org live, no Mumbai volunteer route.<br>majlisfoundation.org DEAD (NXDOMAIN); Majlis = majlislaw.com live, no published internship route.<br>lightoflife.org.in DEAD (NXDOMAIN); lightoflifetrust.org live, no volunteer page.<br>adaptmumbai.org DEAD (NXDOMAIN); ADAPT = adaptssi.org live, recovered.<br>Site-failure audit verdict. Absorbed refs: 7-9, 7-11, 7-12.

## thecuddlesfoundation.org DEAD (NXDOMAIN); Cuddles = cuddlesfoundation.org live, donate/fundraise only

Issue 438 · Specific · Outreach · verified 2026-12-03

Site-failure audit verdict.

## bomas.org NO SITE: DoH NOERROR, zero A records

Issue 439 · Specific · Outreach · verified 2026-12-03

Site-failure audit verdict.

## iskconmumbai.org PARKED: 200 but body = "Copyright 1999-2026 GoDaddy" placeholder

Issue 440 · Specific · Outreach · verified 2026-12-03

Site-failure audit verdict.

## prerana.org DEAD: Hostinger parked on http, SSL_ERROR_UNKNOWN https, www NS_ERROR_PROXY_CONNECTION_REFUSED

Issue 441 · Specific · Outreach · verified 2026-12-03

Site-failure audit verdict.

## Volunteer pages return 404 at guessed paths: helpageindia.org/volunteer, vandrevalafoundation.com/volunteer

Issue 442 · Specific · Outreach · verified 2026-12-03

helpageindia.org/volunteer: 404 via Zenrows RESP002 and Apify NOT_FOUND; get-involved and 2 MS Forms are live.<br>vandrevalafoundation.com/volunteer: 404, wrong path; /get-involved and zfrmz apply form are live.<br>Absorbed ref: 7-18. Absorbed from 53: wsdindia.org/volunteer and 4 guessed paths return an identical 195-char soft-404; the volunteer form lives on their Wix page.

## csmvs.in/volunteer 404 - WRONG PATH, recovered; origin flaky 520/525 to Apify

Issue 443 · Specific · Outreach · verified 2026-12-03

careers.html rendered 200 later same day.

## giveindia.org/careers NO ROUTE: Zenrows RESP001 stuck; Apify 3 runs incl. sitemap+globs zero career rows

Issue 444 · Specific · Outreach · verified 2026-12-03

Platform has no route; cut.

## DNS check first (dns.google/resolve) before blaming a fetcher

Issue 445 · Specific · Outreach · verified 2026-12-03

9 of 14 "failed to get" were dead/parked domains.

## Shell guards: tail blocked, > redirect blocked, grep blocked (use rg/grep tool)

Issue 446 · Specific · Outreach · verified 2026-12-03

Added 2026-12-02.<br>Absorbed from Finding 97 (merged 2026-12-11): shell-gotchas lines 13 and 109 recommended commands the guard blocks (Tee-Object, \*>>, -Tail, grep -v); add entries for pgrep, inline powershell, cmd //c. Lines 71-73 named another harness's tools.

## Apify API: fields must be a comma string; no defaultDatasetId; empty datasetId rejected

Issue 447 · Specific · Outreach · verified 2026-12-03

Added 2026-12-02.

## mukti-mission.org stuck processing (never terminated); give.do/careers title-only empty

Issue 448 · Specific · Outreach · verified 2026-12-03

Added 2026-12-02.

## read refused the file from row 112: Cannot read binary file (NUL byte)

Issue 478 · Specific · RCO 125 · verified 2026-12-03

Rows 112-586 read via shell dump. The read tool refused the transcript at some offsets (5 reads, Chats/stt/ .md files). Rule: fall back to a bounded line read in a .ps1 and verify the end line. Recurring.<br>Absorbed ref: X65.

## "BPO: nothing obtainable" wrong: Exa found BPO pages on Issuu/Yumpu

Issue 479 · Specific · RCO 125 · verified 2026-12-03

Issuu list starts 2019/20, after Rattle tenure. Open.

## Page renders reported as season calendars after weak checks

Issue 480 · Specific · RCO 125 · verified 2026-12-03

Unverified.

## Empty archive results caused by the 700-row limit taken as no captures

Issue 481 · Specific · RCO 125 · verified 2026-12-03

Partly corrected.

## Wrong BRSO tenure: gave 2003/04-2017/18; Rattle started 2023/24

Issue 482 · Specific · RCO 125 · verified 2026-12-03

BRSO 2016/17+2017/18 files pre-tenure; the "2003/04-2015/16 missing" gap was never in scope; LSO 2023/24+2024/25 files post-date his LSO directorship (2017-2023). Open.

## DuckDuckGo/Mojeek blocked; Bing ignored site:

Issue 483 · Specific · RCO 125 · verified 2026-12-03

Dead end.

## Wayback HTML wrapper saved/counted as PDF; wrong host, mistyped path too

Issue 484 · Specific · RCO 125 · verified 2026-12-03

23/24 brochure fetched only at L9524.

## Trial download limit (413) blocked files >~5 MB

Issue 485 · Specific · RCO 125 · verified 2026-12-03

Real browser used. Absorbed from 132: ZenRows limits and large-download corruption. From 159: scraping browser ERR_CONNECTION_CLOSED, not recovered by that route. From 160: batch jobs stalled, 16 or more waits in L4553-L7170 with 9+ showing no progress; one job cancelled at L5401. From 161: job quota and 429 concurrency limit, recovered. From 163: batch_content stops near 100k chars with no offset; use result URLs. From 166: invalid arguments (max_chars too low; response_type pdf without js_render; screenshot), recovered.

## 19 unchecked claims shown as not-found; site.py crash on missing run or site

Issue 545 · Shared · OpenCode · verified 2026-12-03

Cause: a wrong ceiling settlement. Invariant: a claim is either verified true or marked unchecked; an unchecked claim is never reported as not-found. Guard a missing run or site directory. Fixed in 45676a3.

## publish replaced the home index with Bernie only

Issue 546 · Shared · OpenCode · verified 2026-12-03

index rebuilt from the partial page set. Rule: rebuild from the full clone (fixed b317aaf); assert listings survive. fixed.

## renderer omitted the unchecked section

Issue 547 · Shared · OpenCode · verified 2026-12-03

metadata-only test. Rule: test the visible render (fixed b317aaf). fixed.

## RuntimeError: c40: round failed 3 times: KeyError: 'evidence'

Issue 549 · Shared · OpenCode · verified 2026-12-03

no schema check on the reply. Rule: validate required fields. fixed.

## quotes over 25 words silently dropped

Issue 551 · Shared · OpenCode · verified 2026-12-03

silent filter. Rule: surface rejections. open.

## verifier marked a real Politico quote BAD (contains=True)

Issue 552 · Shared · OpenCode · verified 2026-12-03

normalization. Rule: normalize before judging. open.

## all 9 Tavily keys reported exhausted though usage showed one over 1,000 credits

Issue 589 · Shared · OpenCode · verified 2026-12-03

None:None fetch errors counted as key evidence. Rule: rotate only on explicit auth/quota evidence (fixed 9cede37); unknown error -> 24 h block. fixed.

## AUTH006 status=429 Too many concurrent requests (Zenrows, 8 parallel)

Issue 590 · Shared · OpenCode · verified 2026-12-03

concurrency cap. Rule: serialize Zenrows calls. fixed.

## CNN URLs marked BROKEN(URLError) though they returned 200

Issue 607 · Shared · OpenCode · verified 2026-12-03

no retry on no-response error. Rule: retry no-response errors (fixed 45676a3). fixed.

## Exa CRAWL_NOT_FOUND 404 and CRAWL_LIVECRAWL_TIMEOUT 504 on dash URLs

Issue 608 · Shared · OpenCode · verified 2026-12-03

same date-form error. Rule: slash form; keep provider status in the note. fixed.

## plain HTTP clients get ERR 403 / 403 BLOCKED on Politico and Axios

Issue 609 · Shared · OpenCode · verified 2026-12-03

site blocks non-browser clients. Rule: 403 is a transport block, not URL validity; use a reader route. recorded.

## direct webfetch of etymonline.com returns Cloudflare 403 (14 wasted calls)

Issue 610 · Shared · OpenCode · verified 2026-12-03

Cloudflare block. Rule: use Exa -> Etymonline or Wiktionary action=raw. fixed.

## PDF content omitted because it exceeds the download limit (27226049 bytes)

Issue 611 · Shared · OpenCode · verified 2026-12-03

oversized PDF. Rule: prefer a smaller source or save_binary=true. open.

## webfetch to Google Drive Trash: Redirect was blocked by policy (302 to Google login)

Issue 612 · Shared · OpenCode · verified 2026-12-03

no authenticated session. Rule: do not fetch authenticated Drive pages; use the local DriveFS database. recorded.

## Firecrawl Reddit unsupported; Reddit JSON redirects to login; Exa SOURCE_NOT_AVAILABLE; Archive.org generic site text

Issue 614 · Shared · OpenCode · verified 2026-12-03

login-gated or unsupported source. Rule: use a public source (forum page) and check extracted text matches the target. recorded.

## ceiling.reask breaks when a fresh ask and a twin-digest reply are both reused

Issue 647 · Specific · research-rigorously · verified 2026-12-13

The `ceiling.reask` selfcheck breaks when a pending fresh ask and a reply with the same digest are both reused. Rule: answer fresh asks, and give a new step a different prompt.
