---
name: audio-tagging
description: "Use when tagging or retagging classical FLAC, or looking up a MusicBrainz release, barcode, catalogue number or work's recordings for tagging: tag a box set, find the release MBID, fix DISCNUMBER or TOTALDISCS, retag a box, apply MusicBrainz/Discogs tags, remove stray keys, undo a tagging run. Triggers: tag, DISCNUMBER, retag a box, audio tag, audio lookup, find MBID, stray keys."
---

# audio-tagging

Spec for tagging FLAC with `toolbox audio` (published exe on PATH). Every step is one toolbox command; the skill adds order and checks only.

## Invariants

- Every tag value is derived by toolbox code, never by model judgment. Never edit a tag by hand, never guess a disc layout, never "fix" a value toolbox wrote.
- Only `toolbox audio tag` writes tags. `probe`, `verify`, `lookup` and `tag --dry-run` write nothing.
- `--fields` is slated for removal: never use it.
- `--accept-alarms` only when the owner names it.
- After any Toolbox `.cs` edit, `dotnet publish src/App -c Release` first, or the old exe runs silently.

## Commands

| Command                                                                                   | Use                                                                                     |
| ----------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| `toolbox audio probe <path>`                                                              | census of tag keys and DISCNUMBER forms                                                 |
| `toolbox audio lookup --mbid <id\|url>`                                                   | tag mapping of one release                                                              |
| `toolbox audio lookup --barcode <n>` / `--catno <n>` / `--search "<lucene>"`              | matching releases                                                                       |
| `toolbox audio lookup --work <mbid\|title> [--artist <text>]`                             | a work's recordings, parts included                                                     |
| `toolbox audio lookup --batch <file>`                                                     | one release lucene query per line; hits append to `<file>.jsonl`, finished rows skipped |
| `toolbox audio tag <path> (--mbid <id>\|--discogs <id>) --dry-run --json`                 | plan, diffs, alarms, unpaired folders as JSON                                           |
| `toolbox audio tag <path> (--mbid\|--discogs) [--dates <map.json>] [--booklet <discogs>]` | write, journalled                                                                       |
| `toolbox audio tag --undo`                                                                | restore the newest run                                                                  |
| `toolbox audio verify <path>`                                                             | read back; prints `[]` when clean                                                       |

`lookup` always prints JSON; add `--refresh` to bypass the cache. `tag` accepts an id or a full release URL. Exactly one of `--mbid`/`--discogs`.

## Steps

Before step 1, **fresh exe**: compare `git -C C:\Users\Lance\Dev\Toolbox log -1 --format=%ci -- src` with the LastWriteTime of `artifacts\publish\src\App\release\toolbox.exe`. If the source is newer, run `dotnet publish C:\Users\Lance\Dev\Toolbox\src\App -c Release`. Check: the exe is newer than the last `src` commit.

Each step ends in a check. A failed check stops the run.

1. **Probe.** `toolbox audio probe <path>`. Check: exit 0, file count equals the FLAC count on disk (`fd -e flac . <path>`), no unparseable DISCNUMBER (report and stop). Missing DISCNUMBER is expected on first tagging.
2. **Find the MBID.** `toolbox audio lookup --barcode|--catno|--search ...`, or `--mbid` to inspect one candidate. Check: one release whose disc and track layout matches the folder; with several editions, record which and why. A Discogs-only release uses `--discogs`. Never pass a release-group id.
3. **Dry run.** `toolbox audio tag <path> --mbid <id> --dry-run --json > dry.json`. Check: exit 0 and `dry.json` is valid JSON.
4. **Review.** Read the alarms and unpaired folders in `dry.json`. Check: both lists are empty. Otherwise report them to the owner and stop; never work around them. Also tally the changes by key, check LABEL values, check name fields for non-Latin residue (expect none), and confirm DATE changes (normally none). Explain any pairing error (duplicate track number, no matching row) before step 5.
5. **Write.** Rerun step 3 without `--dry-run --json`. Check: exit 0 and a `Run ID:` line. The command refuses on alarms (nothing written) and exits 1 on unpaired folders (paired folders already written).
6. **Verify.** `toolbox audio verify <path>`. Check: exit 0 and output is `[]`. Then delete the dry-run and write logs; ask keep-or-delete for anything ambiguous.
7. **Roll back.** On a failed check or owner request: `toolbox audio tag --undo`. It pops one run per call. Then `toolbox audio probe <path>` and compare with step 1.

Success: step 6 returns `[]`.

## Owner rulings

- Missing DISCNUMBER: skip tier 1, fall through, report at tier 4 if none pair (ADR 0009).
- Unparseable DISCNUMBER (e.g. `8/x`): report it, never coerce.
- Pictures and every `REPLAYGAIN_*` key survive; all other keys outside the allowed set are removed (ADR 0010).
- Discogs runs are fill-only for the metadata keys; MusicBrainz runs write empty for a missing field.
- A folder whose lengths pair at no tier is left unwritten: the fix is the source lengths, not the tool.

## Laptop

The library is on laptop `G:`; its shell is PowerShell. Probe with `ssh -o BatchMode=yes laptop "echo ok"`. Put the commands in a short `.ps1`, `scp` it to `C:/Users/Lance/AppData/Local/Temp/` and run it with `ssh -o BatchMode=yes laptop "powershell -NoProfile -File <path>"`. Accented paths go in a UTF-8 file read with `Get-Content -LiteralPath <file> -Encoding utf8`, never on the ssh line.
