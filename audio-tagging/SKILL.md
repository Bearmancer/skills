---
name: audio-tagging
description: "Use when tagging or retagging classical FLAC, or looking up a MusicBrainz release, barcode, catalogue number or work's recordings for tagging: tag a box set, find the release MBID, fix DISCNUMBER or TOTALDISCS, retag a box, apply MusicBrainz/Discogs tags, remove stray keys, undo a tagging run. Triggers: tag, DISCNUMBER, retag a box, audio tag, audio lookup, find MBID, stray keys."
---

# audio-tagging

Spec for tagging FLAC with `toolbox audio` (published exe on PATH). Every step is one toolbox command; the skill adds order and checks only.

## Invariants

- Every tag value is derived by toolbox code, never by model judgment. Never edit a tag by hand, never guess a disc layout, never "fix" a value toolbox wrote.
- Only `toolbox audio tag <folder> <release> --write` writes tags. `probe`, `verify`, `lookup`, `search` and `tag` without `--write` write nothing.
- After any Toolbox `.cs` edit, `dotnet publish src/App -c Release` first, or the old exe runs silently.

## Commands

| Command                                                                      | Use                                                                                     |
| ---------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| `toolbox audio probe <path>`                                                 | census of tag keys and DISCNUMBER forms                                                 |
| `toolbox audio search "<lucene query>"`                                      | release MBIDs matching a query                                                          |
| `toolbox audio lookup --mbid <id\|url>`                                      | tag mapping of one release                                                              |
| `toolbox audio lookup --barcode <n>` / `--catno <n>` / `--search "<lucene>"` | matching releases                                                                       |
| `toolbox audio lookup --work <mbid\|title> [--artist <text>]`                | a work's recordings, parts included                                                     |
| `toolbox audio lookup --batch <file>`                                        | one release lucene query per line; hits append to `<file>.jsonl`, finished rows skipped |
| `toolbox audio tag <folder> <release>`                                       | dry run: Reports, Errors, per-file diff, last line `Paired N, Errors N`                 |
| `toolbox audio tag <folder> <release> --write`                               | write, journalled; prints `Run ID: <id>`                                                |
| `toolbox audio untag`                                                        | restore every run since the last untag                                                  |
| `toolbox audio verify <path>`                                                | read back; prints `[]` when clean                                                       |

`<release>` is a MusicBrainz UUID or `musicbrainz.org` URL, or a Discogs integer or `discogs.com` URL. `lookup` always prints JSON; add `--refresh` to bypass the cache. Never pass a release-group id.

## Steps

Before step 1, **fresh exe**: compare `git -C C:\Users\Lance\Dev\Toolbox log -1 --format=%ci -- src` with the LastWriteTime of `artifacts\publish\src\App\release\toolbox.exe`. If the source is newer, run `dotnet publish C:\Users\Lance\Dev\Toolbox\src\App -c Release`. Check: the exe is newer than the last `src` commit.

Each step ends in a check. A failed check stops the run.

1. **Probe.** `toolbox audio probe <path>`. Check: exit 0, file count equals the FLAC count on disk (`fd -e flac . <path>`), no unparseable DISCNUMBER (report and stop).
2. **Find the MBID.** `toolbox audio search` or `lookup --barcode|--catno|--search`, or `lookup --mbid` to inspect one candidate. Check: one CD release that holds every disc and track the folder has, at the same positions; the release may hold more. With several editions, record which and why. A Discogs-only release uses the Discogs id.
3. **Dry run.** `toolbox audio tag <path> <release> > dry.txt`. Check: the last line is `Paired N, Errors 0` with N equal to the FLAC count.
4. **Review.** Read `dry.txt`. Check: no `ERROR` lines. Any Error blocks the whole write: report it to the owner and stop, never work around it. Also tally the changes by key, check LABEL values, check name fields for non-Latin residue (expect none) and confirm DATE changes (normally none).
5. **Write.** Rerun step 3 with `--write`. Check: exit 0 and a `Run ID:` line.
6. **Verify.** `toolbox audio verify <path>`. Check: exit 0 and output is `[]`. Then delete the dry-run and write logs; ask keep-or-delete for anything ambiguous.
7. **Roll back.** On a failed check or owner request: `toolbox audio untag`. It reverts every run since the last untag in one call, so boxes written in the same stretch revert together. Then `toolbox audio probe <path>` and compare with step 1.

Success: step 6 returns `[]`.

## Owner rulings

- Pairing is by position only: the folder's `CD n` and the file's track number give the slot; tags on disk and lengths never decide it (ADR 0019).
- Only CD media count as discs; DVD, BD and Digital Media releases give no rows.
- Pictures and every `REPLAYGAIN_*` key survive; all other keys outside the allowed set are removed (ADR 0010).
- Discogs runs are fill-only for the metadata keys; MusicBrainz runs write empty for a missing field, except `ARTIST` and an undated `DATE` (ADR 0012).
- `TITLE` is the Track title (ADR 0011). `GENRE` is never written (ADR 0010).
- Disc and track counts need not match the release. `TOTALDISCS` is the release's CD count; `TOTALTRACKS` is the number of FLACs paired on that disc. Never ask to reconcile a short folder (a folder with no `CD n` names is the exception: it needs every disc).

## Laptop

The library is on laptop `G:`; its shell is PowerShell. Probe with `ssh -o BatchMode=yes laptop "echo ok"`. Put the commands in a short `.ps1`, `scp` it to `C:/Users/Lance/AppData/Local/Temp/` and run it with `ssh -o BatchMode=yes laptop "powershell -NoProfile -File <path>"`. Accented paths go in a UTF-8 file read with `Get-Content -LiteralPath <file> -Encoding utf8`, never on the ssh line.
