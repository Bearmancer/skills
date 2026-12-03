# Writing FLAC tags (Toolbox)

**OpenCode-only branch:** it needs a shell and the local Toolbox exe. In Claude Chat (Desktop/Android), stop at the lookup and hand the tag plan to the owner.

FLAC tags are written only by `toolbox audio tag` (repo `C:\Users\Lance\Dev\Toolbox`, used as is). It pairs files to the release's tracks by disc and track number and writes a journalled, undoable tag set (`state/toolbox.db`). Undo restores only the newest run. MKV video goes through mkvpropedit (`dvd-concert-curation`), and APE images are split to per-track FLAC first.

## What Toolbox writes

There are 15 Vorbis keys: ALBUM, ALBUM ARTIST, TITLE, COMPOSER, CONDUCTOR, ORCHESTRA, SOLOISTS, ARTIST, VENUE, DATE, LABEL, DISCNUMBER, TRACKNUMBER, TOTALDISCS, TOTALTRACKS. GENRE, PERFORMER, COMMENT and RATING are declared but never written.

- **DATE stays as written (owner ruling 2026-11-17).** It spans the earliest begin to the latest end across a recording's relations. A single exact date is written verbatim (YYYY-MM-DD); the same year and month gives YYYY-MM; the same year but different months gives YYYY; several years give YYYY-YY or YYYY-YYYY. A MusicBrainz date value can be wrong for the actual performance (Solti London Dance Suite: MB 1965-02, actual 1965-05). Report a difference; override DATE only when the owner asks for a named box — then with `--dates map.json` (a JSON object of `"disc-track"` → date, written in place of the source date for the keys it lists; unlisted keys keep source behaviour) and `--fields DATE`, which limits the run to that key and leaves every other tag on disk alone, keys outside the 19 included.
- Names come as sort names ("Solti, Georg"), and honorifics ("Sir") are stripped. A non-Latin credit resolves to the artist's primary English alias.
- LABEL comes from the release's label-info. TOTALDISCS counts audio media only (no DVD, Blu-ray or Data discs).
- Missing-value behaviour (owner ruling 2026-11-22): on a MusicBrainz run a field the source lacks is written empty, so its on-disk value goes — DATE included, reissue years die. On a Discogs run the 11 metadata keys fill only empty fields and a non-empty on-disk value survives. `ARTIST` is the exception on both: no performers from source, the on-disk value stays.
- Box recording dates come from the Discogs box release's `notes` field, which transcribes the booklet: `CD 12 44:27` then `Recording: <place>, January 27, 1979 [1-15]; September 25, 1978 [16]`. Blocks can cover several discs (`CD 90 29:36 | 91 69:39`) and brackets list the tracks a date covers. `GET api.discogs.com/releases/<id>` needs the `DISCOGS_TOKEN` environment variable (anonymous gets 401); the web page needs a real browser. The MusicBrainz release date for a box is the compilation year and never the recording date.
- The Discogs source writes no DATE.

Library boxes (partial copies: fewer discs on disk than in MB, and unmatched MB media are skipped):

| Box                                   | Release MBID                         |
| ------------------------------------- | ------------------------------------ |
| Karajan - Complete EMI Recordings v.1 | b92d6fd5-c9d9-427d-9c97-02a03a1ea384 |
| Karajan DG Split                      | 4a31ba40-a2d1-4491-b7b3-3bc4abaaca3d |
| Solti Complete Chicago Recordings     | 4f4e5b1f-29e0-4407-b95b-67d834820ba9 |
| Solti in Europe (2023)                | 648443f1-5ee6-4f92-b218-53cbd11a6a45 |
| Solti London (2021)                   | f01d0418-f03c-4c86-b4af-20fd33dbd920 |
| Mehta Complete Columbia (1965-2015)   | 1a2cbaf9-59d7-43e0-8a09-ee4c20bd2bc9 |

A folder whose release rows are off by more than the ±12 s length tolerance pairs with no tier and is never written — the fix is the MusicBrainz lengths, not the tolerance. To tag such a folder's DATE alone, point `--mbid` at the original album release that holds the same recordings (its medium lengths are usually sane) and pass `--fields DATE`, so only the date moves and the album's own titles never reach the files.

## Steps

1. **Resolve the release.** `toolbox audio tag` takes a release MBID (`--mbid`) or a Discogs release (`--discogs`), never a release-group. Find it through the matrix's release-identification row (`routing.md`).
   _Done when:_ the release's media and track layout matches the files on disk.
2. **Fresh exe.** Compare `git -C C:\Users\Lance\Dev\Toolbox log -1 --format=%ci -- src` with the LastWriteTime of `artifacts\publish\src\App\release\toolbox.exe`. If the source is newer, run `dotnet publish C:\Users\Lance\Dev\Toolbox\src\App -c Release`.
   _Done when:_ the exe is newer than the last `src` commit.
3. **Dry run.** Set a UTF-8 console first, because pwsh defaults to cp1252:
   ```powershell
   [Console]::OutputEncoding = [Text.Encoding]::UTF8
   toolbox audio tag "<path>" --mbid <mbid> --dry-run 2>&1 | Tee-Object "$env:TEMP\opencode\dry_<name>.txt"
   ```
   _Done when:_ it exits 0 with a plan.
4. **Read the plan.** Tally the changes by key, check the LABEL values, check the name fields for non-Latin residue (expect none), and confirm the DATE changes (normally none). Explain any pairing error (a duplicate track number, no matching row) before going on.
   _Done when:_ every anomaly is explained or fixed.
5. **Back up** every FLAC's tags (`uv pip install mutagen` once per machine):
   ```powershell
   uv run <skill dir>/scripts/backup_tags.py "<path>" "$env:TEMP\opencode\backup_<name>.json"
   ```
   _Done when:_ the JSON covers every FLAC.
6. **Apply, owner-gated.** Show the plan and get approval, then run the same command without `--dry-run`.
   _Done when:_ it exits 0 and reports a Run ID.
7. **Prove it on disk** with mutagen (`FLAC(path).tags`) or `metaflac --export-tags-to=-`, never ffprobe (ffprobe renames Vorbis keys and collapses duplicates). Set-check the whole tree: each field's distinct values match the plan, there is one spelling per person, and the file count equals `fd -e flac`.
   _Done when:_ the tags on disk match the approved plan.
8. **Close out.** Delete the dry-run, write logs and backup once verified, and ask keep-or-delete for anything ambiguous.

## Traps

- Concurrent journal appends on a network mount interleave and corrupt lines (2026-12-02, G: drive, 8 threads). Journal from one writer, or rely on the full tag backup JSON as the restore authority.
- foobar2000 bulk Properties writes its UI placeholder literally and renames Toolbox's fields, so re-run Toolbox after any foobar tag pass.
- G: (Google Drive) enumeration: a plain recursive listing of a deep path can return empty. Use `fd -e flac . "<path>"` or `[IO.Directory]::EnumerateFiles(path,'*.flac','AllDirectories')`.
- Huge boxes take longer, because Toolbox backfills credits by browsing recordings.
