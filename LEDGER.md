# Ledger - skills

## Implement Linear skills specs BEA-693, BEA-661, BEA-777, BEA-645 (2026-12-02)

Goal: implement the four Linear specs, one branch and one squash-merged PR each, fixers on alibaba-token-plan/qwen3.8-flash.
Concern: skills
Purpose: build
Started: 2026-12-02
Status: done

### Established facts

- [F1] STARTING POINT: origin/main = local main = 51576a798fb1171a81e4b249e52ceb5d9bcd9cfd "fix(dvd-concert-curation): write disc paths with forward slashes (#42)" - source: git log -1 after fetch and reset to origin/main - established 2026-12-02
- [F2] All GitHub PRs in Bearmancer/skills are MERGED (#1-#42); none open - source: gh pr list --state all - established 2026-12-02
- [F3] #41 (8a4b735) logs every failed fetch to link-failures.jsonl (issue #16 items 1-2); #42 (51576a7) writes disc paths with forward slashes - source: fixer report ses_dcc796538ffeCnCTqi0NoJHlZ9 - established 2026-12-02
- [F4] D:\DVDs is not mounted - source: ls /d/DVDs: No such file or directory - established 2026-12-02
- [F5] Specs: BEA-693 shell-gotchas entries; BEA-661 vacuum `.*t0..mkv` leftovers (deletes media, needs owner yes per memory 848); BEA-777 ledger lock-churn items 1-3 (To-spec, no implementation spec yet); BEA-645 try every page-reading MCP, rotate keys (research-rigorously) - source: Linear get_issue - established 2026-12-02

- [F6] Sample data for BEA-661: only two matching files exist, G:\My Drive\Music\Concerts\_rips\rozhdestvensky-london\A1_t00.mkv and G:\My Drive\Music\Concerts\_rips\cliburn-v4\B1_t01.mkv; E:\DVDs holds 0 .mkv files; D:\DVDs does not exist - source: rg --files over /e/DVDs and /g - established 2026-12-02
- [F7] The regex `.*t0..mkv` means t0 + any two chars + mkv, i.e. `_t0N.mkv` where the dot before mkv is one of the two chars. The ticket's digit-exact alternative `.*t0\d\d\.mkv` would need `_t0NN.mkv` and would NOT match A1_t00.mkv - source: regex reading, BEA-661 agent notes - established 2026-12-02

### Hypotheses

### Attempts

- [A1] 2026-12-02 hypothesis: none - reasoning: main held two commits already squashed upstream
  - executed: git diff --stat origin/main main (empty), then git reset --hard origin/main
  - outcome: success - evidence: `## main...origin/main`, HEAD 51576a7
  - why: trees identical, nothing unique lost
  - next: open ledger, clarify specs

### Decisions

- [D1] 2026-12-02 decided: implement all four specs - rationale: owner answer "BEA-693, BEA-661, BEA-777 ... BEA-645 ... All where you can fix as well as invoking ledger stating now and individually doing squash merge for all. Mark this commit as starting point ie as current state. Also utilize wayfinder / interview me skill to clarify all implementation but delegate fixing to Qwen 3.8 flash" - SETTLED - re-open if: owner changes scope

- [D2] 2026-12-02 decided: BEA-661 uses `.*_t0\d\.mkv` (t0 + one digit) - rationale: owner asked "Do you have access to sample data"; both samples (F6) match literal and corrected-digit forms, no counter-example, so the digit-exact form of the literal regex is the safe reading (F7) - evidence: owner answer - SETTLED - re-open if: a real non-digit clip name turns up
- [D3] 2026-12-02 decided: BEA-777 changes lock logic "to not be constant per action but at start and end of chat" - rationale/evidence: owner answer "Rewrite lock logic to not be constant per action but at start and end of chat" - SETTLED - re-open if: foreign-lock rules conflict
- [D4] 2026-12-02 decided: order BEA-693, BEA-777, BEA-661 (dry-run only until owner yes), BEA-645 last; LEDGER.md committed with the first PR - evidence: owner answers "Yes, last, after the other three (Recommended)" and "Commit with the first PR (Recommended)" - SETTLED

- [D5] 2026-12-02 decided: BEA-661 verify gate = vacuum runs inside the curate flow before the original rip is deleted (strict `verify`), and standalone vacuum on already-curated folders uses the evidence gate (manifest + runlog pass:true + output bytes) - evidence: owner answers "Vacuum as a pipeline step before original delete (Recommended)" after asking "What's wrong with deleting original after vacuum" - SETTLED - re-open if: a curated folder needs the strict re-probe
- [D6] 2026-12-02 decided: BEA-645 merged without out-of-ladder MCP readers; gap tracked in a Linear follow-up - evidence: owner answer "Merge now, track the gap (Recommended)" - SETTLED
- [D7] 2026-12-02 decided: skill changes land by PR alone, never `npx skills update` - evidence: owner "Don't use npx skills update and use PR alone" (memory 1234) - SETTLED

### Spec change log

### Resume point

- next: none for this unit. PRs: #43 BEA-777 (5917576), #44 ledger (b1d4f40), #45 BEA-661 (4bca007), #46 BEA-645 (29cee0f); BEA-693 already on main (91af495). Open: BEA-778 real-library audit of sync-disc (D:\DVDs absent), BEA-661 first real `vacuum plan` needs owner approval of the list, follow-up for out-of-ladder MCP readers.

## Complaints skill: Firecrawl-only law lookup and MCP credit failure (2026-12-02)

Goal: read Indian Acts and judgments through the Firecrawl MCP only; find why MCP calls still fail after the key rotation.
Concern: skills
Purpose: debugging
Started: 2026-12-02T09:25Z
Status: active

### Established facts

- [F1] Firecrawl /v2/team/credit-usage returns only remainingCredits, planCredits, billingPeriodStart and billingPeriodEnd; there is no used field - source: live API output for all 10 pool keys - established 2026-12-02
- [F2] The MCP credit error's stamp 2026-12-02T16:57:25.644Z equals billingPeriodEnd of pool entry FIRECRAWL_API_KEY(c55eaa3c3a07), remainingCredits 0 - source: error text against credit-usage output - established 2026-12-02
- [F3] opencode.jsonc firecrawl Authorization is the reference {env:FIRECRAWL_API_KEY}, resolved when the MCP server starts; exa and tavily use the same form - source: config read via fc_diag2.py - established 2026-12-02
- [F4] User-scope FIRECRAWL_API_KEY now holds MCN(36f27fb98d89) at remainingCredits 1000; Machine-scope unset; ~/.secrets/Firecrawl.env unmodified since 2026-11-28 21:44 - source: winreg read, credit-usage, stat - established 2026-12-02
- [F5] POST api.firecrawl.dev/v2/scrape with the user-env key returns 200 - source: fc_diag2.py - established 2026-12-02
- [F6] Two opencode.exe processes are live: 15552 started 15:25:31 (children 8088, 1348); 12276 started 15:59:05 from pwsh 9548, the new Windows Terminal - source: wmic process get ProcessId,ParentProcessId,CreationDate - established 2026-12-02
- [F7] indiacode.gov.in serves a whole Act as markdown at /server/api/core/bitstreams/<id>/content with each section as a heading; CPA s.69 returned verbatim - source: firecrawl CLI scrape - established 2026-12-02
- [F8] The CLI credit error named team f0ebea9e-6a22-421c-bff0-b65b3b09aa0d with plan reset 2026-12-24; the MCP credit error named billing account aeam9k11fkx5ysxpd2a4gzw1727cxdg2 with reset 16:57:25.644Z - two different identities - source: both error texts - established 2026-12-02
- [F10] firecrawl_search and firecrawl_scrape over the MCP both succeed after the pre-rotation instance was force-closed: search returned indiacode.gov.in act pages 69362f89-cfb9-443f-a375-9e4eb7636290 and 1b6c1754-47b1-411e-9607-1712a9caf368; an Indian Kanoon consumer-doctype search returned "1 - 10 of 83" - source: MCP calls 2026-12-02 - established 2026-12-02
- [F11] `firecrawl_search` with `includeDomains: ["indiacode.gov.in"]` returned the BNS Act page `/act/4bb3e636-ed67-4731-8fb1-7ebfd83e1584/sections`; the same query written with the `site:` operator returned a Goa notification bitstream and a `/details` page instead - source: both MCP searches 2026-12-02 - established 2026-12-02
- [F12] Scraping `/act/<uuid>/sections` with `formats: ["links"]` returns about 7 links including `pdf-viewer/<act-uuid>/<bitstream-uuid>`; that second uuid is the Act file, so the bitstream uuid is obtained rather than guessed - source: MCP scrape of 4bb3e636 - established 2026-12-02
- [F13] India Code is DSpace 7: `/server/api/discover/search/objects?query=<terms>&limit=N` answers and its per-section items carry `dc.identifier.section_number`, `dc.identifier.act_number`, `dc.title` and the section body in `dc.identifier.section_page_note`; every variant with a facet filter (`f.dc.identifier.section_number=equals,318`, encoded and unencoded, with and without a query) answered 422 Unprocessable Entity; `/server/api/core/items/<uuid>` is exposed per hit - source: four webfetch calls 2026-12-02 - established 2026-12-02
- [F14] `indiacode.gov.in/robots.txt` answered HTTP 500 and `/sitemap.xml` 404; `indiankanoon.org/robots.txt` allows `/doc/` generally but disallows several hundred individual `/doc/<id>` and `/docfragment/<id>` paths plus `/cached/` - source: webfetch of both files - established 2026-12-02
- [F15] Firecrawl's own billing terms explain the observed cost: scrape 1 credit per page, `+1 credit per PDF page` parsed, search 2 credits per 10 results, map 1, LLM formats +4; a document is billed even when the target returned 403 or 404, and default `maxAge` is 172800000 ms - source: https://docs.firecrawl.dev/billing and https://docs.firecrawl.dev/advanced-scraping-guide - established 2026-12-02
- [F16] The `firecrawl` CLI exposes no domain filter for search (`--limit`, `--sources`, `--tbs`, `--domain-tools` only), so `includeDomains` is an MCP and API option, not a CLI one - source: `firecrawl search --help` - established 2026-12-02
- [F9] opencode.jsonc was last written 2026-12-01 00:40, so no config edit is involved; the 15:25:31 instance started before the rotation and its children still answer this session - source: stat mtime, wmic - established 2026-12-02
- [F21] Hosted-MCP calls draw a daily per-team allowance _before_ team credits, and that allowance is invisible in `/v2/team/credit-usage`: 3 successful MCP `firecrawl_map` calls moved CHAILLY's counter by 0, while 1 REST `/v2/scrape` moved it by 1 (1023 to 1022) - source: `fc_probe.py CHAILLY --pool-test` 2026-12-02 - established 2026-12-02
- [F22] The MCP identity is the bearer's own team, not an unmapped app account: a fresh MCP `tools/call` made with MCN answers the exact error and the stamp `2026-12-03T05:13:41.682Z`, whose `05:13:41.682` is MCN's own `billingPeriodEnd 2026-12-29T05:13:41.682Z`; the identical call with CHAILLY returns results - source: `fc_probe.py CHAILLY MCN` 2026-12-02 - established 2026-12-02
- [F23] No Firecrawl MCP surface on this host carries an inline key; both are env references resolved at app start: `.config/opencode/opencode.jsonc` `Bearer {env:FIRECRAWL_API_KEY}` and `.claude.json` `Bearer ${FIRECRAWL_API_KEY}`, both to `https://mcp.firecrawl.dev/v2/mcp` - source: `fc_surfaces.py` 2026-12-02 - established 2026-12-02
- [F24] Start time alone decides the verdict: 8 `claude.exe` created 2026-12-02 01:00:58-01:13:39 local speak as MCN and answer RED, the 4 `opencode.exe` created 17:54:13-18:02:25 local speak as CHAILLY and answer GREEN; CHAILLY's `billingPeriodStart 2026-12-02T10:43:14.745Z` is 16:13 local, after the Claude start and before the OpenCode start - source: wmic CreationDate, credit-usage, fc_probe 2026-12-02 - established 2026-12-02
- [F25] Pool as measured 2026-12-02: CHAILLY 1022 left, HERODOTUS 1025, JANSONS 985, BRUCKNER 951, GITHUB 790, KARAJAN 777, SCHNITTKE 773, GOOGLE 101, MCN 0, DM 0, BEATLES -1, FATHER HTTP 401; `~/.rigor/keystate.json` does not exist, so every key reports `state: none` and no exhaustion mark is carried - source: `uv run rr.py keys --usage --service firecrawl` - established 2026-12-02
- [F26] A relaunch from an old shell re-inherits the old bearer: after PID 14136 was killed, `claude.exe 7740` appeared at 18:19:53 local under `powershell.exe 3760` created 01:00:43 local, and 3760's environment block predates CHAILLY's existence (its account cycle began 16:13 local), so no value written after that can be in it - source: wmic process chain walk, `keys.report_stale_bearers` - established 2026-12-02
- [F27] The official client's correct wiring is `Client(streamable_http_client(url, http_client=httpx2.AsyncClient(headers={"Authorization": "Bearer …"})))` - the **unentered** context manager, because `client.py:102` enters the server argument and `client.py:398` itself does `_connect_transport(streamable_http_client(srv))` for a str; `StreamableHTTPTransport.__init__` takes only `url` and `max_sse_event_size`, so there is no headers argument and the bearer must ride on the httpx2 client - source: mcp 2.3.0 source read, then `fc_probe_mcp.py CHAILLY MCN` printed CHAILLY GREEN / MCN RED with the stamp - established 2026-12-02

### Hypotheses

- [H1] 2026-12-02 belief: the credit error is stale config or a stale process environment - test: compare process, user and machine environment against the config header and the reset stamp - status: confirmed -> F2, F3, F6: the pre-rotation instance 15552 still answers this session's MCP calls
- [H2] 2026-12-02 belief: MCN itself has no credits - test: credit-usage plus a direct REST scrape with MCN - status: refuted: used=0 of 1000 and REST 200
- [H3] 2026-12-02 belief: the recurring failure is the key, so another rotation should clear it - test: same `firecrawl_search` over a fresh hosted-MCP connection with CHAILLY and with MCN, plus REST as control - status: refuted. Rotation cannot reach a live connection: the bearer is resolved once at app start (F3, F23), and the failing app has been up since 01:13 local while CHAILLY only existed from 16:13 (F24). The error is MCN-specific and reproducible on demand (F22)
- [H4] 2026-12-02 belief: MCP spend is off-pool and the MCP bills an account unmapped to any pool key (the earlier open item) - test: 3 MCP maps then 1 REST scrape against `credit-usage` - status: refined, not confirmed. Spend is off-pool _while the daily allowance lasts_ and hits the bearer's team credits after it (F21); the MCP account is the bearer's own team, and MCN's billing clock is the reset stamp (F22)

### Attempts

- [A1] 2026-12-02 hypothesis: H2 - reasoning: cheapest check of the reported symptom
  - executed: tools.firecrawl.firecrawl_search and firecrawl_scrape over the MCP
  - outcome: fail - evidence: "Insufficient credits for this connected-app request ... the allowance resets at 2026-12-02T16:57:25.644Z", three tries
  - why: the live MCP connection is authenticated with the pre-rotation key
  - next: identify which key that connection uses
- [A2] 2026-12-02 hypothesis: H1 - reasoning: separate the key problem from the host problem
  - executed: firecrawl scrape of indiacode.gov.in and indiankanoon.org through rr keys --run
  - outcome: fail then success - evidence: first "your team has 0 left, with plan credits resetting at 2026-12-24"; after the first --set, CPA s.69 text and NCDRC results returned
  - why: the shell inherited the pre-rotation environment so the CLI billed the exhausted team; rr --run re-reads the active key
  - next: CLI work goes through --run, MCP work needs a restarted host
- [A3] 2026-12-02 hypothesis: H1 - reasoning: prove which account the MCP speaks for
  - executed: fc_diag.py, fc_diag2.py, fc_diag3.py under uv run
  - outcome: mixed - evidence: fc_diag.py ModuleNotFoundError: No module named 'scripts'; fc_diag2 printed a full fc- key while probing a wrong MCP URL; fc_diag3 "HTTP Error 400: Bad Request" and "Bad Request: the request body is not a valid JSON-RPC message"
  - why: sys.path was missing, the raw header value was not redacted, and the hand-rolled JSON-RPC body was rejected, so the probe never reached a tool call
  - next: drop the direct MCP probe since F5 already proves the key works; read config and process start times instead
- [A4] 2026-12-02 hypothesis: H1 - reasoning: was OpenCode actually restarted?
  - executed: wmic process enumeration
  - outcome: success - evidence: F6
  - why: the new terminal started a second instance while the 15:25 instance survived, and that old instance owns this session's MCP connection
  - next: close PID 15552
- [A5] 2026-12-02 hypothesis: H2 - reasoning: rule out that MCN sits in the exhausted team
  - executed: fc_team.py, GET /v2/team and /v2/auth/profile with MCN and with the old key
  - outcome: fail - evidence: both "HTTPError HTTP Error 404: Not Found"
  - why: those routes do not exist on api.firecrawl.dev v2, so the team identity was never returned; the different billingPeriodEnd values per key still show the keys are not one shared pool
  - next: leave the account id question open; the reset-stamp match (F2) is enough to name the failing key
- [A6] 2026-12-02 hypothesis: none - reasoning: ledger the failures as the owner asked
  - executed: printf append to LEDGER.md with `>>`
  - outcome: fail - evidence: "Writing a file with `>` is blocked. The shell tool already captures output.", verified by LEDGER.md still at 45 lines
  - why: the banned-commands guard blocks redirect writes; the whole call was rejected, not partially run
  - next: wrote the section with the edit tool anchored on `### Artifacts to revert`, which is unique only in aggregate, so one earlier attempt failed with "Found 2 matches"
- [A7] 2026-12-02 hypothesis: none - reasoning: leak check while probing
  - executed: fc_diag3.py printing the request path, fc_team.py printed only fingerprints
  - outcome: fail - evidence: the printed keypath line carried a full `fc-` token in output
  - why: I redacted the body but not the path, so a live key entered the transcript; the probe files were deleted afterwards
  - next: revoke that MCN key and re-add it before relying on it as the pool's funded entry
- [A8] 2026-12-02 hypothesis: the leaked token was MCN - reasoning: A7 assumed the printed value was the active key
  - executed: read the key out of the transcript, `rr keys --fingerprints` comparison
  - outcome: fail - evidence: transcript value `fc-d6bd...da20` is not in the pool; only `36f27fb98d89` (MCN) matched, and the same string was printed by the earlier run
  - why: the leaked token belongs to a Firecrawl account that is not in the key pool, so it cannot be rotated by rr and its owner is unknown
  - next: treat it as an unmanaged live credential; revoke it in the firecrawl.dev dashboard before any further pool work
- [A9] 2026-12-02 hypothesis: a per-section query exists on India Code, which would avoid a 49-credit full-Act scrape
  - executed: webfetch `https://indiacode.gov.in/server/api/discover/search/objects?query=<terms>&limit=N`, then the same URL with `f.dc.identifier.section_number=equals,318` in four forms
  - outcome: partial fail - evidence: the unfiltered query returned real section items with the section text inline; every filtered request answered "Request failed with status code: 422", and the same URL through the MCP scrape returned "Whitelabel Error Page ... There was an unexpected error (type=Unprocessable Entity)"
  - why: that metadata field is not an exposed facet on this DSpace instance, so no documented filter path exists and the fallback stays the Act bitstream
  - next: record it in case-law.md section 1 as not usable as a section API, and keep the Act-page-to-bitstream chain in section 2
- [A10] 2026-12-02 hypothesis: none - reasoning: bad URL construction during the probe
  - executed: two webfetch calls issued against a proxy host URL instead of indiacode.gov.in
  - outcome: fail - evidence: both answered "Request failed with status code: 403"
  - why: fetched output carries proxied source URLs, and I reused one verbatim instead of rebuilding the intended target
  - next: retype the target URL from the site itself; the corrected call returned the expected 422
- [A11] 2026-12-02 hypothesis: H3 - reasoning: A3's hand-rolled JSON-RPC was rejected, so finish the probe properly instead of dropping it
  - executed: `uv run fc_probe.py CHAILLY MCN` - one `firecrawl_search` per identity over a fresh `https://mcp.firecrawl.dev/v2/mcp` session (initialize, `Mcp-Session-Id`, `notifications/initialized`, tools/call, SSE-or-JSON unwrap), REST search and `credit-usage` as controls
  - outcome: red on the target identity - evidence: CHAILLY MCP http=200 GREEN with results and REST 200; MCN MCP http=200 "Insufficient credits ... allowance resets at 2026-12-03T05:13:41.682Z" and REST http=402; MCN `remainingCredits` 0
  - why: the failure follows the bearer, not the rotation; a live connection keeps the bearer it resolved at app start
  - next: name the stale host (A12), then have the owner restart it
- [A12] 2026-12-02 hypothesis: H3 - reasoning: which surface still speaks as MCN, and is any of them holding an inline key
  - executed: `uv run fc_surfaces.py` over the 11 known MCP config files, plus `wmic process` CreationDate for opencode.exe and claude.exe
  - outcome: success - evidence: only two surfaces, both env-referenced (F23); 8 claude.exe from 01:00-01:13 local versus 4 opencode.exe from 17:54-18:02 local against CHAILLY's 16:13 local start (F24)
  - why: the first scan printed nothing for `.claude.json` because the walk captured the `mcpServers` parent, which has no `url` at that level, instead of the `firecrawl` child - fixed by descending on the key
  - next: restart the Claude app to re-resolve the bearer; the fix is a restart, never another rotation
- [A13] 2026-12-02 hypothesis: H3 - reasoning: the kill was approved, but a kill only helps if the relaunched process can read the new value
  - executed: `wmic process where "ProcessId=14136"` parent walk, `taskkill /F /T /PID 14136`, re-enumeration, then `keys.report_stale_bearers` through `fc_stale.py`
  - outcome: partial - evidence: 14136 gone ("no claude.exe running"), then `claude.exe 7740` at 18:19:53 under `powershell.exe 3760` at 01:00:43 (F26); the walk first named `cmd.exe` because the loop broke at the nearest shell, fixed to the outermost
  - why: killing the app is not the fix while its launching shell survives; also `taskkill /F` reached bash as `F:/` and needed `MSYS_NO_PATHCONV=1`
  - next: the shell that must go is 3760 - an owner step, since it is an interactive window

### Guard and tooling failures hit on the way

- IndiaCode free JSON API (eCourtsIndia): answered "gone" - source: probe 2026-12-02 - replaced by MCP-only reading
- Indian Kanoon API: needs a prepaid token, search Rs 0.50 - source: pricing - kanoon.py removed
- curl-based Act fetches: Credit Information Companies Act parsed to 2 sections, which is wrong; Telecom Act 2023 gave 62 sections; TRAI Act, Legal Services Authorities Act, Limitation Act, Carriage by Air Act and RTI Act failed with timeouts, 504 Gateway Time-out or exit 1 - source: background fetch log - whole path abandoned with sections.py and acts.json
- tests/run_tests.py: FAIL "bns lettered section" was the test's own bad assumption, not a parse error - source: test output
- browse MCP on indiacode.gov.in: clicking an Act closed the tab, and a retry timed out on the dropdown selector - source: session 2026-12-02 - replaced by Firecrawl on owner instruction
- rr.py keys --usage: reported used=n/a for Firecrawl although credits left was correct - source: keys.py:627-631 never set used - fixed in 6bba684
- `uv run rr.py keys ...` died on `ModuleNotFoundError: No module named 'yaml'` (then `jsonschema`) - source: traceback through scripts/registry.py:5 - cause: no `.venv`, no pyproject, so uv falls back to the bare uv-managed 3.13 interpreter and the docstring's install line was never run on this box - fixed by `uv pip install pyyaml jsonschema`, which is the form rr.py's own docstring prescribes; a PEP 723 header was rejected because python-modernization bans it
- shell guards: `tail` "Do not redirect output"; bare `python` "Run the script with uv run <file.py> (no flags)"; inline `powershell` "Inline powershell is blocked. The default shell is Git bash"; `>` redirect "Writing a file with > is blocked. The shell tool already captures output"; the ledger append with >> was blocked the same way, so the section was written with the edit tool - source: tool errors above
- edit tool: two calls dropped the path argument (Invalid arguments for tool "edit": path: Missing key); one failed with "Found 2 matches for oldString, but expected exactly one" for `### Artifacts to revert` - source: tool errors above
- Firecrawl billing: one Act scrape cost 49 credits of a 1000 pool, BRUCKNER used=49 - source: credit-usage before and after - consequence: case-law.md now says scrape one Act once and search the saved file

### Decisions

- [D1] 2026-12-02 decided: law and case lookup goes through the Firecrawl MCP only, no API client, no token, no curl - rationale: owner "Pivot to using MCP exclusively instead of trying to find API or imitate using curl" and "firecrawl MCP usage / not browse MCP" - SETTLED - re-open if: Firecrawl becomes unavailable
- [D2] 2026-12-02 decided: scripts/sections.py, scripts/kanoon.py and data/acts.json deleted, tests cover build_letter only - rationale: D1 plus owner "remove any tests you made" - SETTLED
- [D3] 2026-12-02 decided: rotate to the fully funded key MCN - rationale: owner "rotate FC key accurately i.e. the one with all credits"; BRUCKNER 951 and FIRECRAWL_API_KEY 0 dropped - SETTLED
- [D5] 2026-12-02 decided: clear the stale bearer by killing the pre-rotation `claude.exe` PIDs rather than waiting for MCN's allowance reset - rationale: owner chose "Kill the 8 stale claude.exe PIDs now" over quitting the app himself and over waiting ~11h - SETTLED - note: proved insufficient on its own (F26), the launching shell must go too
- [D6] 2026-12-02 decided: `rr keys --set` must not report a rotation as complete while live hosts hold the old bearer; it lists them instead - rationale: owner chose "Yes - list pre-rotation hosts after each --set" over also refusing a 0-credit target, and over leaving the tool alone - SETTLED

### Resume point

- done: PID 15552 closed by the owner, MCP verified on both sites (F10, F11, F12), all four commits pushed
- blocked (owner step): the failing session is Claude Code (`~/.local/bin/claude.exe`), not Claude Desktop. PID 14136 was killed on approval and verified gone, but the relaunched `claude.exe 7740` came up under the still-open `powershell.exe 3760` (01:00:43) and so re-inherited MCN (F26). What remains is an owner step in a window this session must not close: shut 3760 (or open a new terminal) and start `claude` there, then the bearer re-resolves to CHAILLY
- done: `rr keys --set` now names the processes a rotation cannot reach - after the write it prints every live `claude/opencode/codex/chatgpt/kilo/cline` process with its start time and its **outermost** shell ancestor, and says to restart the shell first, because a relaunch from an old shell re-reads the old value (F26, A13); `keys.parse-process-csv` and `keys.stale-bearers-names-outermost-shell` cover it, `rr selfcheck -k keys` 18/18, commit `95b702b`
- open: the hosted-MCP daily allowance is not readable from any endpoint (F21), so "MCP is dead" cannot be predicted from `credit-usage`; the probe is the only signal
- done: the hand-rolled JSON-RPC handshake is replaced by the official client - `fc_probe_mcp.py` (mcp 2.3.0) is 12 lines to a hosted-MCP `firecrawl_search` and reproduces both verdicts: CHAILLY GREEN, MCN RED with the stamp. Wiring per F27. The broken `Client(streams)` form (`TypeError: 'builtins.tuple' object does not support the asynchronous context manager protocol`) was the orchestrator's own transcription, not the first research pass's file: the child verified the on-disk snippet already used the unentered context manager (CORRECTED 2026-12-02). Recipe and both-form evidence live in `references/mcp-client-libraries.md`, commit `3d42572`, second pass `ses_dc92ec71fffegTLpVVb4adXHgo`
- open: the citation audit "Audit all sections and acts mentioned" is unfinished for Telecommunications Act 2023, TRAI Act, Credit Information Companies Act, Legal Services Authorities Act, Limitation Act, Carriage by Air Act and RTI Act; the curl attempts for those are the failures listed above and none was re-read through the MCP
- open: `~/.agents/skills/research-rigorously` still prints `used=n/a` (`diff` reports it differs from the repo copy), and `~/.agents/skills/complaints-and-escalations` does not exist, so the skill is repo-only and no harness loads it
- resolved (was open): "MCP spend is off-pool, 6 calls moved no key's counter; the account named in the MCP error is unmapped to any pool key" - the allowance-first billing explains the unmoved counter and the named account is the bearer's own team (F21, F22, H4)
- open: India Code offers no per-section query (A9), so each Act read costs about 1 credit plus 1 per PDF page
- open: audit of the remaining cited Acts dispatched read-only to `ses_dc9a006b8ffekc06QsCUgwyhLu` (Limitation Act, Carriage by Air, TRAI Act, Telecommunications Act 2023, CICRA 2005, LSA Act ch. VIA, RTI Act, TCCRR Fourth Amendment 2026, CPA 38(10)); results not yet returned
- [F17] The MCP's daily allowance is separate from a key's team credits and is shared by whoever the connection speaks for: after `--set CHAILLY(56b5229ef25b)` reported `used=-25 limit=1000 (1025 credits left)`, an MCP scrape still answered "Insufficient credits ... allowance resets at 2026-12-03T05:13:41.682Z", that stamp being MCN's billingPeriodEnd minus 28 days - source: MCP scrape and credit-usage 2026-12-02 - established 2026-12-02

- [F18] `indiacode.gov.in/search?query=<exact title>` read with the links format returns `/act/<uuid>` hits: `Limitation Act 1963` gave four pages, `Telecommunications Act, 2023` one, `Right to Information Act, 2005` three, while `The Carriage by Air Act, 1972` and `Telecom Regulatory Authority of India Act, 1997` gave none, and `waitFor: 4000` changed nothing for Carriage by Air - source: MCP scrapes and a child session - established 2026-12-02
- [F19] Three of the four Limitation Act hits were 1963 state Acts (Andhra Pradesh, Telangana co-operative bank formation, Maharashtra tax collection); the true one was identifiable only from the bitstream's first lines `(ACT NO. 36 OF 1963)` - source: child session scrapes - established 2026-12-02
- [F20] A `pdf-viewer/<a>/<b>` link's first uuid is not always the `/act/<uuid>` you came from, so the bitstream uuid has to be taken from the link rather than assumed - source: child session (Limitation Act page fc5b5839 linked pdf-viewer/5e69d11a) - established 2026-12-02
- done: two retro passes over the staged transcript (`ses_dc9ac9314ffe2sgdbzXiggceFE`, `ses_dc9a9d8cdffe8cit14HN7euC8O`), each claiming 3711 of 3711 lines read. They contradicted three of my claims: that the law sites were untested, that commits were unpushed, and that the fix reached the installed copy - the first two were wrong (F10-F12), the third was right (the installed copy still prints `used=n/a`).
- done: drift fixes in `bc70bb6` - `SKILL.md` line 15 dropped the dead `indiacode.nic.in` and line 46 now matches `case-law.md` on CLI permission, so one rule reads `MCP primary, firecrawl CLI allowed while the host holds an unrotated key`; `rg -n "nic\.in" SKILL.md` now exits 1 (no match)
- done: `fdf641d` and `bf173db` recorded the bitstream identity check, the index-only `/act/<uuid>/sections` page, `includeDomains`, the published credit table and the robots.txt findings (F11-F16)
- [F28] 2026-12-03 `95b702b` broke the skill's own gate: the full `rr selfcheck` is 137/138 with `FAIL in_app.no-skill-code-starts-agent: ['scripts/keys.py:482', 'scripts/selfcheck.py:2745']` (line numbers after simplify commit `92e9c5a`; before it `keys.py:571`). The detector flags the `claude.exe`/`opencode.exe` literals in `BEARER_APPS` and in the test I added. My earlier "18/18" was `rr selfcheck -k keys` only, so the failure went unseen - source: `uv run rr.py selfcheck -k in_app` exit 1 and the simplify lane's baseline - established 2026-12-03
- [D7] 2026-12-03 decided: LEDGER.md.lock held by `ses_dc9cc8a4effeLyG25y27Qg0XgV` (2026-12-02T09:35Z) cleared and taken by `ses_dc94217edffeDhtYCl2PUkdB0T` - rationale: owner answered "Clear and take it (Recommended)" - SETTLED
- [C1] 2026-12-03 spec: debug-only work -> also "All of scripts inside skills to bare minimal without feature loss" (owner, verbatim, via @code-simplification) - reason: retro finding that a 100-line skill-code change was over-built; owner widened it to every skill script
- [A14] 2026-12-03 hypothesis: none - reasoning: owner ordered the simplify pass; five disjoint fixer lanes, each with a before/after baseline and one commit per skill, `selfcheck.py` read-only
  - executed: 5 lanes (the session runs 2 subagents at a time, so three were queued)
  - outcome: lanes 1-4 done - evidence: `4a11a5c` arr-api-reference, `d704aaf` github-create, `f7f22eb` file-tracker-request (3728 -> 3454 lines, 57 CLI cases + ~90 probes identical); `3ad6dd0` dvd-concert-curation (5 files, +122/-174; `curate.py` 1173 -> 1176, +3, dedupe helpers cost more than they saved); `41f3714` complaints, `d2df7ae` lyric-romanizer, `b76a96f` kotlin, `71c1d9d` language (174 -> 176, +2), `9011803` fast-tests (422 -> 289), `76edf72` decision-form, `863a807` ps-wizard (1725 -> 1541 lines in scope); `92e9c5a` research-rigorously top-level scripts (19 files, +411/-1837; selfcheck pass list identical, 137/138, `rr.py --help` byte-identical)
  - why: lane 5 (phases/, post/, driver.py) is running as `ses_dc76bb3baffe73CHOg9xhQE2kv`
  - next: reconcile all writers, then one full `rr selfcheck` at the settled state
  - skipped, no safe baseline: `fill_request.js`, `verify_request.js`, `test-launch.ps1`, `host.ps1`, `backup_tags.py`, `Apply-Restyle.ps1` and five small dvd scripts that are already minimal
- [A15] 2026-12-03 hypothesis: none - reasoning: owner asked "why do you keep creating and editing scripts inside skills" (retro)
  - executed: `git show 95b702b --stat`: `keys.py` +70, `selfcheck.py` +30 for one approved behaviour (D6)
  - outcome: finding - evidence: over-built (wmic walker, curated `BEARER_APPS` tuple, two checks); one `SKILL.md` line would have covered it (BEA-785)
  - why: no scope check ties an approval to a diff size
  - next: owner decides revert vs relocate (see Resume point)
- done: retro and to-spec child `ses_dc920c847ffeoThaQrmKdDIGJZ` filed BEA-780 to BEA-786 and commented BEA-645 and BEA-779; failure doc `589c5c81-f4f0-4243-ae60-c358fde5fe72` in project skills. The child read lines 1-2673 of the staged file and took 2674-3110 from a checkpoint, so that range is unverified
- open (owner): BEA-780 close `powershell.exe` 3760 and relaunch `claude`; BEA-781 rotate CHAILLY (npx inspector echoed its bearer into a child transcript); BEA-782 D1 (MCP only) vs CLI default for scripts
- [D8] 2026-12-03 decided: remove the stale-bearer helper and document the rule instead - rationale: owner chose "Revert helper, add one doc line (Recommended)" over moving it outside `scripts/` and over exempting the detector; supersedes D6 - SETTLED - re-open if: a rotation again leaves a live host on the old key and the doc line did not prevent it
- [A16] 2026-12-03 hypothesis: F28 - reasoning: hand revert because `92e9c5a` had already rewritten `keys.py`, so `git revert 95b702b` would conflict
  - executed: removed `BEARER_APPS`, `BEARER_SHELLS`, `parse_process_csv`, `process_rows`, `stale_bearers`, `_clock`, `report_stale_bearers` and its call from `keys.py`; removed checks `keys.parse-process-csv` and `keys.stale-bearers-names-outermost-shell` from `selfcheck.py`; added to `SKILL.md` "Key rotation" step 1 that an app relaunched from a terminal opened before the switch re-reads the old key (close it, open a new one)
  - outcome: success - evidence: full `uv run rr.py selfcheck` `136/136 checks passed in 11.59s`, exit 0 (was 137/138); `in_app.no-skill-code-starts-agent` passes with no detector change
  - why: the removed checks were the two tests I added; the rest of the suite is unchanged (138 - 2 = 136)
  - next: BEA-785 is satisfied by the SKILL.md line; BEA-783 (curated app tuple) is moot
- done: phases/post/driver lane `945abc2` (3532 -> 2914 lines, selfcheck pass list order-identical to its baseline); with `92e9c5a` all five lanes are finished and committed
- done: 2026-12-03 `@to-spec` "All remaining work / incorrectly done" published as BEA-809 (project skills, labels Task and Ready-For-Agent, Backlog); BEA-780, 781, 782, 784, 786 re-parented under it. New findings in it: no pre-commit hook is installed (`ls .git/hooks | rg -v sample` printed nothing), although the skill docs say one runs selfcheck, so `95b702b` was committed ungated; `kotlin-modern-syntax/SKILL.md:35` still says `python scripts/scan_antipatterns.py`; BEA-785 reads Canceled and rejects comments ("Could not find referenced Issue") although its rule is committed in `9ff8458`
- [A17] 2026-12-03 hypothesis: none - reasoning: owner "@source-driven-development All of specs rigorously" = work BEA-809 with official sources and executed proof
  - executed: fetched https://git-scm.com/docs/githooks (pre-commit: "Exiting with a non-zero status from this script causes the `git` `commit` command to abort"; bypass `--no-verify`); throwaway repo test (other-only commit exit=0, failing rr change exit=1, passing rr change exit=0); `git config core.hooksPath .githooks`; commit `bbfcb25`
  - outcome: success - evidence: hook ran live at `bbfcb25` and again at `ae80aee`, `136/136 checks passed`
  - why: story 7; `.git/hooks` held only samples before, so `95b702b` was ungated
  - next: the hook is local config per clone (`git config core.hooksPath .githooks`), documented in `research-rigorously/AGENTS.md`; a fresh clone must set it
- done: stories 6 and 11 by lane `ses_dc7522dcbffeYHEMX8YYtp2Pho`: `05e0f52` kotlin SKILL.md now `uv run scripts/scan_antipatterns.py`; `ae80aee` probe embedded in `references/mcp-client-libraries.md` section 6 (Temp copy was gone, rebuilt and re-run: CHAILLY GREEN, MCN RED) plus the npx argv rule
- done: story 15: re-staged transcript (4875 lines, 13 elided markers remain unrecoverable) and read the old range 2674-3113; it confirms the retro's claims (relaunch under PowerShell 3760, snippet error was the orchestrator's, hook never verified on `95b702b`, STOP before the redaction)
- done: story 13 citation audit by lane `ses_dc7521447ffed5nTqsQe8Dpkd7`, MCP only, nominal spend about 60-75 credits plus 10 PDF parses (billed MCP calls draw the invisible allowance, F21). MISMATCH and NOT FOUND fixed in `85beee6`: CICRA "section 18" -> "sections 19 (accuracy) and 21 (correction)"; s.38(10) quoted as enacted ("section 193 and 228"); TCCRR amendment 60/90-day phase-in sentence dropped (auditor found it conflated two schedules); TCCRR 9 "15 days" and "condonation" dropped (not found in the parsed text). Still unaudited: Limitation Act Schedule article, TCCCPR 2018, TCPR 2012, QoS 2024 clause text, BVA 2024 repeal list, three judgments. `complaints-and-escalations/tests/run_tests.py` still has the same 2 failures ("escalation-maps.md no unread markers", "law-map.md no unread markers"), unchanged by `85beee6`
- open (BEA-809): story 14 BEA-785 now answers "Could not find referenced Issue" to get, comment and state change (it read Canceled earlier); story 5 BEA-784 needs a push to the source repo before the installed copy can be refreshed (owner approval); stories 9, 12, 16, 17 and owner steps 1-4 as listed above
- done: retro candidates logged: scope check between an approval and its diff size, batch ledger edits per phase, always run the full selfcheck not `-k`, guard-blocked commands already ruled in `shell-gotchas`

### Artifacts to revert

- C:\\Users\\Lance\\AppData\\Local\\Temp\\opencode\\fc_diag.py, fc_diag2.py, fc_diag3.py, fc_team.py - all four deleted and verified gone (`ls fc_*`: No such file)
- C:\\Users\\Lance\\AppData\\Local\\Temp\\opencode\\fc_probe.py, fc_surfaces.py, fc_probe_mcp.py, fc_stale.py, mcp_api.py - the Phase 1 loop (hand-rolled), the surface scan, the library form that replaces it, the stale-bearer demo, and the API introspection whose answer is now in F27. All print key fingerprints only, never a key. `fc_probe.py` and `mcp_api.py` are superseded and can go; `fc_probe_mcp.py` is the loop to keep for this bug, and `fc_stale.py` is a 9-line driver for `keys.report_stale_bearers` now covered by selfcheck
- The `taskkill /F /T /PID` call that failed with `Invalid argument/option - 'F:/'` is already ruled on in shell-gotchas line 71 (MSYS mangles slash flags; double them or set `MSYS_NO_PATHCONV=1`) - no skill edit needed, the call just ignored the rule
- Harness dirs from the simplify lanes, scratch only, never in a repo: `Temp/opencode/simp/`, `Temp/opencode/dvd-simplify/`, `Temp/opencode/rr_simplify_baseline_passes.txt`, `Temp/fc-abstraction-probe/` (contains `c3.json`, `vsearch.json`); revert: delete the folders and file once the simplify pass is reconciled
- Open: the token `fc-d6bd...da20` printed once into this transcript is live and not in the key pool (A8); owner ruling 2026-12-02 "idc" - accepted risk, no revocation action; it was never pushed to any repo
