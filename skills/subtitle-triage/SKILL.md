---
name: subtitle-triage
description: "Subtitles that are out of sync, wrong, missing or messy in a Sonarr, Radarr or Bazarr library: trace the source, measure fit, then resync, replace or clean. Needs the PC."
---

# Subtitle triage

Answer with numbers: which source wrote the file, whether it fits _this_ video, and the smallest repair that is right. Triage only reads: it writes to the library when the user asks for a change, and until then every download and extract goes to a temporary folder.

The `arr-api-reference` skill holds how to reach the apps: addresses, keys, config files. Its `arr_scripts.py` gives Bazarr's address and key (`bazarr_base()`, `get_bazarr_api_key()`) and Sonarr's and Radarr's (`arr_base_and_headers()`).

## 1. Provenance: which source wrote this file

**The file's own history** is in Bazarr's database, `db\bazarr.db` beside the `config` folder that `arr-api-reference` finds. Open it read-only, `sqlite3.connect("file:<path>?mode=ro", uri=True)`:

```sql
SELECT id, timestamp, action, provider, subs_id, score, score_out_of, upgradedFromId, description, video_path
FROM table_history WHERE subtitles_path = ? ORDER BY id DESC
```

The newest row that is no sync is the source. If that is a delete, something other than Bazarr wrote the file that is there now.

| `action` | Means                                                                                                           |
| -------- | --------------------------------------------------------------------------------------------------------------- |
| 0        | Deleted                                                                                                         |
| 1, 2     | Downloaded by a search, or by hand                                                                              |
| 3        | Upgraded: it replaced an older subtitle, and `upgradedFromId` is the first row of that chain, not a second copy |
| 4, 6, 7  | Uploaded, translated, extracted from the video                                                                  |
| 5        | Synced: the same subtitle with new times. `description` has the offset and the scale                            |

No row means that Bazarr did not write the file, or that it stores the path as Sonarr or Radarr spells it, under a path mapping.

**The video:** `GET /episode?seriesId=<id>&seasonNumber=<n>`, then `GET /episodefile/<episodeFileId>`: `path`, `sceneName`, and in `mediaInfo` the `runTime` and `videoFps`. This is the cheapest source of both.

**What Bazarr has indexed:** `GET /api/episodes?seriesid[]=<id>` gives each episode's `subtitles`, with `path`, `file_size` and `hi`. Every id that Bazarr takes or gives for an episode is **Sonarr's**; only a subtitle's own `id` is Bazarr's.

**Is there no subtitle at all?** Look for every name that Bazarr may have saved: `<video>.srt` and `<video>.hi.srt` with its `single_language` setting on, `<video>.en.srt` and `<video>.en.hi.srt` with it off. A library can hold both, and Bazarr takes each as English. An empty `wanted` list says only that a file exists, never that it fits.

**A film** goes the same way under other names:

| Episode                                                   | Film                                                                                   |
| --------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| `table_history`, `table_blacklist`                        | `table_history_movie`, `table_blacklist_movie`                                         |
| Sonarr's `/episode`, `/episodefile/<id>`                  | Radarr's `/movie`, `/moviefile/<id>`                                                   |
| `/api/episodes`, `/api/providers/episodes`, `/api/series` | `/api/movies`, `/api/providers/movies`, `/api/movies`                                  |
| `seriesid`, `episodeid`                                   | `radarrid` alone, Radarr's id                                                          |
| `use_subsync_threshold`, `subsync_threshold`              | `use_subsync_movie_threshold`, `subsync_movie_threshold`                               |
| `type=episode`                                            | `type=movie`: with the wrong one, Bazarr takes the episode of that number as the video |

Done when each file in question has a source, or a note that it has none.

## 2. Fit: measure against the video

```
uv run scripts/fit.py VIDEO SUB [SUB ...]
```

It compares each file with a reference that is in sync with the picture, prints four figures with their limits, and says GOOD or NOT GOOD. The top of the script says what each figure means and what the exit codes are; `--help` lists the options.

- **The reference** is the video's own text track. When there is none, as in most WEB-DLs, the script writes the audio to a WAV file and stops. Transcribe that with the user's Speech-To-Text repo, `uv run speech_to_text.py transcribe WAV -l <language> -p <provider> -o <temp folder>`, in the language of the track that the script names; a local provider costs nothing. Then pass the `.srt` back with `--reference`.
- **Check the track that it names.** It picks by language tag, because the default track can be a dub, and a transcript of the wrong language scores every line as a miss. Give `--stream` when a tag is missing or wrong.
- **Read the drift figures along the file.** Flat is one constant offset. Growing by about 2.5 s a minute is 23.976 against 25 frames a second. A jump is another cut, such as an ad break, and no single offset repairs that. `-` is a stretch with no words to compare.
- **Check by hand** when the four figures disagree by a little: files that fit and files that don't lie far apart, so one in between is unusual. A quiet film fails on coverage alone.
- **A reference in another language proves less.** Only names and numbers can match there, and some match by chance, so read a few lines in each part of the file beside the reference before you call it GOOD.
- **On-screen text** is settled by looking: `ffmpeg -v error -y -ss <seconds> -i VIDEO -frames:v 1 -vf scale=560:-1 frame.png`, then view the picture.

These have each given a wrong verdict, so use none of them instead:

- **The provider's score.** It compares release names, never content: a score over 93% has bought a trailer's subtitles for a full episode.
- **The distance to the nearest cue.** In dense dialogue some cue is always near, so a file 15 s late still looks right to within half a second.
- **`silencedetect`.** Nearly all of a show's audio is not silent, and time after the audio ends counts as covered.
- **A transcript as the truth.** It is good enough to time lines, not to judge words. Error rates between two speech engines measure their disagreement, so label them that way. Name a better engine only against a reference that someone verified, line by line with a label of its own for each: a vote between engines has accepted choir and noise as words.

Done when `fit.py` has given figures for each file in question, or the reason why it could not.

## 3. Repair

Say which repair you suggest, and ask. Then read [repair.md](references/repair.md) before the first write: it covers replacing, trimming, syncing in place, keeping Bazarr from undoing the repair, and having it check each new subtitle against the audio.

## 4. Report

- **Prove it** with the figures of `fit.py` before and after, not with what you ran.
- **Triage a second time after a repair.** It must find nothing to do and write nothing. Show that with size, SHA-256 and modified time from before and after that run, all read with the same tool: .NET and Python count time from different years, so comparing one with the other flags every file as changed.

After you change `scripts/fit.py`, run `uv run scripts/selfcheck.py` in full.
