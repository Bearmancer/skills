---
name: dvd-concert-curation
description: "Turn ripped classical or concert DVDs into a library of full works: classify, merge movements, cut whole-disc rips, verify coverage."
---

# dvd-concert-curation

Turn folders of ripped concert DVDs into a library of **full works**: one verified,
chapter-named file per musical work, plus named talks and extras, with a researched
metadata record beside every folder.

## Ground rules

- **Only full works are kept.** A whole-disc or whole-title file never stays beside the
  works cut from it; renaming it after the concert or folder does not make it a work.
- **Delete in the step that splits:** in the run that proves its outputs, never via a
  separate delete script or watcher.
- **Coverage before deletion.** Every title and chapter of a source, and its full running
  time, lies in a verified output, or the owner approves the loss by name. A check that
  cannot run is a stop, not a pass. `firstcurate.py` has no approved-drop mechanism: every
  chapter sits in exactly one output or the source stays, so fold master logos, fades and
  other trivial tail into the adjacent credits output.
  An owner-approved loss is applied to the source first, as a named trim (see
  `references/verification.md`, keyframe-at-zero precondition), so the manifest covers what remains.
- **No sub-minute standalone cuts.** A stream-copy cut starts at the previous keyframe, so
  a segment under ~60 s overshoots its byte expectation past the fixed ±2 % size gate
  (measured +2.74 % on an 18 s card; 39 s passed). Fold short cards, bumps and credits into
  the neighbouring work as an extra chapter instead of cutting them standalone.
- **Stop, don't repair.** The first failure in a folder stops it and keeps every source.
  Re-running resumes: passing outputs are re-verified, never overwritten. A
  keyframe-at-zero failure is fixed by an owner-approved hand trim of the source, never by the script.
- **Name early.** Every MKV, staged rips and unidentified clips included, gets a
  descriptive name once ripped or sorted: at naming and cut time filename == segment title == global
  TITLE (a later plain rename leaves the stored title). Describe what is visible; never guess a work, performer or date.
- **Census recursively.** Every count of discs or files recurses to `VIDEO_TS` folders
  and MKVs; a top-level listing is never evidence.
- **Library only.** Finished work lives only in `<library>` (this machine's concert
  library), filed `Classical/` or `Pop/`. Raw discs (whole-disc or whole-title rips
  pending a split) live only in `<library>/Raw/`; a split moves them into their genre
  folder and deletes the raw in the run that proves coverage. A download volume holds
  only the untouched source `VIDEO_TS`, `BDMV` or `.iso` until that run.
- **Keep only the split outputs** (owner, 2026-12-13). Once a split proves coverage, the
  original disc goes too: name it as the `firstcurate.py` manifest's `discSource`, and
  the passing run deletes it after the whole-title sources (`disc-deleted` row). The
  run refuses a `discSource` that is not a disc or that holds the outputs.
- **Per-machine paths.** `<library>`, `<raw>` (`<library>/Raw`) and `<staging>`
  (fast local disk) resolve from `DVD_LIBRARY`/`DVD_STAGING` environment variables
  when set, else this machine's defaults (library `G:/My Drive/Music/Concerts`,
  staging `%TEMP%/dvd-staging`), and the scripts' raw-disc root from `DVD_SOURCES`
  (default `D:\DVDs`). MKVToolNix, ffprobe and ffmpeg are found on PATH only. Another
  machine sets the variables; no path in this skill is edited to move machines.
- **Stage locally, publish once.** Rip, decode-gate, silence-detect and split in
  `<staging>`, then copy verified outputs to `<library>` in one sequential pass.
  The library copy proves itself by SHA-256 equality with the staged file plus
  EBML/ffprobe spot checks: identical bytes inherit the staged decode gate, so no
  check is weakened or re-run at library speed. A rip is valid only once it opens
  as Matroska (EBML header, finalized), its ffprobe duration matches the IFO within
  ±15 s and strict decode windows are clean; size alone is never proof.
- **One pass per file.** Decode gate and silence detection run in a single
  ffmpeg invocation over one read of the file. Successive discs pipeline across
  volumes (rip disc N+1 while disc N gates while disc N−1 publishes); two heavy
  jobs never share a volume.
- **Staging discipline (C: is speed, never storage).** `<staging>` is the sole
  fast-disk location: one subfolder per disc, one disc at a time, nothing else
  writes there. `preflight.py` refuses the disc unless the staging volume holds
  3× the source size free (rip + outputs + work files), so a run never fills the
  disk mid-gate. The publishing run purges its staging subfolder after the library
  hash matches, so staging is empty after every disc. A leftover subfolder is a
  failed run to resume or purge by name. A full staging volume queues the disc,
  never spills onto another drive: location sprawl is what this rule prevents.
- **One heavy job per volume.** Before any rip, decode or silence pass, run
  `uv run scripts/preflight.py`; it refuses a second heavy job on a busy volume.
  Rips and gates on different volumes may overlap.
- **Script-first.** `curate.py`/`firstcurate.py`/`Run-Batch.ps1` run the pipeline;
  the agent supervises, handles exceptions and records decisions. Each step is one
  script invocation, never hand-issued rip/gate/split commands. Completion is an
  exit code (`FOLDER PASS`, `namecheck` rc 0), never a prose claim.
- **Heartbeat.** Any run over 10 minutes writes a progress file (step, file,
  bytes done) beside its runlog, updated per output. A supervisor reads that file,
  never process lists.
- **Preflight once.** The first worker on a disc writes `preflight.json` (tools,
  free space, lock holder, source census, qB save path read through
  arr-api-reference); later workers read it instead of re-probing.
- **qBittorrent via arr-api-reference.** All qBittorrent work (add, category,
  save path, state) goes through the `arr-api-reference` skill and its
  `arr_scripts.py`; never re-derive the qB WebAPI, endpoints or credentials here.
- **No-clobber rips.** A re-rip writes a NEW file. An existing rip or output is never
  replaced through an auto-answered overwrite prompt; a partial leftover is owner-gated.
- **Hash twins before ripping.** Two same-size files of one name with different timestamps
  are SHA-256 hashed both before the rip; identity is never read from name, size or mtime.
- **tags.json first.** The folder's `tags.json` supersedes filename parsing and web
  lookups, and is never hand-edited. Corrections go in a `--research` JSON keyed
  `"<title_file>|<chapter>"`.
- **Disk is truth, tickets are claims.** A ticket status, handoff or comment never
  replaces a stat of the file. Before dispatching on a ticket, read its status
  and run `namecheck.py` on its folder; before marking a ticket Done, run
  `uv run scripts/closecheck.py "<path>=<bytes>" ...` over every file its comment
  names. A Done ticket whose closecheck exits 1 is reopened, never trusted.
- **One writer per folder**, held by the folder lock.
- **Folder name is `<recording years> - <DVD title>`**: the years of recording (`1967 to 1970`, `1983-09 to 1984`), then the printed DVD title, so every disc folder sorts by when it was recorded.
- **Flat unless several DVDs.** A single DVD's works sit directly in its folder. Only a set of several DVD images gets one subfolder per disc, and the years go on the top-level folder only (owner 2026-12-05).
- **Watch every run to its end.** Starting a background or scheduled run finishes no
  step: read its final result and check the files on disk before reporting.
- **Two classes only: music and spoken.** An intro or outro folds into its work as a
  chapter. A standalone talk, interview, commentary, rehearsal film or documentary is
  spoken, filed in the spoken-word library, never beside the works: whole
  programmes to `<spoken>/Video/<person>/`, disc bonuses to `<spoken>/Extras/<person>/`,
  interviews to `<spoken>/Interviews/<person>/`, rehearsal films to
  `<spoken>/Rehearsals/`. Keep the filename; only the folder moves. Record each move as
  `flags[]` `{key, chapters, detail}` in the disc's `tags.json` with
  `key: nonMusicRelocated` (or `nonMusicDupesRemoved`, `nonMusicOutputAbsent`), naming the
  destination path and the proof. A work the owner accepts as lost is a flag
  `{key: lossAccepted, detail: "<title_file>; owner <date>"}`: `filings.py` stops listing it
  as missing and reports the flag if the file turns up. Flags are the one hand-written part of `tags.json`; they
  change its sha256, so a manifest pinned to that folder must be re-planned before a re-cut.
- **Every media folder is recorded.** A folder holding an MKV carries `tags.json`, in the
  folder or its parent. Media under a folder with no `tags.json` is a filing gap.

## Pick the tool by rip shape

| Folder holds                                                | Tool                                                                                            |
| ----------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| Whole-disc or whole-title files to cut into works           | `uv run scripts/firstcurate.py <manifest.json>`                                                 |
| Per-movement rips (`Ttt-cc - …`, `NN - …`) to merge         | `uv run scripts/curate.py plan`, then `merge`, then `verify`                                    |
| An approved plan to re-cut from `title NN.mkv` (strategy B) | `uv run scripts/curate.py plan <folder> --strategy b --manifest <approved.json> --out <b.json>` |

```
uv run scripts/curate.py plan   <folder> [--research overrides.json] --out manifest.json
uv run scripts/curate.py merge  <folder> --manifest manifest.json --out-dir <dir> --approved-by "<owner ruling>"
uv run scripts/curate.py verify <folder> --manifest manifest.json --out-dir <dir>
```

`firstcurate.py` is the only tool that deletes whole-disc files. `curate.py` deletes
only vacuum leftovers, and `Invoke-Merge.ps1` deletes movement sources only. To remove a
whole-disc file left beside existing works, write a `firstcurate.py` manifest whose
outputs are those works: it re-verifies each against the source, then applies the
coverage rule. Content found only in the whole file (reported by strategy B as kept in
the title rip) becomes its own named output first.

**Vacuum leftovers.** MakeMKV leaves short authored-title clips (`A1_t00.mkv`) beside
the main programs. A `firstcurate.py` manifest's optional `"vacuum": "vacuum.json"`
drops a folder's `_t0N` clips in the run whose strict verify passed, just before its
verified originals delete. For already-curated folders,
`uv run scripts/curate.py vacuum plan <root> ... [--manifest m.json ...] --out vacuum.json`
lists every `.*_t0\d.mkv` filename match case-insensitively per folder and changes
nothing; `vacuum apply <root> ... --plan vacuum.json --approved-by "<owner ruling>"`
deletes only after a drift-free re-scan and each residue folder's evidence — its
manifest recorded in the plan, a `pass: true` runlog row for every output, each output
on disk with its recorded bytes — and any stop keeps every source. Never deleted:
matches under `_rips`, names listed in an approved manifest, and folders whose MKVs are
all matches (unsplit whole-title rips). Matches and deletions land in
`vacuum-runlog.jsonl`; re-runs are idempotent and the census ends at `residue: 0`;
nothing is archived or moved.

## Handoff pointer

A Desktop handoff for this skill is the newest `DVD-curation-handoff-*.md` on the
Desktop; its first line names the ticket. Before any disc work read that ticket and
the lane's handoff issue, re-read every sub-issue status and run `namecheck.py` over
`<library>` and the spoken-word library: the handoff's state ages, the disk does not.
One subagent per disc, bound to one disc folder end to end.

## Model tiering

The supervising agent plans, rules on exceptions and writes the tracker. A cheaper
tier may run scripts and read heartbeats, never hand-drive steps or diagnose a failed gate.

## Pipeline

0. **Preflight.** Run `uv run scripts/preflight.py <folder>`; record
   `preflight.json`. _Done when_ it exits 0 (no competing heavy job on the
   volume, tools present, source census recursive).

1. **Research.** Fill or refresh `tags.json`: composer, work, movements, performers,
   performance date, venue, kind, confidence, evidence URLs. Method and schema:
   `music-lookup-artists/references/dvd-tags-json.md`. MusicBrainz lookups: `audio-tagging` skill.
   _Done when_ every chapter of every title has an entry and gaps carry explicit flags.

2. **Manifest.** Map every source chapter to exactly one output or an approved drop.
   Naming, sanitization and extras folding: `references/naming-and-chapters.md`.
   _Done when_ no chapter is unclassified and the owner has approved any judgement call.

3. **Split or merge, verify, publish, delete.** Run the tool from the table in the
   local work folder. Manifest schema, the checks and runlog rows:
   `references/verification.md`. Publish the passing outputs to
   `<library>/Classical/` or `<library>/Pop/` and hash-verify there.
   _Done when_ the run's last line is `FOLDER PASS`, each `source-deleted` row matches a
   file now gone, and the outputs exist in the library. A `source-kept` row lists what is
   unproven; fix the manifest or ask the owner.

4. **Name and leftover check.** Run on every folder holding the disc's files, including
   the source disc folder, extras, staging and temporary work folders:
   ```
   uv run scripts/namecheck.py <folder> [<folder> ...]
   ```
   It flags default names, a key or nickname in a filename, titles that differ from
   filenames (key and nickname stripped from both; MKV titles are not edited), files
   whose chapters repeat two or more siblings, `VIDEO_TS` folders and disc image files
   (`.vob .ifo .bup .iso .m2ts`) left behind, paths over 240 characters, and folders
   holding only images outside a named art folder (`Scans`, `Booklet`, ...).
   Repeat detection needs chapters, so in a folder with fewer than three videos also
   compare running times by hand.
   _Done when_ it exits 0.

5. **Close out.** Run `closecheck.py` over every kept output, the library-wide
   `namecheck.py --library <library>/Classical` (every top-level folder then needs its
   recording years) and `filings.py` (Concerts and Spoken Word); _done when_ all three exit 0
   and a recursive census (`VIDEO_TS` folders and MKVs) of every touched folder finds no file
   a verified output already covers. Any such file fails the close-out.
   Record decisions in the owning LEDGER and report per folder. Purge the
   work directory only after a search shows it holds no media that exists nowhere else.

## Filing audit

```
uv run scripts/filings.py [<library> [<spoken>]]
```

Roots come from `DVD_LIBRARY`/`DVD_SPOKEN`. It reports six gaps, each an exit 1: a
standalone non-music file filed inside the concert library (its `tags.json` title is
majority `talk`, or its name is spoken-word shaped with no record); the same programme
filed in both libraries (equal ffprobe duration and stream signature); a folder holding
media with no `tags.json`; a `tags.json` title whose file sits in either library under
another name — a relocation without a flag (key and nickname ignored, so a plain
rename never reports); a `tags.json` title whose file exists
nowhere, unless a `lossAccepted` flag names it; and a `lossAccepted` flag whose file exists. Source-shaped names (`title NN.mkv`, `A1_t00.mkv`, `*_tNN`, `VTS_NN_N`),
`(title rip)` variants and a title named after the folder's own `disc` field (the
whole-disc file, deleted in the run that split it) are inputs, not outputs, and are
skipped. Reads only.

Probe with the right tool: `mkvmerge -J` gives duration and segment title but reports
chapters as `{"num_entries": N}` only, and needs a Windows-style path (a Git-bash
`/g/...` path fails with `open file error`). Chapter names come from
`mkvextract chapters`; duration plus stream signature from `ffprobe -show_format
-show_streams`. `.incomplete` and `_rips` hold raw staged discs, not filings: both are
skipped.

## Title restyle (existing library)

For a merged library with default or incoherent titles or the old naming style:

1. **Survey** every MKV (segment title via `mkvmerge -J`, global TITLE via
   `mkvextract tags`) and folder name.
2. **Map** each folder and file to its new name and get owner approval.
3. **Apply** with `scripts/Apply-Restyle.ps1` and the mapping JSON (`-PreflightOnly` and
   `-VerifyOnly` modes). It edits metadata and names without re-merging.
4. **Verify** with step 4 of the pipeline.
