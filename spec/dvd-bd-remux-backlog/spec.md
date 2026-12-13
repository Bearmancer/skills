# DVD/BD/SACD disc backlog

## Summary

Finish every open DVD, Blu-ray, BD-A and SACD item in Fibery so that `G:\My Drive\Music\Concerts\Classical` holds only identified, verified works, each folder covered by the gates, and every ticket is closed with evidence. This spec replaces the purged DVD autopilot `0c49f464`, the Convert-Disc ralph `c7d8f419` and the remaining steps of `~/.omc/plans/convert-disc-specs.md`. It adds an accepted-loss route to `filings.py` and non-CD (BD-A, SACD) tagging to `audio-tagging`.

## Decisions and assumptions

- **Keep only the split MKVs** (owner, 2026-12-13). Once a split proves coverage, the run that proves it deletes the whole-disc raw MKV and the original disc (VIDEO_TS, ISO, BDMV). This supersedes the "never delete original discs" line in #710. Why: the owner chose a library of works with no parallel sources.
- **SACDs are in scope** (owner, 2026-12-13: "SACDs were never excluded"). The owner's 2026-12-08 deferral on #411 named BD-A and Digital Media only. The SACD deferral in #647, #648, #671 and #687 was a handoff copying error. Ordering stays as the owner set it in #710: the Karajan 1970–79 SACD goes last.
- Missing works #211, #378, #379, #380, #381 and #382 are accepted losses (owner, 2026-12-13). Each is recorded by name, and no re-acquisition is done.
- The #403 sub-120 s titles of Toscanini Volume-1/3/4 and MAHLER5/6 are accepted losses (owner, 2026-12-13). Drive Trash is left to expire.
- An accepted loss is recorded as a `flags[]` entry `{key: lossAccepted, detail: <title_file>, …}` in the disc's `tags.json`, and `filings.py` honours it. Flags are the one hand-written part of `tags.json` (skill rule). Why: today `filings.py` has no route that clears a "title with no file anywhere" row, so AC-3 could not pass otherwise.
- Styriarte 2014 gets a researched `tags.json` (owner, 2026-12-13). This replaces the 2026-12-11 accepted loss (#673).
- Unidentified works: an agent researches each disc and proposes a work per part with evidence. The owner approves each disc's mapping before any merge or rename.
- The Salzburg B2_t00/B3_t01 bonuses (#384) are cut with the Salzburg split if their source still exists. Otherwise they are recorded as a loss.
- #404 and #405 have landed on disk: commits `bcc6d58` and `036e736`, and the Pastoral file is renamed. They close only after their own done-check gates run green.
- The ralph `c7d8f419` left no stories: its session folder holds only HUD state, and `~/.omc/prd.json` is a blank stub. Its intent lives in `convert-disc-specs.md`, which stays as this spec's evidence base. The run's state is purged, and #692 and #694 close as superseded.
- `Raw\The Art of Gilels\work\` no longer exists, so that #710 item closes as gone.
- Fibery re-audit (2026-12-13) found one item that is not in #710: the 3sat styriarte 2014 disc. Its 10.98 GB whole-concert MKV still sits in a second folder (`2014 - Mozart styriarte (Harnoncourt, Concentus Musicus Wien)`) beside the three split symphonies. It is the same byte total, so the split is likely complete.- Out of this spec, found by the audit: #414/#667 (Emby box art for CD boxes) and the CD box tagging in #648. The disc-artwork ralph `c31a804d` has no state on disk.
- Disk is truth: a ticket or plan item changes state only on a gate's exit code or output read from disk.
- Existing skill rules hold unchanged: stage locally and publish once, no sub-minute standalone cuts, the 240-character path budget, filename == title at cut time, and a work is never guessed.
- BD-A/SACD tagging lives in the `audio-tagging` skill. ADR 0019 (the CD-only `audio tag` rule) is in the Tagging project's repository, which the plan locates first.
- Sibelius/Lintu: only BD1 is processed. BD2 and BD3 are accepted losses (owner, 2026-12-13), because no source exists on any drive.
- Rossini/Solti: the 3 uncut title cards (ch 1, 8, 17) are accepted losses (owner, 2026-12-13).
- Karajan Live in Berlin 1953–69: each ISO is deleted in the run that proves its FLACs (owner, 2026-12-13). This is the same "keep only split" rule as the DVDs.

## Out of scope

- Re-acquiring any lost work or restoring anything from Drive Trash.
- Changing the gates beyond the accepted-loss route (AC-4) and what an AC below requires.
- Pop concerts and Spoken Word content other than refiling what a split produces.
- CD (Red Book) boxes and CD tagging.

## Acceptance criteria

Gates and library state:

- AC-1: When the backlog is done, `namecheck.py "G:\My Drive\Music\Concerts\Classical"` shall exit 0 and print `0 finding(s)`.
- AC-2: When the backlog is done, `closecheck.py` over every folder this spec created or changed shall exit 0.
- AC-3: When the backlog is done, `filings.py` over Concerts and Spoken Word shall exit 0.
- AC-4: When a `tags.json` carries an accepted-loss flag naming a `title_file`, `filings.py` shall not list that title under "no file anywhere". If a flag names a title that does exist on disk, then `filings.py` shall report the flag as stale and exit non-zero.
- AC-5: When the backlog is done, every top-level folder under `Classical` shall match the year-prefix pattern `^\d{4}(-\d{2}(-\d{2})?)?( to \d{4}(-\d{2}(-\d{2})?)?)? - \S`.
- AC-6: When the backlog is done, no top-level folder under `Classical` shall be named `Undated - …`, and no media file shall be named `Unidentified work …`.
- AC-7: When the backlog is done, no file under `Classical` shall have the extension `.vob`, `.ifo`, `.bup`, `.iso` or `.m2ts`, and no folder shall hold only images or scans.
- AC-8: When the backlog is done, `Concerts\Raw` shall contain no disc folder, except one the owner has kept by name in the LEDGER.
- AC-9: When the backlog is done, every media file under `Classical` shall sit in a folder whose `tags.json` `filings.py` covers (#383).
- AC-10: If a path under `Classical` is 239 characters, then the path-length check shall pass.
- AC-11: If a path under `Classical` is 240 characters, then the path-length check shall pass.
- AC-12: If a path under `Classical` is 241 characters, then the path-length check shall fail and name the path.

Per-disc processing:

- AC-13: When a split's outputs pass verification (Matroska opens, duration within ±15 s of the source, decode windows clean, every chapter in exactly one output), the run shall delete that disc's whole-disc MKV and original source in the same run.
- AC-14: If any output of a disc fails verification, then the run shall stop that disc, keep every source and every passing output, and write the failure to the disc's LEDGER. Deletion is all-or-nothing per disc, and no output is overwritten on re-run.
- AC-15: When the unsplit discs (Gilels BoMB 033-663, Bernstein DG 073 4514, Salzburg C Major 7.29204) are processed, each folder shall hold one MKV per work and no multi-work MKV.
- AC-16: When Tchaikovsky Festival and Sibelius/Lintu BD1 are processed, their works shall be published under `Classical` with a `tags.json`. Sibelius BD2–3 and the Rossini title cards shall carry accepted-loss flags (AC-4).
- AC-17: When an agent proposes a work identity for an unidentified part, the proposal shall cite at least one evidence source (booklet, catalogue entry, or chapter-length match). No merge or rename shall run until the owner approves that disc's mapping.
- AC-18: If no evidence identifies a part, then the agent shall leave the part named descriptively and report it, and shall not invent a work.
- AC-27: When the 3sat styriarte 2014 disc is closed, `closecheck.py` shall prove that the three Symphony 39–41 MKVs cover the 10.98 GB `Unidentified Mozart concert` MKV, and the run shall delete that whole-concert MKV and the empty `Raw\3sat_styriarte_2014` folder. If coverage fails, then both shall stay.
- AC-28: When the two styriarte folders are reconciled, the library shall hold one folder for that concert.
- AC-19: When the Mehta/Uchida chapters 13–17, the Mehta specials and the Samson B1 piece are resolved, the music shall be filed under `Classical` and spoken word under `Spoken Word`, each with a `tags.json`.

Audio discs (Karajan BD-A and SACD):

- AC-20: When Karajan Live in Berlin 1953–69 discs 2–24 are extracted, each disc shall yield FLAC files whose count equals its ISO track count. Each ISO's SHA-256, recorded before extraction, shall be unchanged until verification passes. The same run shall then delete that ISO. If verification fails, then the ISO shall stay.
- AC-21: While any earlier disc in the queue is open, the Karajan 1970–79 SACD shall not be processed.
- AC-22: When the Karajan 1970–79 SACD (20 FLAC discs) is processed, every track shall carry tags from the `audio-tagging` non-CD route, and the folder shall pass AC-5 and AC-9.
- AC-23: When `audio-tagging` is given a BD-A, SACD or Digital Media box, the skill shall state how to choose the release, lay out the discs and feed rows to the tag command. The Karajan Tchaikovsky BD-A shall be tagged through it.
- AC-24: If a box is passed to the CD-only `audio tag` path, then non-CD mediums shall still yield 0 rows, unchanged from ADR 0019.

Tracker:

- AC-25: When an item lands, its Fibery issue shall be set Done (or Canceled for accepted losses), with a `Dev/Comments` line naming the gate output or the loss. `Dev/Description` is not rewritten.
- AC-26: When the backlog is done, no Dev/Issue covered by this spec (#210, #211, #378–#384, #403–#405, #411, #648 (its disc lines), #671, #692, #694, #710) shall be in state Todo, and no open issue shall describe an SACD as deferred or excluded.
