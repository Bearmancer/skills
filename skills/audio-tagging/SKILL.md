---
name: audio-tagging
description: "Tag classical FLAC folders with toolbox: tag or retag a box from its MusicBrainz or Discogs release, fix disc numbers and dates, remove stray keys, undo its runs. Needs the PC. Not for finding a release or a recording fact (music-lookup-artists)."
---

# Audio tagging

`toolbox audio` derives every tag value and writes it. Your part is the release, the review of the dry run, and stopping when a check fails.

**Never set a value yourself**, however wrong it looks. A wrong title, name, date or length is corrected in MusicBrainz, by the owner, and the box is tagged again. For a box from Discogs, report it. The one exception is [a DATE that the owner corrects](#a-date-that-the-owner-corrects).

## Before the first box

- **The PC.** Work where `toolbox --version` answers and the folder opens. The `arr-api-reference` skill says how to run a script on another PC. Put an accented path in a UTF-8 file that the script reads, never in the command. With no PC in reach, hand over the release id and the commands below.
- **The shell.** Run `[Console]::OutputEncoding = [Text.Encoding]::UTF8` first, or PowerShell garbles the accents and arrows that it saves to a file.
- **The exe.** An old one runs old code without a word. The checkout is the folder that holds `artifacts` in the path of `(Get-Command toolbox).Source`, and the version ends in the commit that the exe was built from: `git -C <checkout> diff --quiet <commit> -- src "*.props"`. On any exit code but 0, or when the version names no commit, run `dotnet publish <checkout>\src\App -c Release`.

## Tag a box

Tag one box at a time: Toolbox spaces its MusicBrainz requests within one run only.

1. **Probe.** `toolbox audio probe "<folder>"` prints the number of files, their keys, and the stray keys that a write removes. Done when `Files` equals your own count from `fd -u -e flac . "<folder>"`. On Google Drive, `Get-ChildItem -Recurse` can come back empty.

   An SACD ISO goes through `toolbox audio sacd-convert` first, and an APE image is split into FLACs. Video belongs to the `dvd-concert-curation` skill.

2. **Release.** The `music-lookup-artists` skill finds it, and knows the editions already settled. Take Discogs only for a box that MusicBrainz lacks. Done when one CD or SACD release has every disc and track of the folder at the same positions. Only CDs and SACDs count as discs, so a DVD in front of them shifts the numbers: `toolbox audio lookup --mbid <id>` prints the positions that Toolbox uses. The release may have more than the folder. With several editions, say which you took and why.

   A box that MusicBrainz splits into a release for each volume is tagged volume by volume. A Blu-ray, DVD, vinyl or download release from MusicBrainz has no rows in Toolbox: say that such a box can't be tagged yet, and stop.

3. **Dry run.** `toolbox audio tag "<folder>" <release> > dry.txt`. The release is an id or a link. From Discogs give the link, since the bare number of a master is read as some other release. Done when the last line is `Paired N, Errors 0` and N is your count.

   An `ERROR` line blocks the whole write: report it and stop. Toolbox pairs by name alone: a folder begins `CD 1` or `Disc 1`, and a file with its track number. For a release of several discs, folders without numbers pair only when their files, in order, fill every disc of the release. So check the release before you blame a name. Propose new names and wait, since the files are the owner's.

4. **Review** `dry.txt`. Done when each of these is settled:

   - **The edition.** Compare the new `TITLE` of the first and last track of each disc with the old one and with the file's name, and see that `ALBUM` and `LABEL` are those of your edition.
   - **`WARNING`, a length that differs.** Hold each against the `Length` of that row and its neighbours in `toolbox audio lookup --mbid <id>`: a match next door is a shifted disc, and none is another edition or performance. The absence of warnings proves little, since Toolbox is silent up to 12 seconds, and where the source has no length.
   - **Values that go.** Count by key the lines with nothing after the arrow. The stray keys are meant to go. Another key that a whole disc loses is a finding; a few tracks go in the report.
   - **People and ensembles** in a script that is not Latin: a finding.
   - **Lines about Discogs.** `unparsed Discogs position` is a track that got no row. `unmapped Discogs role` is a credit that got no field: a finding when it is a performer.

   A finding, or a warning that you can't explain, goes to the owner **before** you write, since [an undo](#undo) takes back more than this box. A clean review needs no yes.

5. **Write.** The same command with `--write`. Done when it exits 0 and printed a `Run ID`, or `0 file(s)` because nothing was left to change. An `ERROR` after the `Run ID` names a file that could not be saved, mostly because another program holds it. The rest is written: free that file and run the command again, which takes only what is left.

6. **Verify.** `toolbox audio verify "<folder>"` prints `[]`, and a second dry run says `0 file(s), 0 field(s) to change` for the same N. You need both: `verify` looks at keys and numbers only, and prints `[]` for a folder without a FLAC. Then delete your logs.

7. **Report** the release, N, the `Run ID`, and the files that [kept an old value](#what-the-dry-run-doesnt-show).

A box of hundreds of discs can stand at `Fetching release` for long, because its credits come page by page. Leave it running.

## Looks wrong, is right

- `DATE` `1962-65`: several sessions become one span.
- `INFO CD media without a folder`, a `TOTALDISCS` above the folder's discs, a `TOTALTRACKS` below the release's: the library holds parts of many boxes, and `TOTALTRACKS` counts the files paired on that disc. Never ask about a short box.
- `WORK` in the composer's language beside an English `TITLE`.
- A name that keeps an accent MusicBrainz lacks: the spelling with more accents wins, from the file or the source.

## What the dry run doesn't show

It lists what changes, never what a file keeps:

- **From MusicBrainz:** the old `DATE`, `WORK` and `ARTIST` of a track for which the release has none. An old `DATE` is often the year of the box. `toolbox audio lookup --mbid <id>` shows those tracks with `"Date": null`, `"Works": []` or `"Performers": []`. The old front cover stays too on a disc that the Cover Art Archive has none for: the progress line `Cover art:` counts the discs that got one.
- **From Discogs:** every album, title, credit, label and date that the file already has. Discogs fills only what is empty, and has no `DATE`, `VENUE`, `WORK` or cover.
- **Always:** `GENRE`, `COMMENT`, `PERFORMER`, `RATING`, ReplayGain, and every picture but the front cover. No Toolbox command removes them: say so when the owner asks for it.

The rules and their reasons are in `docs/adr` of the checkout: 0005 journal, 0008 credits, 0010 keys, 0011 `TITLE` and `WORK`, 0012 missing values and accents, 0013 `DATE`, 0019 pairing, discs and covers.

## Tag a box again

- **MusicBrainz was edited:** Toolbox answers from a copy that it keeps for a week, and `tag` can't refresh it. Run `toolbox audio lookup --mbid <id> --refresh | ConvertFrom-Json` first, since the plain JSON writes `á` as `\u00E1`. Done when it holds the new value: an edit still open to votes isn't there yet.
- **It had the wrong release:** the right one overwrites it, except for what [a file keeps](#what-the-dry-run-doesnt-show). When the right release is a Discogs one, that is nearly everything. Tell the owner which of those values stay wrong, and offer [an undo](#undo).
- **foobar2000 changed its tags:** it writes its own key names, and the placeholder that it shows for mixed values as a real value. A MusicBrainz run puts that right, except for what a file keeps. A Discogs run leaves the placeholder.

## Undo

`toolbox audio untag` takes no box and no run. It restores **every file of every run since the last untag**, which can be all the boxes of many weeks. So a failed check is no reason to run it: report the check, and leave the tags as they are.

1. List what it would restore, one line for each run, with its number of files and one of their paths:

   ```powershell
   sqlite3 -readonly "<checkout>\state\toolbox.db" "select run_id, count(distinct path), min(path) from tag_write_journal group by run_id"
   ```

2. Tell the owner which boxes go back, and that a `DATE` set by hand goes back too, where one of those runs had changed it. Wait for their yes. To put right one box alone, tag it again.
3. Probe one file of each box, run `untag`, and probe the same files again. Done when it exits 0 and their values are the old ones. A file that it names as missing was moved or can't be read: its values stay in the journal, so put it right and run `untag` again. The same goes for a file that is in use, which stops the run.

## A DATE that the owner corrects

MusicBrainz can hold the wrong session. Report the difference and change nothing. Only when the owner asks for it, for a box that they name, set it file by file:

```powershell
metaflac --remove-tag=DATE --set-tag=DATE=<value> "<file>"
```

Take each path from what `fd -u` prints and never type it: an accented name can be stored decomposed. Read the file back with `toolbox audio probe "<file>"`. The journal doesn't hold this change, and the next run on that box writes MusicBrainz's date again.
