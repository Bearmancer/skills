# Verification

Every merged output passes six checks before its folder's sources may delete.
Exact commands and the tolerances that matter:

## The six checks

1. **mkvmerge append exit 0** — default append mapping notices are informational, not
   warnings; archive the full mergeOutput verbatim in the runlog.
2. **Chapters** — count equals movement count, names match tags.json exactly
   (`mkvextract chapters` → rewrite ChapterString → `mkvpropedit --chapters`).
3. **Duration** — output vs Σinputs within max(2 s, 1%). Measure the right thing:
   video-stream duration when present, else format.duration gated on a hard
   no-subtitle assertion (a diverging subtitle track can inflate format.duration).
   ffprobe 9.x returns NO stream duration for these DVD MKVs — the fallback is normal,
   not an error.
4. **Codecs** — video and audio codec names unchanged vs the first input.
5. **Size** — output vs Σinput bytes; a small negative delta (≈ −0.02%) is normal
   container overhead removal; a large delta is a red flag. A size ratio alone never
   proves a defect: a local bitrate above the disc mean inflates it, so confirm with
   the decode and duration checks before calling the file bad.
6. **Full decode** — `ffmpeg -v error -xerror -i OUT -map 0:v -map 0:a -f null -`
   exit 0. Never map subtitle streams (dvd_subtitle has no null encoder). Non-monotonic
   DTS notices at append joins are accepted; anything else fails.

Plus metadata: segment title (mkvinfo) AND global TITLE tag both equal the work title.
Measure the global TITLE with `mkvextract tags <file>` — the TITLE simple tag under the
`Tag` with empty `Targets` is the true global tag. **`ffprobe format_tags=title` is NOT a
reliable global-tag measurement**: FFmpeg's Matroska demuxer falls back to the segment
title when no global TITLE exists, and prefers part/track-level TITLE tags over the global
one (it measured wrong across most of a large library survey). Set the global tag via
mkvpropedit (TargetTypeValue 50 tags XML), then verify with mkvextract, never ffprobe.

## Tool gotchas (this host)

- mkvmerge JSON identification (`-J`): durations in NANOSECONDS (÷1e9); tracks at top
  level (`$j.tracks`); the `--` separator is REJECTED in identification mode.
- mkvpropedit: `--edit info --set title=<t> --tags all:<xml>`; Matroska tags XML lists
  TargetTypeValue 50 (album) before 30 (track).
- Keep output paths ≤ 240 chars; UTF-8 without BOM for tags/chapters XML.
- Read the ffprobe return code and stderr before parsing its JSON: a bad path returns JSON
  without `chapters` or `format`, and indexing it raises `KeyError`.
- Look ffprobe tags up case-insensitively: the key can arrive as `TITLE` or `title`, and a
  case-sensitive validator reports a title that is there as missing.
- Capture subprocess stderr on every ffmpeg/ffprobe call: an exit code such as 255 names no
  cause. A staging directory left by an interrupted run is resumed or purged by name, never
  hit with a bare `mkdir` (`FileExistsError`).
- Chapter cuts with `-c copy` start on keyframes: allow max(2 s, 5%) length tolerance;
  MakeMKV remux drift needs max(10 s, 1%).

## Runlog

`runlog.json` is JSONL — one compressed JSON object per line, NOT one document.
Parse line by line. Row types: `output` (per-output checks, pass, error, mergeOutput,
missingChaptersCount, sourcesCount, resumed; strategy-B rows carry `strategy`,
`ffmpegExit` instead of `mkvmergeExit`, and a `comparison` block) and `folder-summary`
(deletedCount, sourcesRenamed, title-rip evidence; the Python seam emits them on the
strategy-B path with `titleRipsUnchanged` and `coverage`). Resume-verify reads prior
passing rows by output name to skip re-merging an existing output.

## Strategy B (whole-title chapter cuts)

Same gate, different evidence: each output is one keyframe-snapped stream-copy cut out
of the kept `title NN.mkv`, proven against the folder's approved merged output.

- **Runlog rows** carry `strategy: "b"` and `ffmpegExit` (the cut exit, not
  `mkvmergeExit`); resume-verify reads whichever exit key matches the strategy. Each B
  `output` row also carries a `comparison` block: `nameMatch`, `chaptersMatch` +
  `approvedChapters`, `durationDeltaSec`, `segmentBytesMatch`, `globalBytesMatch`,
  `approvedBytes` vs `cutBytes` — a name, chapter or title-bytes mismatch fails the
  output even if every check passes.
- The seam writes a **`folder-summary` row** on the B path: `titleRipsUnchanged`
  (name/size/mtime snapshot of every title rip taken before and after the run) and
  `coverage` (the manifest chapter census: inCuts, keptInRips, ok). The folder passes
  only with every output green AND `titleRipsUnchanged`.
- **Size** — the truth is **range video packet bytes + constant-BPS audio, ±2 %**
  (`rangeVideoBytes + audioBps × range seconds` from the packet index), NOT output vs
  Σinput: the lone input is the whole title rip, far bigger than any cut. `audioBps` is
  sample_rate × channels × bit depth when ffprobe reports a depth; bit-depth-less CBR
  codecs (AC3/DTS/MP2 — common on concert DVDs) fall back to stream `bit_rate` ÷ 8, and
  `checks.size.truth` labels which derivation was used.
- **Duration is dual-gated**: output vs the cut range `max(2 s, 5 %)` — absorbing the
  keyframe-snapped start backoff — AND output vs the approved merged output
  `max(2 s, 1 %)` — the content proof. Both must pass.

## Check command

`uv run scripts/check.py` is the single gate before any publish or purge: it
runs the test files in `scripts/`, `preflight.py` on the target folder, and
`namecheck.py` on every folder holding the disc's files. Exit 0 is required;
any other exit stops the run with sources kept.

## Staging and heartbeat

All checks run on the staged (local) copy. The published library copy is
proven by SHA-256 equality with the staged file plus EBML-header and ffprobe
duration spot checks; identical bytes inherit every staged check, so a
deletion is authorised by the staged pass plus hash equality, never by size.
Decode and silence detection share one ffmpeg read of the file. Long runs
update a `progress.json` beside the runlog per output (step, file, bytes
done, updated-at); a stale heartbeat (no update within the step's expected
window) is a stop to investigate, not a pass.

## Concurrency and resilience

- The driver holds an exclusive per-folder lock (FileStream, Share.None,
  DeleteOnClose — released automatically on crash). A second instance exits clean.
- One heavy job per volume: `preflight.py` lists running `ffmpeg`/`makemkvcon64`
  jobs and exits 1 when one already targets the folder's volume. Queue instead
  of contending; contention is measured, never assumed away.
- ffprobe calls retry 3× with linear backoff; existence checks re-check once after 5 s
  before declaring a file missing. Single-shot probe misses do happen on files that exist
  moments later (scanner or filter-driver blips), and must never decide a folder's fate.
- Run-Batch pre-flights the manifest (parse + folder present) and the driver hash
  before every folder, retries failed folders exactly once, and closes with a census:
  outputs exist, sources deleted, title-rip counts unchanged.
- Stop-don't-repair: first failure stops the folder, sources kept, failure row logged.
  Re-running the folder resumes: passing outputs verify-only, failed ones retry.

## Title toolchain (efficient)

Measured on this host, in ascending spawn cost: mkvinfo is cheapest (segment title only, fragile text),
mkvextract tags next (global tags ground truth), ffprobe slower (unreliable global
title), mkvmerge -J slowest (segment title + duration + codecs, structured JSON, but NO
global tags). Pick by job:

- **Read segment title + duration + codecs**: `mkvmerge -J <file>` — one spawn,
  `container.properties.title` is the segment title, duration in nanoseconds, tracks at
  top level. Preferred over mkvinfo (structured) and ffprobe (more value per spawn).
- **Read global TITLE**: `mkvextract tags <file>` parsed as XML
  (`[xml](... | Out-String)`); the TITLE under the empty-Targets Tag. mkvmerge -J does
  not expose global tags, so this second spawn is required when the global tag matters.
- **Write segment + global title together**: one `mkvpropedit --edit info --set title=<t>
  --tags all:<xml>` call (TargetTypeValue 50). Metadata-only, no remux.
- **Verify a restyle**: re-read segment (mkvmerge -J) and global (mkvextract tags); assert
  both equal the new filename stem. ffprobe is reserved for merge duration/codec checks,
  never for title verification.

**Encoding trap:** `mkvextract tags` emits a UTF-8 BOM, which breaks
the `[xml]` cast ("specified node cannot be inserted... wrong type"). Capture MKVToolNix
output via a Process with explicit UTF-8 decoding and exact
ArgumentList, or strip the BOM (`TrimStart([char]0xFEFF)`) and parse with
`XmlDocument.LoadXml`.

## Delete-after-verify

Movement sources delete only when listed in the manifest, after every output in the folder
passes, in merge mode without -NoDelete. During a merge or strategy-B run, whole-title rips
are snapshotted (name/length/mtime) and must be unchanged.

Whole-disc files delete only through `firstcurate.py`, in the run that verified their
outputs. Per source, every chapter number is in some output's `chapters` and the cut
ranges leave no hole over 2 s from start to end. Otherwise the runlog gets a `source-kept`
row naming what is unproven and the run exits 1. A source with no chapters is never
proven. The census proves the end state on disk.

The original disc (owner, 2026-12-13: keep only the split outputs) deletes in the same
run, after the whole-title sources, when the manifest names it as `discSource`: a
`VIDEO_TS` or `BDMV` folder (or one holding either) with no MKV, or an `.iso`. A
`discSource` of another shape, or one that holds or sits inside the outputs folder,
stops the purge before anything deletes. Rows: `disc-deleted` (path, bytes) or
`disc-already-gone`.

## Whole-title first curation (firstcurate.py)

Cut geometry comes from these two probes; run them before writing the manifest:

- chapter map: `ffprobe -v error -show_chapters -of json <title>.mkv`
- header census: `mkvmerge -J <title>.mkv` (container properties, tracks, chapter count)

Manifest schema: `folder`; `outputs` = one entry per work with `name`, `source`
(whole-title rip), `chapters` (1-based, contiguous, rising), `chapterNames` (one per
chapter, applied in order), `title` (filename stem, no `.mkv`); optional
`deleteAfterVerify` (clip filenames), `discSource` (the original disc), `moves` (relocations), `folderRename`. A manifest
with no outputs must carry `preVerifiedNote` saying who verified the kept works; clips
never delete without it. The six checks are adapted from the merge set: chapters (names
equal), duration (video-stream packets vs the chapter range, 5% or 2 s), codecs (output
equals source), size (the source's own packet sizes for every stream inside the cut
range, within 2% — per-stream bit-rate math fails on mixed tracks, so the truth is the
packet index, not a rate), decode
(the cut and the same section of its source are both decoded; pass only when the cut adds
no error message beyond the source's, after masking numbers and decoder addresses, and its
exit status is 0 or the source's), title (name == segment title == global TITLE). Cuts are stream-copied, so
they land on the keyframe at or before each chapter mark (at most one GOP, ~0.5 s early).

**Keyframe-at-zero precondition.** The first output starts at 0.000 s, so the source needs a
keyframe at or before 0.000 s; otherwise `firstcurate.py` stops with
`no keyframe at/before 0.000s`. Broadcast captures (`.ts`, no chapter marks) often start
mid-GOP. Probe the source before writing the manifest:

- first keyframe: `ffprobe -v error -select_streams v:0 -skip_frame nokey -show_entries frame=pts_time -read_intervals "%+2" -of csv=p=0 <src.ts>`
- per-stream start: `ffprobe -v error -show_entries stream=index,codec_type,start_time -of csv=p=0 <src.ts>`

If the first keyframe is later than 0.000 s, the head before it is an approved loss: record the
owner's ruling and the seconds dropped in `tags.json` evidence, then trim with mkvmerge, which
keeps the cut on the keyframe and shifts timestamps to zero:

    mkvmerge -o <trimmed.mkv> --split parts:<t>- --sync <track>:-<ms> [--sync ...] <src.ts>

Set `<t>` just before the first keyframe, `<ms>` to the keyframe time in milliseconds, and one
`--sync` per track. Verified on a 3sat broadcast: this remux gave a first keyframe at 0.000 s and
`firstcurate.py` passed; a plain `ffmpeg -ss` copy remux left the first keyframe at 0.66–0.82 s.
Re-run the first-keyframe probe on the trimmed file before writing the manifest.

A cut can keep a trailing boundary chapter beyond the declared chapters: validate the output's
chapter list against the manifest's declared chapters and the covers/empty declarations, and re-test.
Every `empty` declaration must measure under 0.5 s and sit disjoint from the covered chapters.
Why: an `empty: [12]` marker overlapped covered chapters 1-12, and chapter 12 was a real work.

Chapter marks: a `--split` remux shifts chapter times (one run placed a mark about 1 s early).
Write owner-supplied chapter times last with `mkvpropedit --chapters <xml>`, then read them back
with `mkvextract chapters -`. mkvmerge `invalid data skipped` warnings are recorded in the
`tags.json` evidence; no gate checks them.

Contract identical to the base seam: existing outputs are re-verified, never
overwritten, first failure stops the folder, locked folders untouched, sources kept until proven,
one lane per folder (`.firstcurate.lock`), runlog beside the manifest as
`firstcurate-runlog.jsonl`.
