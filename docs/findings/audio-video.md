# Audio, video and disc-processing lessons

Archived verbatim from Fibery Findings (Dev/Issue Kind Finding) on 2026-12-11, then removed from Fibery. One section per lesson, ordered by Fibery issue number; "Issue N" is the former Fibery public id.

## dvd-concert-curation: recurse censuses to VIDEO_TS and MKV; fail final check while a covered file remains

Issue 463 · Shared · OpenCode · verified 2026-12-03

proven done gate.

## Weber's Euryanthe Overture: title or chapter names did not stick

Issue 565 · Shared · OpenCode · verified 2026-12-03

validator read ffprobe TITLE case-sensitively. Rule: case-insensitive tag lookup. fixed.

## Wagner's Siegfried Forest Murmurs: chapters 2/1

Issue 566 · Shared · OpenCode · verified 2026-12-03

mkvmerge keeps a trailing boundary chapter. Rule: validate against covers/empty declarations; re-test. open.

## ffmpeg corrupt decoded frame, exit 3199971767 on 6 of 7 cuts

Issue 567 · Shared · OpenCode · verified 2026-12-03

source itself corrupt, or the cut; comparison interrupted. Rule: decode source and cut to null and compare. open.

## V4 empty:[12] overlapped covered 1-12; chapter 12 is a real work

Issue 569 · Shared · OpenCode · verified 2026-12-03

wrong empty declaration. Rule: verify every empty marker is under 0.5 s and disjoint (validate.py). fixed.

## stale staging dir: FileExistsError [WinError 183]; ffmpeg decode exit=255

Issue 570 · Shared · OpenCode · verified 2026-12-03

mkdir on existing staging, interrupted earlier run. Rule: handle stale staging explicitly; capture subprocess stderr. fixed.

## KeyError: 'chapters' (2x) and KeyError 'index' class

Issue 571 · Shared · OpenCode · verified 2026-12-03

ffprobe JSON missing keys for bad path. Rule: check ffprobe return code and stderr first. fixed.

## Mahler cut: 5 names for 6 chapters; names with illegal '"' characters

Issue 573 · Shared · OpenCode · verified 2026-12-03

config not validated before a long decode. Rule: validate name count and filename legality first (fixjobs.py). fixed.

## Toscanini V2 rip stalled; staging 7.6 GB; two same-size VTS_01_2.VOB with different timestamps

Issue 575 · Shared · OpenCode · verified 2026-12-03

identity of the pair unresolved. Rule: hash both copies before ripping (resolved via: A copy kept, rip verified, sources deleted owner-approved). recorded.

## faster-whisper needs onnxruntime; check wheel support before choosing the interpreter

Issue 576 · Shared · OpenCode · verified 2026-12-03

The newest Python release had no onnxruntime wheel, so faster-whisper would not install there. Rule: check binary wheel support before choosing the interpreter, and use a release that imports the dependencies.

## mkvmerge -J has no chapter names and rejects POSIX paths

Issue 639 · Shared · Convert-Disc

mkvmerge -J reports chapters as {"num_entries": N} only: chapter titles come from mkvextract chapters, duration and stream signature from ffprobe -show_format -show_streams. mkvmerge fails with 'open file error' on a Git-bash path such as /g/... — pass G:/... . On multi-GB VOB/M2TS it can exceed 180 s and report absurd segment lengths.
