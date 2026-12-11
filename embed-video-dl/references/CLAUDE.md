# references

**Parent context:** `../CLAUDE.md`

## Purpose

Decision tables for routes to video that yt-dlp cannot handle: downloaders, transport, and browser capture.

## Key Files

| File                           | Description                                                                                                                          |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------ |
| `downloaders-and-transport.md` | Decision table for a manifest in hand, the downloader matrix, and the transport and capture matrix; `SKILL.md` section 6 points here |
| `alternatives-verdict.md`      | Combined verdict per site class and the list of unverified carry-overs; read first                                                   |
| `hls-alternatives-cli.md`      | Source-cited survey of CLI downloaders for `EXT-X-KEY` HLS and the AES-128 key-override log                                          |
| `hls-alternatives-runtime.md`  | Survey of browser automation, traffic capture, TLS-impersonating clients and JS hosts, with the per-case route                       |
| `decrypt-mechanisms.md`        | Decrypt ground truth: the videplay `ply(pox,dp)` CryptoJS decrypt, runtime capture, blocking inventory, the PNG-stub segment format  |
| `findings-guide.md`            | Rules for reading and extending the evidence files                                                                                   |
| `glossary.md`                  | Terms the evidence files use (V, M, B, Lane A, Lane B, UNVERIFIED, carry-over)                                                       |

## For AI Agents

- The evidence files carry their per-claim sources and test logs. Claims marked UNVERIFIED stay unverified until re-run; re-check a claim before relying on it.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
