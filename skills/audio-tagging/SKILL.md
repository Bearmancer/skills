---
name: audio-tagging
description: "Tag classical FLAC folders with toolbox: find a box's MBID or barcode, tag or retag it, fix disc numbers and dates, remove stray keys, undo a run. Needs the PC. Not for recording facts (music-lookup-artists)."
---

# audio-tagging

Tagging FLAC with `toolbox audio` (published exe on PATH of a device that has the Toolbox checkout). Each step is one toolbox command; the skill adds only order and checks.

## Invariants

- Every tag value is derived by toolbox code, never by model judgment. Never edit a tag by hand, never guess a disc layout, never "fix" a value toolbox wrote.
- Only `toolbox audio tag <folder> <release> --write` writes tags. `probe`, `verify`, `lookup`, `search` and `tag` without `--write` write nothing.
- After any Toolbox `.cs` edit, `dotnet publish src/App -c Release` first, or the old exe runs silently.

## Commands

| Command                                             | Use                                                                              |
| --------------------------------------------------- | -------------------------------------------------------------------------------- |
| `toolbox audio probe <path>`                        | a file's tags, or a folder's census of tag keys and DISCNUMBER forms             |
| `toolbox audio search` / `toolbox audio lookup ...` | release lookup: adapter documented in `music-lookup-artists/references/sites.md` |
| `toolbox audio tag <folder> <release>`              | dry run: Reports, Errors, per-file diff, last line `Paired N, Errors N`          |
| `toolbox audio tag <folder> <release> --write`      | write, journalled; prints `Run ID: <id>`                                         |
| `toolbox audio untag`                               | restore every run since the last untag                                           |
| `toolbox audio verify <path>`                       | read back; prints `[]` when clean                                                |

`<release>` is a MusicBrainz UUID or `musicbrainz.org` URL, or a Discogs integer or `discogs.com` URL. Never pass a release-group id.

## Steps

Before step 1, **fresh exe**: compare `git -C <Toolbox checkout> log -1 --format=%ci -- src` with the LastWriteTime of `artifacts\publish\src\App\release\toolbox.exe`. If the source is newer, run `dotnet publish <Toolbox checkout>\src\App -c Release`. Check: the exe is newer than the last `src` commit.

Each step ends in a check; a failed check stops the run.

1. **Probe.** `toolbox audio probe <path>`. Check: exit 0, file count equals the FLAC count on disk (`fd -e flac . <path>`), no unparseable DISCNUMBER (report and stop).
2. **Get the release id** from the `music-lookup-artists` skill (release identification), then tag. Check: one CD release that holds every disc and track the folder has, at the same positions; the release may hold more. With several editions, record which and why. A Discogs-only release uses the Discogs id.
3. **Dry run.** `toolbox audio tag <path> <release> > dry.txt`. Check: the last line is `Paired N, Errors 0` with N equal to the FLAC count.
4. **Review.** Read `dry.txt`. Check: no `ERROR` lines; any Error blocks the whole write: report it to the owner and stop, never work around it. Tally changes by key, check LABEL values, check name fields for non-Latin residue (expect none), confirm DATE changes (normally none).
5. **Write.** Rerun step 3 with `--write`. Check: exit 0 and a `Run ID:` line.
6. **Verify.** `toolbox audio verify <path>`. Check: exit 0 and output is `[]`. Then delete the dry-run and write logs; ask keep-or-delete for anything ambiguous.
7. **Roll back.** On a failed check or owner request: `toolbox audio untag`. It reverts every run since the last untag at once, so boxes written in the same stretch revert together. Then `toolbox audio probe <path>` and compare with step 1.

Success: step 6 returns `[]`.

## Owner rulings

- Pairing is by position only: the folder's `CD n` and the file's track number give the slot; tags on disk and lengths never decide it (ADR 0019).
- Only CD media count as discs; DVD, BD and Digital Media releases give no rows.
- Pictures and every `REPLAYGAIN_*` key survive; all other keys outside the allowed set are removed (ADR 0010).
- Missing-value runs follow ADR 0012 (ruling below).
- `TITLE` is the Track title (ADR 0011). `WORK` is the linked Work title, the parent Work for a movement, on MusicBrainz runs only (ADR 0011). `GENRE` is never written (ADR 0010).
- **DATE stays as written (2026-11-17).** It spans the earliest begin to the latest end across a recording's relations: one exact date is written verbatim (YYYY-MM-DD); same year and month gives YYYY-MM; same year, different months gives YYYY; several years give YYYY-YY or YYYY-YYYY. A MusicBrainz date can be wrong for the actual performance (Solti London Dance Suite: MB 1965-02, actual 1965-05): report the difference, and override DATE only when the owner asks for a named box, per file with `metaflac --remove-tag=DATE --set-tag=DATE=<value> <file>`, resolving the path with `fd -u` (names may be decomposed Unicode). The write is not journaled, so `untag` does not restore it, and a Toolbox retag of that box reverts it to the source date.
- Missing value (2026-11-22): a MusicBrainz run writes empty for a field the source lacks, so the on-disk value goes, DATE included (reissue years die). A Discogs run fills only empty fields among the 11 metadata keys and a non-empty on-disk value survives; it writes no DATE. `ARTIST` is the exception on both: no performers from source, the on-disk value stays.
- Toolbox writes 16 Vorbis keys: ALBUM, ALBUM ARTIST, TITLE, WORK, COMPOSER, CONDUCTOR, ORCHESTRA, SOLOISTS, ARTIST, VENUE, DATE, LABEL, DISCNUMBER, TRACKNUMBER, TOTALDISCS, TOTALTRACKS. GENRE, PERFORMER, COMMENT and RATING are never written. Names come as sort names ("Solti, Georg") with honorifics ("Sir") stripped; a non-Latin credit resolves to the artist's primary English alias. LABEL comes from the release's label-info.
- A folder whose rows are off by more than the ±12 s length tolerance pairs with no tier and is never written: the fix is the MusicBrainz lengths, not the tolerance.
- MKV video goes through mkvpropedit (`dvd-concert-curation`); APE images are split to per-track FLAC first. Claude Code only: in Claude Chat, hand the tag plan to the owner.
- Disc and track counts need not match the release. `TOTALDISCS` counts audio media only, never DVD, Blu-ray or Data discs (the release's CD count); `TOTALTRACKS` is the number of FLACs paired on that disc. Library boxes are partial copies of the release, so MusicBrainz media with no matching folder are skipped, not errors: never ask to reconcile a short folder (a folder with no `CD n` names is the exception: it needs every disc).
- The write journal is the SQLite file `state/toolbox.db` (in the Toolbox repo): `untag` and `Run ID` read it, so a run is restorable only while that file survives.

## Traps

- Concurrent journal appends on a network mount interleave and corrupt lines (2026-12-02, G: drive, 8 threads). Journal from one writer, or rely on the full tag backup JSON as the restore authority.
- foobar2000 bulk Properties writes its UI placeholder literally and renames Toolbox's fields: re-run Toolbox after any foobar tag pass.
- G: (Google Drive): a plain recursive listing of a deep path can return empty. Use `fd -e flac . "<path>"` or `[IO.Directory]::EnumerateFiles(path,'*.flac','AllDirectories')`.
- Huge boxes take longer, because Toolbox backfills credits by browsing recordings.

## Laptop

The library is on laptop `G:`; its shell is PowerShell. Probe with `ssh -o BatchMode=yes laptop "echo ok"`. Put the commands in a short `.ps1`, `scp` it to `C:/Users/Lance/AppData/Local/Temp/` and run it with `ssh -o BatchMode=yes laptop "powershell -NoProfile -File <path>"`. Accented paths go in a UTF-8 file read with `Get-Content -LiteralPath <file> -Encoding utf8`, never on the ssh line.
