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
   container overhead removal; a large delta is a red flag.
6. **Full decode** — `ffmpeg -v error -xerror -i OUT -map 0:v -map 0:a -f null -`
   exit 0. Never map subtitle streams (dvd_subtitle has no null encoder). Non-monotonic
   DTS notices at append joins are accepted; anything else fails.

Plus metadata: segment title (mkvinfo) AND global TITLE tag both equal the work title.
Measure the global TITLE with `mkvextract tags <file>` — the TITLE simple tag under the
`Tag` with empty `Targets` is the true global tag. **`ffprobe format_tags=title` is NOT a
reliable global-tag measurement**: FFmpeg's Matroska demuxer falls back to the segment
title when no global TITLE exists, and prefers part/track-level TITLE tags over the global
one (verified wrong on 233/414 files in the 2026-11-17 survey). Set the global tag via
mkvpropedit (TargetTypeValue 50 tags XML), then verify with mkvextract, never ffprobe.

## Tool gotchas (this host)

- mkvmerge JSON identification (`-J`): durations in NANOSECONDS (÷1e9); tracks at top
  level (`$j.tracks`); the `--` separator is REJECTED in identification mode.
- mkvpropedit: `--edit info --set title=<t> --tags all:<xml>`; Matroska tags XML lists
  TargetTypeValue 50 (album) before 30 (track).
- Keep output paths ≤ 240 chars; UTF-8 without BOM for tags/chapters XML.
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
  before declaring a file missing. Both were added after four 2026-11-17 batch
  failures caused by single-shot probe misses on files that existed minutes later.
- Run-Batch pre-flights the manifest (parse + folder present) and the driver hash
  before every folder, retries failed folders exactly once, and closes with a census:
  outputs exist, sources deleted, title-rip counts unchanged.
- Stop-don't-repair: first failure stops the folder, sources kept, failure row logged.
  Re-running the folder resumes: passing outputs verify-only, failed ones retry.

## Title toolchain (efficient)

Measured on this host (2026-11-17): mkvinfo ~290 ms (segment title only, fragile text),
mkvextract tags ~480 ms (global tags ground truth), ffprobe ~660 ms (unreliable global
title), mkvmerge -J ~800 ms (segment title + duration + codecs, structured JSON, but NO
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

**Encoding trap (cost two halts on 2026-11-17):** `mkvextract tags` emits a UTF-8 BOM, and
the host console code page is ibm437 — capturing native stdout naively corrupts multibyte
chars and the BOM breaks the `[xml]` cast ("specified node cannot be inserted... wrong
type"). Capture MKVToolNix output via a Process with explicit UTF-8 decoding and exact
ArgumentList, or strip the BOM (`TrimStart([char]0xFEFF)`) and parse with
`XmlDocument.LoadXml`. Set `[Console]::OutputEncoding = UTF8` for any inline probe.

## Delete-after-verify

Movement sources delete only when listed in the manifest, after every output in the folder
passes, in merge mode without -NoDelete. During a merge or strategy-B run, whole-title rips
are snapshotted (name/length/mtime) and must be unchanged.

Whole-disc files delete only through `firstcurate.py`, in the run that verified their
outputs. Per source, every chapter number is in some output's `chapters` and the cut
ranges leave no hole over 2 s from start to end. Otherwise the runlog gets a `source-kept`
row naming what is unproven and the run exits 1. A source with no chapters is never
proven. The census proves the end state on disk.

## Whole-title first curation (firstcurate.py)

Cut geometry comes from these two probes; run them before writing the manifest:

- chapter map: `ffprobe -v error -show_chapters -of json <title>.mkv`
- header census: `mkvmerge -J <title>.mkv` (container properties, tracks, chapter count)

Manifest schema: `folder`; `outputs` = one entry per work with `name`, `source`
(whole-title rip), `chapters` (1-based, contiguous, rising), `chapterNames` (one per
chapter, applied in order), `title` (filename stem, no `.mkv`); optional
`deleteAfterVerify` (clip filenames), `moves` (relocations), `folderRename`. A manifest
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

Contract identical to the base seam: existing outputs are re-verified, never
overwritten, first failure stops the folder, locked folders untouched, sources kept until proven,
one lane per folder (`.firstcurate.lock`), runlog beside the manifest as
`firstcurate-runlog.jsonl`.
