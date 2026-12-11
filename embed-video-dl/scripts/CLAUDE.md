# scripts

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Scripts that find, decrypt and download HLS video from embed streaming sites.

## Key Files

| File                   | Description                                                                                                        |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------ |
| `m3u8-hunt.mjs`        | Lists manifest candidates and markers for one page; reports a Cloudflare challenge page instead of an empty result |
| `videplay-decrypt.mjs` | Decrypts a videplay embed and prints the resolved manifest URL                                                     |
| `videplay-dl.mjs`      | Decrypts, strips the PNG stub from each segment, concatenates, and remuxes to mp4 when ffmpeg is present           |
| `missav-dl.py`         | Downloads missav pages through `curl_cffi`                                                                         |

## For AI Agents

- Point the downloaders at a fresh output folder. Both delete every `seg-*.ts` in the folder after concatenating.
- Each script prints a `0 ...` line on an empty result and exits non-zero on failure. The two downloaders differ on the segment stub on purpose; `../CLAUDE.md` states the difference.

## Dependencies

- `bun` for the `.mjs` scripts, `uv` with `curl_cffi` for `missav-dl.py`, and `ffmpeg` for the mp4 remux.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
