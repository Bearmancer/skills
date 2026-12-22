---
name: audio-tagging
description: "Tag classical FLAC folders with toolbox: tag or retag a box from its MusicBrainz or Discogs release, fix disc numbers and dates, remove stray keys, undo a run. Needs the PC. Not for finding a release or a recording fact (music-lookup-artists)."
---

# Audio tagging

`toolbox audio` derives every tag value and writes it. Your part is the release, the review of the dry run, and stopping when a check fails.

**Never set a value yourself**, however wrong it looks. A wrong title, name, date or length is corrected in MusicBrainz, by the owner, and the box is tagged again. The one exception is [a DATE that the owner corrects](#a-date-that-the-owner-corrects).

Work on the PC where `toolbox --version` answers and the folder opens. From another PC, `references/remote.md` of the `arr-api-reference` skill says how to run a script there: put an accented path in a UTF-8 file that the script reads, never in the command. With no PC in reach, hand over the release id and the commands below.

**Check that the exe is current**, since an old one runs old code without a word. Its version ends in the commit that it was built from: `git -C <Toolbox checkout> diff --quiet <commit> -- src`. On any exit code but 0, or when the version names no commit, run `dotnet publish <Toolbox checkout>\src\App -c Release`.

## Tag a box

Tag one box at a time: Toolbox spaces its MusicBrainz requests within one run only.

1. **Probe.** `toolbox audio probe "<folder>"` prints the number of files, their keys, and the stray keys that a write removes. Done when `Files` equals your own count from `fd -u -e flac . "<folder>"`. Another plain recursive listing can come back empty on Google Drive.

   Toolbox reads one FLAC for each track. An SACD ISO goes through `toolbox audio sacd-convert` first, and an APE image is split into FLACs. Video belongs to the `dvd-concert-curation` skill.

2. **Release.** Get it from the `music-lookup-artists` skill, whose `references/boxes.md` holds the editions already settled. Take Discogs only for a box that MusicBrainz lacks. Done when one release has every disc and track of the folder at the same positions. It may have more. With several editions, say which you took and why. A box that MusicBrainz splits into a release for each volume is tagged volume by volume.

3. **Dry run.** `toolbox audio tag "<folder>" <release> > dry.txt`. Done when the last line is `Paired N, Errors 0` and N is your count. An `ERROR` line blocks the whole write: report it and stop. When it says that a name has no disc or track number, propose the new names and wait, since the files are the owner's.

4. **Review** `dry.txt`. Done when each of these is settled:

   - **`WARNING`, a length that differs.** Files pair by position alone, so this line is the only sign of a wrong edition or a shifted disc. Explain each one before you write. Several on one disc: stop and report.
   - **Values that go.** Count the changes by key, and those with nothing after the arrow apart. A key that a whole disc loses goes in your report.
   - **Names** in a script that is not Latin: expect none.
   - **DATE.** Read every change. A file that MusicBrainz has no date for is not listed and keeps its old DATE, often the year of the box: in `toolbox audio lookup --mbid <id>` it has `"Date": null`. Those files go in your report.
   - **`INFO`, discs without a folder.** The library holds parts of many boxes. Never ask about a short one.

5. **Write.** The same command with `--write`. Done when it exits 0 and printed a `Run ID`, or `0 file(s)` because nothing was left to change. An `ERROR` after the `Run ID` names a file that could not be saved, mostly because another program holds it. The rest is written: free that file and run the command again, which takes only what is left.

6. **Verify.** `toolbox audio verify "<folder>"` prints `[]`, and a second dry run says `0 file(s), 0 field(s) to change` for the same N. You need both: `verify` looks at keys and numbers only, and prints `[]` for a folder without a FLAC. Then delete your logs.

A box of hundreds of discs takes long, because its credits come page by page. Its progress shows on the screen and not in `dry.txt`: leave it running.

## What a run does to a file

| Field                                               | From MusicBrainz                                                        | From Discogs             |
| --------------------------------------------------- | ----------------------------------------------------------------------- | ------------------------ |
| Album, title, composer, performers, `VENUE`, `LABEL` | its value, and empty where it has none                                  | fills only an empty one  |
| `ARTIST`                                            | its value; the file's own stays where it has none                       | fills only an empty one  |
| `DATE`, `WORK`                                      | its value; the file's own stays where it has none                       | the file's own stays     |
| Disc and track numbers, `TOTALTRACKS`               | from the names of folders and files, never from the old tags            | the same                 |
| `TOTALDISCS`                                        | the release's number of discs, whatever the folder holds                | the same                 |
| Front cover                                         | replaced where the Cover Art Archive has one                            | stays                    |
| `GENRE`, `COMMENT`, `PERFORMER`, `RATING`, ReplayGain | stays, and Toolbox has no way to remove it                              | the same                 |
| Any other key                                       | removed                                                                 | removed                  |

Several sessions become one span, so `1962-65` is a right `DATE`. An SACD counts as a disc. A Blu-ray, DVD, vinyl or download release has no rows to pair with: Toolbox can't tag such a box, so say so and stop.

The rules and their reasons are in `docs/adr` of the Toolbox checkout: 0008 credits, 0010 keys, 0011 `TITLE` and `WORK`, 0012 missing values and accents, 0013 `DATE`, 0019 pairing, discs and covers.

## Tag a box again

- **MusicBrainz was edited:** Toolbox answers from a copy that it keeps for a week, and `tag` can't refresh it. Run `toolbox audio lookup --mbid <id> --refresh` first.
- **It had the wrong release:** the right one overwrites it, except where the table says that the file's own value stays. There the wrong run's values survive, and after a Discogs run all of them do. Find those files in the review, and offer the owner [an undo](#undo) first.
- **foobar2000 changed its tags:** it writes its own key names, and its placeholder for mixed values as if it were one. Tag the box again.

## Undo

`toolbox audio untag` takes no box and no run. It restores **every file of every run since the last untag**, which can be all the boxes of many weeks. So a failed check is no reason to run it: report the check, and leave the tags as they are.

1. List what it would restore, one line for each run, with its number of files and one of their paths:

   ```powershell
   uv run --no-project python -c "import sqlite3; [print(*r, sep=' | ') for r in sqlite3.connect('file:///<Toolbox checkout>/state/toolbox.db?mode=ro', uri=True).execute('select run_id, count(distinct path), min(path) from tag_write_journal group by run_id')]"
   ```

   Write the checkout with forward slashes. That file is the whole journal: without it, nothing can be undone.

2. Tell the owner which boxes go back, and wait for their yes.
3. Run it, then compare `probe` with step 1. A file that was moved since its run is named as missing and stays as it is.

## A DATE that the owner corrects

MusicBrainz can hold the wrong session. Report the difference and change nothing. Only when the owner asks for it, for a box that they name, set it file by file:

```powershell
metaflac --remove-tag=DATE --set-tag=DATE=<value> "<file>"
```

Take each path from what `fd -u` prints and never type it: an accented name can be stored decomposed. Read the file back with `toolbox audio probe "<file>"`. The journal doesn't hold this change, so `untag` can't take it back, and the next run on that box writes MusicBrainz's date again.
