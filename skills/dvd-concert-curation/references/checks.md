# When a run stops

The last lines name the reason, and the run log beside the manifest or plan has every row, one JSON object a line. Nothing was deleted, unless the run says `proven by an earlier run`.

| What it says                                   | What it means and what to do                                                                                                                                                                                                                        |
| ---------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `… is in no work`                              | A part of the source that would be lost: add its chapters to a work, or have the user accept it in `losses`. Half a second at the start of a work that was there before means that an older cut began late: move that work away, and it is cut anew |
| `its header says …, its last packet ends at …` | The rip stopped early, or its header is wrong. Rip or remux it again                                                                                                                                                                                |
| `… decode errors`                              | Rip again to a new file. The same count twice is the disc's own damage, for the user to accept in `acceptedFaults`. A merge has no such field: rip the whole title and cut it                                                                       |
| `no piece of the source`, `is not in the work` | The work was made from something else, was converted, or is damaged. Move it away, and it is made anew                                                                                                                                              |
| `it holds … of the source, its chapters are …` | The work was cut by other chapter numbers. Check the numbers before you move it                                                                                                                                                                     |
| `disc title … lasts …`                         | The wrong file is named for the title, or the title is not whole                                                                                                                                                                                    |
| `stored titles are …`, `chapters are …`        | The segment title, the global `TITLE` tag and the file name are not one text, or a chapter name differs from the plan                                                                                                                               |
| `exists with other content`                    | The library has a file of that name. Compare the two before you ask the user which one stays                                                                                                                                                        |
| `another run is writing in …`                  | Just that. The lock is freed when a run ends or crashes, so there is no file to delete                                                                                                                                                              |
| `missing or changed since`, `new or changed`   | A stopped run is finishing its deletions, and a file isn't what was proven. Find out who changed it. For a new proof of what is left, write a new manifest                                                                                          |

## Tools

- **Read the global title with `mkvextract tags <file>`**, from the `Tag` whose `Targets` names no track. `ffprobe` shows the segment title in its place when there is none, and a track's title before it.
- **Read the segment title, length and tracks with `mkvmerge -J <file>`**, one call. Its lengths are in nanoseconds and its chapters only a number; their names come from `mkvextract chapters`. A length in a header is a claim: the packets show the real one.
- **Write both titles in one call:** `mkvpropedit <file> --edit info --set title=<text> --tags all:<xml>`, with `TargetTypeValue` 50 and the XML in UTF-8 without a byte-order mark. `mkvextract` writes such a mark: strip it before you parse.
- **Exit 1 is a warning** for the MKVToolNix programs, 2 an error. For `ffmpeg` and `ffprobe`, anything but 0 is an error: read its error output before its JSON.
- **Tag names come in any case** from `ffprobe` (`TITLE`, `title`).
- **Paths are Windows paths.** `mkvmerge` doesn't open `/g/…` from Git Bash.
