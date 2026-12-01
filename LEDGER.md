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

### Artifacts to revert
