# Repair

Pick one repair, the first that fits: [replace](#replace), [trim](#trim), and [sync in place](#sync-in-place) last. Calls are to Bazarr with its key, and are written for an episode: for a film, change every name as the table in `SKILL.md` says. Send values as parameters (`params=` in Python's `requests`), since paths hold spaces and `&`.

**Before a write:** copy the file to the temporary folder, note its size and SHA-256, and give the user the exact command that puts it back.

**After a write:**

1. **Wait for it.** Installing and syncing answer 204 at once and work afterwards. Done is a new history row. A failure shows only in `GET /api/system/jobs`, whose `job_name` and `progress_message` give the reason.
2. **Find what was written** by size and modified time as well as by name: an install overwrites `<video>.srt` when that name exists.
3. **Compare the index:** `file_size` in `GET /api/episodes?seriesid[]=<id>` equals the size on disk. Bazarr updates it when Bazarr writes, not when you do. After a write of your own, `PATCH /api/series?action=scan-disk&seriesid=<id>` reads the folder again.
4. **Retire a replaced file** that still sits beside the video: run `fit.py` on the new one first, check that the old path is not the one just written, move the old one out of the library, and scan. With two English files the player still offers the broken one.
5. **Run `fit.py`** on the result.

## Replace

The default, and what "get me a new subtitle" means.

1. **Search:** `GET /api/providers/episodes?episodeid=<id>`. It asks every provider while you wait, so allow it minutes. Each candidate has `provider`, `score`, `release_info`, `url` and `subtitle`.
2. **Fetch the likely ones to the temporary folder.** Prefer the same kind of release as the video: a WEB subtitle for a WEB rip. `url` is the file itself at some providers (Subvault, once called Gestdown, needs no login) and a web page at others.
3. **Measure them** together: `fit.py VIDEO A B C` prints the best first. When none is GOOD, take the best cosine at any offset, which is what a sync can still reach. A lower score often has the better times.
4. **Install:** `POST /api/providers/episodes` with `seriesid`, `episodeid`, `hi=False`, `forced=False`, `original_format=False`, `provider`, and `subtitle` from **your** search. That value lives in Bazarr's memory for a limited time: "Subtitle not found in cache" means search again.
5. **Sync it** if it was not GOOD as fetched.

Bazarr may sync an install by itself: when `subsync.use_subsync` is on, and either `use_subsync_threshold` is off or the score is at or under `subsync_threshold`. An `action` 5 row is its receipt. Measure anyway.

## Trim

Only while the current subtitle stays. A broadcast capture carries promos and caption cards that a streaming release lacks. `fit.py` counts the cues that start after the video ends: drop those, keep the file's line endings and encoding, and read the count and the last time again. Look at the frame for each cue near the edge first, because a cue can belong to a card that is there.

## Sync in place

The last resort: when the file is the right edit and no provider has one that fits, or the user wants to keep it. It repairs only the times, so a broadcast capture stays one.

`PATCH /api/subtitles` with:

| Parameter                                          | Value                                                                                                                            |
| -------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `action`, `type`, `id`                             | `sync`, `episode`, the episode's id                                                                                              |
| `language`, `forced`, `hi`                         | The two-letter code, `False`, `False`. A forced subtitle is never synced                                                         |
| `path`                                             | The file, always: its API page calls it optional, but without it the answer is 501, and 404 when Bazarr has not indexed the file |
| `reference`                                        | `s:<n>` or `a:<n>`, the video's nth text or audio track, or another indexed subtitle file                                        |
| `no_fix_framerate`                                 | `True` for a constant offset, `False` for another frame rate                                                                     |
| `gss`                                              | `True`                                                                                                                           |
| `max_offset_seconds`, `quality_max_offset_seconds` | Both above the offset that `fit.py` found: the second has a limit of its own, and rejects the result beyond it                   |

- **Choose `reference` by language**, the track that `fit.py` used. The numbers count from 0 within each kind, and `GET /api/subtitles?subtitlesPath=<path>&sonarrEpisodeId=<id>` (`radarrMovieId` for a film) lists them with their languages. Without `reference`, Bazarr takes the video's own text track, and its audio when there is none.
- **Read the receipt** in the `action` 5 row: the offset, and a scale of 0.96 or 1.04 for 25 against 23.976. A scale that you did not expect made the file worse, and `no_fix_framerate=True` does not fully rule one out. Put the copy back and try another reference.
- **A rejected sync** changes nothing and writes no row; the job says so.

## Keep the repair

Bazarr's upgrade search replaces a repair with any candidate that scores one point more, from every provider, whether it fits or not. It considers a subtitle only while its history row is younger than `general.days_to_upgrade_subs`, so an older repair is safe.

- **Block the files that don't fit.** Measure what the providers offer above the installed score, and block each unfit one by provider and id. One search does not show them all: a provider can serve the same file under two ids, and other providers have it too. The `subtitle` value of a search is **not** that id, and a block on it does nothing. For a file that was installed once, the id is `subs_id` in its history row. For any other, ask the provider's own API, for the field that its class in Bazarr's `subliminal_patch/providers/<provider>.py` returns as `id`. A provider that was renamed needs its rows again under the new name.
- **Write the blocks into the database.** `POST /api/episodes/blacklist` deletes the installed file and searches again, and answers 500 for a path that it has not indexed. So, with the user's yes: stop Bazarr's service, copy `bazarr.db` with any `-wal` and `-shm` beside it, `INSERT` into `table_blacklist` with a value in every column but `id`, and start the service. Write `timestamp` as the other rows and `table_history` do; Bazarr's list of blocks fails on an empty one. Every search reads the table afresh.
- **`general.upgrade_manual: false`** leaves subtitles that were installed by hand alone. Suggest it, and change it only when asked. It does not protect a repair over a file that Bazarr had downloaded itself: that older row then counts again, at the same path and with its lower score. Deleting the old file through `DELETE /api/episodes/subtitles` closes that gap, since rows before a delete no longer count; install the new one straight after, before Bazarr's own search fills the hole.

## Check every install against the audio

A standing change to Bazarr's settings, so suggest it first. How to post settings is in `arr-api-reference`:

| Setting                                                  | Value                                                                                                                     |
| -------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| `subsync.use_subsync`                                    | `true`                                                                                                                    |
| `subsync.subsync_threshold`, `subsync_movie_threshold`   | `100`, so that no score skips the check                                                                                   |
| `subsync.no_fix_framerate`                               | `false`                                                                                                                   |
| `subsync.quality_min_score`                              | `0.5`. An older version stores that as text and answers 406; there, send `@float 0.5`                                     |

It detects, and does not stop, a bad file: a rejected sync is only logged, and the file is already saved.
