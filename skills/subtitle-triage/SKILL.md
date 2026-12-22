---
name: subtitle-triage
description: "Subtitles that are out of sync, wrong, missing or messy in a Sonarr, Radarr or Bazarr library: trace the source, measure fit, then resync, replace or clean. Needs the PC."
---

# Subtitle triage

Answer with numbers: where the file came from, whether it fits _this_ video, the smallest correct repair. Write to the library only when the user asks for a change.

Wiring (ports, apikeys, config paths, category chain): the `arr-api-reference` skill. Bazarr base URL and `auth.apikey` come from `C:\ProgramData\Bazarr\config\config.yaml`, sent as header `X-API-KEY`.

## 1. Provenance: which source wrote this file

- `C:\ProgramData\Bazarr\db\bazarr.db`, opened read-only (`sqlite3.connect("file:...?mode=ro", uri=True)`), table `table_history`: `action` (1 auto download, 2 manual, 3 upgrade, 5 sync), `provider`, `subs_id`, `subtitles_path`, `video_path`, `score/score_out_of`, `timestamp`, `upgradedFromId`.
- The row whose `subtitles_path` equals the file on disk is the source. An `action 3` row supersedes the row its `upgradedFromId` points to: the older row is the previous sub, not a second copy.
- Episode/season ids: `GET {sonarr}/api/v3/episode?seriesId=<id>&seasonNumber=<n>`, then `/api/v3/episodefile/<id>` (path, sceneName, `mediaInfo.runTime`, `videoFps`: Sonarr's own analysis, the cheapest source of duration and fps).
- Bazarr side: `GET {bazarr}/api/episodes?seriesid[]=<sonarrSeriesId>` gives each episode's `subtitles[]` with the on-disk `path`, `file_size`, `hi` and the subtitle record `id`. The episode record itself has no Bazarr id: every other endpoint's `episodeid`/`id` is the **Sonarr** episode id.
- Sidecar names come in two generations: with `single_language` on, new subs save as `<video>.srt` / `<video>.hi.srt`; older batches saved `<video>.en.srt` / `<video>.en.hi.srt`. Bazarr indexes both as English: test for **all** of them before calling a file unsubtitled, and never read `wanted` 0 as "the subtitles fit".

## 2. Fit: measure against the video, not the cue list

The reference in sync with the picture is the file's **own embedded track**:

- `ffprobe -v error -show_entries stream=index,codec_type:stream_tags=language,title -show_entries format=duration -of json <mkv>` lists subtitle stream indices.
- `ffmpeg -v error -y -i <mkv> -vn -an -map 0:<idx> -c:s srt ref.srt` extracts one into a temp dir.

No embedded track (the usual WEB-DL case): build the reference from the file's **own audio** instead - `-map 0:<idx>` for the stream whose `language=eng`, at 16 kHz mono, and transcribe it (`speech-to-text ref.wav`; 22 min takes ~2 min on CPU). Pick the track by its language tag, never by default: a Netflix `NF WEB-DL` here defaults to the Portuguese dub, and ASR of the wrong language silently scores every cue as a miss.

Measure three ways; one alone lies:

- **Content anchors** (strongest): compare the times of the same line in the sub and the reference. For a translated reference, use language-invariant anchors (names such as "Bruce", numbers): a name's time is the same in every language.
- **Interval-overlap cosine** at a scanned offset: merge the cue intervals of both, score overlap / sqrt(ref_dur*sub_dur), scan the offset. ~0.9 = same timeline; ~0.6-0.7 = different. With a 23.976/25 fps factor in play, also scan scale.
- **Drift buckets**: median signed delta per 4-minute bucket. Flat = constant offset; growing ~4.3% per minute = fps mismatch (23.976 vs 25).

Traps that produced wrong verdicts before:

- **Nearest-cue deltas are worthless on dense subs.** With ~600 cues every ~2.4 s, any time is within ~1.5 s of a cue, so a sub 15 s late still looks "±400 ms"; only content anchors or the cosine settle it.
- **The sub can belong to a different video altogether.** A 22-minute file subtitled only from 0:00 to 2:52, whose words are a trailer's, is not a sync failure: measure **coverage** (merged cue span / runtime) and **anchor ratio** (share of cues whose words appear in the reference near their own timestamp). Cosine at the best offset and nearest-cue deltas both hide it, and a 93.61% provider score bought exactly this file - because score compares release-name metadata, never content.
- **A transcript is not ground truth.** Pairwise WER between engines measures disagreement, never accuracy: label it so, and claim a winner only against a reference. A consensus matcher accepted choral and noisy text as reference words, so score against an independently verified reference with unique labels.
- `silencedetect` coverage is too blunt: audio here is ~88% non-silent, and time past the audio end scores as covered.
- Frame checks settle on-screen text: `ffmpeg -v error -y -ss <t> -i <mkv> -frames:v 1 -vf scale=560:-1 f.png`, then view the image; that is how "the card at 3.0 s says 11:30 AM" is known, not assumed.

## 3. Repair: pick one, ask first

For repair (replace, trim, sync in place, upgrade-search protection, audio-checked installs), read `references/repair.md`.

## Discipline

- Fetch candidates into a temp dir only (gestdown `url`s are plain HTTP, no auth).
- Before a library write: copy the file to the temp dir, record size and sha256, and report the exact restore command. Subtitle files are small, but they are still the user's data.
- Report the fix with the numbers that prove it (anchors and cosine before/after), not with what was run.
- Hold the verdict to a number line, not a feeling. A sub is GOOD only when all four pass: coverage >= 60% of runtime, interval-overlap cosine at offset 0 >= 0.85, anchor ratio >= 0.5 of cues, |median drift| <= 1.5 s. Fitted and broken files sit far apart on all four (0.916/0.789/0.2 s against 0.269/0.075/10% coverage), so the line can stay blunt - but check a file that lands between the populations by hand.
- Run the triage twice. The second run must reach NO ACTION and write nothing; prove it with size, sha256 and mtime before and after, never with "no error was printed". Take both readings with **one clock**: .NET `LastWriteTimeUtc.Ticks` counts from 1601 and Python `st_mtime_ns` from 1970, so comparing the two flags identical files as changed.
