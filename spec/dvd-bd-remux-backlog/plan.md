# Plan: DVD/BD/SACD disc backlog

Spec: `spec.md` (AC-1 to AC-28).

## Design

- **Code (test-first).** All code changes are in `dvd-concert-curation/scripts`, following the `expect(name, cond)` test style:
  - `filings.py` honours a `lossAccepted` flag and reports stale flags.
  - `namecheck.py` checks the year prefix on every top-level folder, disc-image leftovers and the 240-character path budget.
  - After each change, the installed copy under `~/.agents/skills` is refreshed by copy and checked by SHA-256.
- **Library (G:).** Existing tools only (`firstcurate.py`, `curate.py`, `closecheck.py`, `namecheck.py`, `filings.py`), following the skill's pipeline.
  - Deletion of whole-disc MKVs and original discs happens only inside the proving run (`firstcurate.py`/`curate.py verify`), never through a separate delete script.
  - The one exception is the Karajan ISOs. The Toolbox audio tool does not delete, so each disc runs extract, verify and delete in one PowerShell block, and the block keeps the ISO on any failure.
- **Owner gates.** The work-identity proposals for the 5 Undated discs wait for the owner's approval (T14).
- **Tracker.** Fibery issues move only on gate output. Records go in `Dev/Comments`; `Dev/Description` is never edited.
- **Not using:**
  - the purged DVD autopilot or ralph state;
  - a retitle script for stored MKV titles (ruling B);
  - backups or snapshots (standing ruling).

## Phase 1: Tracker truth and gate code

- [ ] T1 (#404 closed 2026-12-14; #405 waits on T8, which renames the Jupiter file): Run #404/#405's done-checks and close both: `test_namecheck.py`, `test_filings.py`, `check.py`, SHA-256 of repo vs installed copy, library-wide `namecheck.py` (AC-1, AC-25). Verify: every command exits 0 and the Fibery state reads Done.
- [x] T2: `filings.py` honours the `lossAccepted` flag and reports stale flags. Failing-first cases in `test_filings.py`: a flagged missing title is not listed, a flag naming an existing file is reported, an unflagged missing title is still listed (AC-4, AC-3). Verify: `uv run test_filings.py` exits 1 before the change and 0 after.
- [x] T3: `namecheck.py` checks the path budget. Failing-first cases at 239 and 240 (pass) and 241 (finding naming the path) (AC-10, AC-11, AC-12). Verify: `uv run test_namecheck.py` prints `PASS`.
- [x] T4: `namecheck.py` flags a top-level folder that fails the year-prefix pattern, a `.vob/.ifo/.bup/.iso/.m2ts` file, and a folder holding only images. Failing-first, with guard cases for the nested multi-DVD folders (ruling D) (AC-5, AC-7). Verify: `test_namecheck.py` `PASS`; `check.py` exit 0.
- [x] T5: Docs. Add the `lossAccepted` flag, and rewrite the keep-only-split ruling (original disc deleted after coverage) in place in `SKILL.md`, `references/verification.md` and `references/naming-and-chapters.md`. Refresh the installed copy (AC-4, AC-13). Verify: SHA-256 is equal for every edited file.
- [x] T6: Record the accepted losses as `lossAccepted` flags, then cancel each ticket with a `Dev/Comments` line:
  - #211, #378–#382 (missing works);
  - #403 (sub-120 s titles, one `Media\LEDGER.md` line per disc);
  - the Rossini title cards;
  - Sibelius BD2–3.

  (AC-16, AC-25.) Verify: the matching `filings.py` rows are gone and each issue reads Canceled.
- [x] T7: Close #692, #694 and the disc lines of #648/#649 as superseded by this spec, and close the #710 Gilels residue item as gone (AC-25). Verify: re-query shows the states.
- CHECKPOINT

## Phase 2: Finish what is already in the library

- [ ] T8: Styriarte 2014:
  1. Research its `tags.json`.
  2. Build a manifest covering the 10.98 GB concert MKV with the three symphony outputs.
  3. Re-run `firstcurate.py`: it re-verifies the outputs and deletes the source in the same run.
  4. Merge the two folders into one, and remove the empty `Raw\3sat_styriarte_2014`.

  (AC-27, AC-28, AC-9, AC-13.) Verify: `closecheck.py` and `namecheck.py` exit 0 on the folder.
- [ ] T9: Split Gilels BoMB 033-663 (Grieg + Tchaikovsky PC1) (AC-15, AC-13, AC-14). Verify: `closecheck.py` exit 0; one MKV per work.
- [ ] T10: Split Bernstein DG 073 4514 (3 works) (AC-15, AC-13). Verify: as T9.
- [ ] T11: Split Salzburg C Major 7.29204 (5 works). Cut the B2_t00/B3_t01 bonuses if their source exists, else flag them `lossAccepted`. Close #384 and #210 (AC-15, AC-13, AC-25). Verify: as T9, and `filings.py` shows no Salzburg row.
- [ ] T12: Stray folders:
  - `Mehta_Uchida`, `The Art Of Gilels` and `L. Bernstein … medici arts` hold only covers or scans; move those images into their works' folders.
  - Move `Tchaikovsky Festival` (a flat VIDEO_TS) to `Raw`.

  (AC-7, AC-5.) Verify: T4's checks report no finding for these folders.
- [ ] T13: #383: write a researched `tags.json` for each of the 8 folders, then close #383 (AC-9). Verify: the `filings.py` "folder with media and no tags.json" section shows 0.
- CHECKPOINT

## Phase 3: Rip, identify and publish the queue

- [ ] T14: For each of the 5 Undated discs (Bernstein medici, Gergiev, Janis, Menuhin, St Petersburg), research the programme and propose a work per part, each citing evidence. Present all 5 for owner approval (AC-17, AC-18). Verify: owner approval is recorded in each disc's LEDGER.
- [ ] T15: Merge and name the approved works with `curate.py plan/merge/verify`. Delete the Raw sources in the proving run. Leave unproven parts named descriptively (AC-6, AC-13, AC-14, AC-8). Verify: no `Undated -` folder and no `Unidentified work` file remain; `closecheck.py` exit 0.
- [ ] T16: Tchaikovsky Festival: rip, decode-gate, cut and publish (AC-16, AC-13). Verify: `closecheck.py` and `namecheck.py` exit 0.
- [ ] T17: Sibelius/Lintu BD1: cut the 2 title rips into symphonies and publish (AC-16, AC-13). Verify: as T16.
- [ ] T18: Mehta/Uchida chapters 13–17, the Mehta specials (to Spoken Word) and the Samson B1 piece: research, cut and file, each with `tags.json` (AC-19). Verify: `filings.py` shows no row for these discs.
- [ ] T19: Empty `Concerts\Raw` of every processed disc (AC-8). Verify: `fd` lists no disc folder in `Raw` beyond ones the owner kept in the LEDGER.
- CHECKPOINT

## Phase 4: Audio discs and close-out

- [ ] T20: Locate the Tagging (Toolbox) repo and ADR 0019. Write the non-CD route (BD-A, SACD, Digital Media: release choice, disc layout, how rows reach the tag command) in `audio-tagging/SKILL.md`. Add a Toolbox test proving that `audio tag` still yields 0 rows for non-CD mediums (AC-23, AC-24). Verify: Toolbox tests pass; skill copy SHA-256 equal.
- [ ] T21: Tag the Karajan Tchaikovsky BD-A through the new route, then close #411 and #671 (AC-23, AC-25). Verify: dry run reports `Errors 0`, the write succeeds, and a re-read shows the tags.
- [ ] T22: Karajan Live in Berlin 1953–69 discs 2–24. Per disc:
  1. Record the ISO's SHA-256.
  2. Extract the audio.
  3. Check that the FLAC count equals the ISO's track count and that the SHA-256 is unchanged.
  4. Delete the ISO in the same block.

  (AC-20.) Verify: 23 discs report pass, and no ISO remains for a passed disc.
- [ ] T23: Karajan 1970–79 SACD, last: tag its 20 FLAC discs through the non-CD route and file the folder to pass the year-prefix and `tags.json` checks (AC-21, AC-22). Verify: the tags re-read; `namecheck.py` and `filings.py` show no row for it.
- [ ] T24: Final gates:
  - library-wide `namecheck.py`;
  - `closecheck.py` over every changed folder;
  - `filings.py`;
  - the AC-6/AC-7/AC-8 sweeps;
  - a Fibery query that no covered issue is Todo and none calls an SACD deferred.

  Close #710 (AC-1, AC-2, AC-3, AC-5 to AC-12, AC-25, AC-26). Verify: every gate exits 0, and the query returns 0 rows.
- CHECKPOINT

## Risks

1. **Deletions on G: sync to Drive with no rollback** (standing ruling). Mitigation: delete only inside a proving run; pilot one disc per phase before the batch.
2. **Owner approval (T14) can stall Phase 3.** Mitigation: T16–T18 do not depend on T14 and run meanwhile.
3. **The Toolbox repo path is unknown in this repo.** Mitigation: T20 locates it first; Phase 4 waits only on T20.
4. **Paths can exceed 240 after naming works.** Mitigation: T3's check runs in every per-disc verify; shorten names before publishing.
5. **Space on staging (C:) and G: during rips.** Mitigation: one disc at a time in staging (skill rule); check free space before each rip.
