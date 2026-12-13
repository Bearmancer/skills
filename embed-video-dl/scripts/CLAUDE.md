# scripts

**Parent context:** `../CLAUDE.md`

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

- Fresh output folder, `0 ...` failure lines and the stub difference: `../CLAUDE.md`.

## Dependencies

- See `../CLAUDE.md`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
