# scripts

**Parent context:** `../CLAUDE.md`

## Purpose

Run the pipeline (merge or cut, verify, delete sources), audit the library, test the checks. Python runs with `uv run`; PowerShell needs PowerShell 7.

## Key Files

| File                       | Description                                                                                                                                                                                                                                                      |
| -------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `curate.py`                | Core module and CLI: `plan`, `merge`, `verify`, `vacuum plan`, `vacuum apply`. Also holds helpers other scripts import (`run`, `run_out`, `plain`, `KEY_RX`, `title_atoms`, `probe_header`, `global_title`)                                                      |
| `firstcurate.py`           | Cuts whole-title rips into per-work MKVs from a manifest, verifies, and deletes sources (and an optional `discSource` original disc) only when coverage is proven                                                                                                |
| `namecheck.py`             | Flags default names, key or nickname in filenames, titles differing from filenames, repeats of sibling files, leftover `VIDEO_TS` and disc image files, paths over 240, image-only folders, and folder names lacking years (`--library`: every top-level folder) |
| `filings.py`               | Read-only audit of the concert and spoken-word libraries (misfiled non-music, duplicates, missing `tags.json`, unflagged relocations, missing files not flagged `lossAccepted`, stale `lossAccepted` flags)                                                      |
| `preflight.py`             | Checks tools, staging space and one-heavy-job-per-volume; writes `preflight.json` in the folder                                                                                                                                                                  |
| `check.py`                 | Single gate: runs the test files, then `preflight.py` and `namecheck.py` on each folder given                                                                                                                                                                    |
| `closecheck.py`            | Confirms each named path exists, and matches a given byte size, before a ticket is closed                                                                                                                                                                        |
| `sync-disc.py`             | Sets each `tags.json` `disc` field to its folder path relative to a root; modes `report`, `apply`, `undo` with a journal file                                                                                                                                    |
| `Invoke-Merge.ps1`         | Manifest-driven merge driver for one folder: append movement rips, set chapters and titles, verify, delete movement sources                                                                                                                                      |
| `Run-Batch.ps1`            | Runs `Invoke-Merge.ps1` per folder from `manifest.json`, retries failures once, ends with a disk census                                                                                                                                                          |
| `Get-MergeManifest.ps1`    | Builds `manifest.json` and `manifest-review.md` from `tags.json` and the data file                                                                                                                                                                               |
| `merge-manifest.data.psd1` | Data file for `Get-MergeManifest.ps1`: one batch's folder specs, research overrides, owner rulings and review text                                                                                                                                               |
| `Apply-Restyle.ps1`        | Applies an approved restyle mapping (renames, retitles, `tags.json` sync) with `-PreflightOnly` and `-VerifyOnly` modes                                                                                                                                          |
| `Dvd-Paths.ps1`            | Resolves PowerShell-side roots (`DVD_SOURCES`, `DVD_WORK`) from environment variables with defaults                                                                                                                                                              |
| `test_namecheck.py`        | Tests for `namecheck.py`                                                                                                                                                                                                                                         |
| `test_vacuum.py`           | Tests for `curate.py` vacuum and the `firstcurate.py` purge hook                                                                                                                                                                                                 |
| `test_wholedisc.py`        | Tests for decode-noise masking, coverage gaps and whole-disc repeat detection                                                                                                                                                                                    |
| `test_filings.py`          | Tests for `filings.py`                                                                                                                                                                                                                                           |

## For AI Agents

- `check.py` runs only `test_namecheck.py`, `test_vacuum.py` and `test_wholedisc.py`; `test_filings.py` is not in its list. A new test file not added there is skipped.
- `namecheck.py`, `filings.py` and `firstcurate.py` import from `curate.py`; renaming or changing a helper there breaks them.
- Each test file is a plain script run with `uv run scripts/<file>`, not a pytest module.
- `Dvd-Paths.ps1` is the only place PowerShell defaults roots; `Invoke-Merge.ps1`, `Run-Batch.ps1`, `Get-MergeManifest.ps1` and `Apply-Restyle.ps1` dot-source it. Hard-code no root elsewhere.
- `Invoke-Merge.ps1` writes `runlog.json` and its temp XML and lock files beside itself, and `Run-Batch.ps1` defaults `manifest.json` and `batch-console.log` to its own folder.
- `Run-Batch.ps1` hashes `Invoke-Merge.ps1` and stops the sweep if it changes mid-run; never edit the driver mid-batch.
- `merge-manifest.data.psd1` records one batch's owner rulings, not general rules; generator logic belongs in `Get-MergeManifest.ps1`. `Get-MergeManifest.ps1` reads another data file from `-DataPath` or `DVD_MANIFEST_DATA`.
- Exit codes are the completion signal: `0` clean; `1` findings or a stopped folder; `2` bad input (`namecheck.py`, `filings.py`, `preflight.py`).
- Any failure prints a result and exits non-zero (stop, don't repair); add no silent fallbacks.

## Dependencies

- `uv` to run the Python scripts.
- `ffmpeg` and `ffprobe` on PATH.
- MKVToolNix on PATH: `mkvmerge`, `mkvextract`, `mkvpropedit`, and `mkvinfo` for `Invoke-Merge.ps1`.
- `fd` on PATH, used by `namecheck.py`.
- `makemkvcon64`, watched by `preflight.py` as a heavy job.
- PowerShell 7 (`pwsh`) for the `.ps1` scripts; `preflight.py` also calls `powershell.exe` to list processes.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
