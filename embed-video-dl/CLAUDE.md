# embed-video-dl

**Parent context:** `../CLAUDE.md`

## Purpose

Holds the recipe and helper scripts for finding and downloading HLS video from embed-based streaming sites that yt-dlp cannot extract from. The scripts cover manifest hunting, videplay payload decryption, and two site-specific downloaders.

## Key Files

| File       | Description                                                                                                     |
| ---------- | --------------------------------------------------------------------------------------------------------------- |
| `SKILL.md` | Skill entry point: page-to-manifest chain, decrypt recipe, browser capture, downloader choice, per-site recipes |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                                                                                                                                                                                                                                                        |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `scripts/`    | `m3u8-hunt.mjs` lists manifest candidates and markers for a page; `videplay-decrypt.mjs` prints the decrypted manifest URL; `videplay-dl.mjs` decrypts, strips the PNG stub, concatenates and remuxes; `missav-dl.py` downloads missav pages through `curl_cffi` (see `scripts/CLAUDE.md`)                                                                                                                                     |
| `references/` | `downloaders-and-transport.md` holds the decision table, downloader matrix and transport/capture matrix for routes other than yt-dlp; `alternatives-verdict.md`, `hls-alternatives-cli.md`, `hls-alternatives-runtime.md` and `decrypt-mechanisms.md` hold the source-cited evidence; `findings-guide.md` and `glossary.md` give the reading rules and terms; `SKILL.md` section 6 points to them (see `references/CLAUDE.md`) |

## For AI Agents

- `videplay-decrypt.mjs` and `videplay-dl.mjs` each carry their own copy of the EVP_BytesToKey and AES-256-CBC decrypt. Change a decrypt fix in both, and update `SKILL.md` section 2 with it.
- The two downloaders differ on the segment stub on purpose. `videplay-dl.mjs` strips 70 bytes from any segment that starts with the PNG magic. `missav-dl.py` strips only when byte 70 is the MPEG-TS sync byte `0x47`, because missav segments are plain TS under a `.jpeg` name.
- Both downloaders write `seg-NNNNN.ts` into the output folder, then delete every `seg-*.ts` there after concatenating. Point them at a fresh folder, never one holding other segment files.
- Each script prints its result to stdout and ends failures with a `0 ...` line (`0 candidates`, `0 manifests`, `0 variants`, `0 segments`) and a non-zero exit where it exits. Keep that, so an empty run is never silent.
- `missav-dl.py` has no inline dependency block; `curl_cffi` must come from the `uv run` invocation.
- `m3u8-hunt.mjs` reports a Cloudflare challenge page instead of `0 candidates`. That message is what sends the reader to the fallback ranking in `SKILL.md`.

## Dependencies

- `bun`, which runs the `.mjs` scripts (they use `Bun.argv` and top-level `await`).
- `curl_cffi`, imported by `missav-dl.py`.
- `ffmpeg`, called by both downloaders for the mp4 remux; a missing `ffmpeg` leaves the `.ts`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
