# When a check fails

The checks and their limits are `checks` in `scripts/firstcurate.py` for a cut and `verify_output` in `scripts/curate.py` for a merge. The run log has every number, one JSON object a line, and each work adds a row, so follow a long run there. Each script's header says where its log lies.

| Check    | What a failure means                                                                                                                                               |
| -------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| chapters | A name or a number of chapters differs from the plan                                                                                                               |
| duration | The packets of the video end elsewhere. The container's own length can come from a longer subtitle track, so it is never the measure                               |
| codecs   | A track is missing or was converted                                                                                                                                |
| size     | Beyond the overhead of the container: a track is missing, or the work is very short                                                                                |
| decode   | For a cut, errors that the same part of the source doesn't have: errors in both are the disc's. For a merge, any error, so a rip with damage of its own can't pass |
| title    | The segment title, the global `TITLE` tag and the file name aren't one text                                                                                        |

`another run is writing in …` means just that. The lock is freed when a run ends or crashes, so there is no file to delete.

`proven by an earlier run` finishes the deletions of a run that was stopped, after it has found every work again. When one is missing, it stops.

## Tools

- **Read the global title with `mkvextract tags <file>`**, from the `Tag` whose `Targets` names no track. `ffprobe` shows the segment title in its place when there is none, and a track's title before it.
- **Read the segment title, length and tracks with `mkvmerge -J <file>`**, one call. Its lengths are in nanoseconds and its chapters only a number; their names come from `mkvextract chapters`.
- **Write both titles in one call:** `mkvpropedit <file> --edit info --set title=<text> --tags all:<xml>`, with `TargetTypeValue` 50 and the XML in UTF-8 without a byte-order mark. `mkvextract` writes such a mark: strip it before you parse.
- **Exit 1 is a warning** for the MKVToolNix programs, 2 an error. For `ffmpeg` and `ffprobe`, anything but 0 is an error: read its error output before its JSON.
- **Tag names come in any case** from `ffprobe` (`TITLE`, `title`).
- **Paths are Windows paths.** `mkvmerge` doesn't open `/g/…` from Git Bash.
