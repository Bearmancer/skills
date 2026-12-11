# file-tracker-request

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Procedure, site notes and scripts for posting and checking music requests on the RED and OPS Gazelle trackers. `SKILL.md` holds the rules; `references/` holds per-site form maps and fill mechanics; `scripts/` builds, fills and verifies the payloads.

## Key Files

| File       | Description                                                                            |
| ---------- | -------------------------------------------------------------------------------------- |
| `SKILL.md` | Skill entry point: ground rules, defaults, research, posting procedure, bounty raising |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                                                                                      |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `references/` | `redacted.md` and `orpheus.md` (form contracts and value maps per site), `browser-fill.md` (browser injection and readback), `description.md` (Contents block, closing block, retrofitting), `failure-modes.md` (past failures) (see `references/CLAUDE.md`) |
| `scripts/`    | Payload builder, fill and verify scripts, bundle and payload server, builder test; see `scripts/CLAUDE.md` (see `scripts/CLAUDE.md`)                                                                                                                         |

## For AI Agents

- Research, extraction and source rules live in `../music-lookup-artists/`; `SKILL.md` links into its `references/` (`routing.md`, `exclusions.md`, `sites.md`, `extract.md`, `mcp-playbook.md`). Renaming those files breaks the links.
- The closing block text appears in both `references/description.md` and `CLOSING` in `scripts/build_payload.py`. Edit both together; the description file calls it the owner's verbatim wording.
- The bounty tiers appear in `SKILL.md` and in `TIERS` in `scripts/build_payload.py`. Change both.
- Site value maps (release types, bitrate codes, media codes) appear in `references/redacted.md`, `references/orpheus.md` and `scripts/build_payload.py`. Keep them in agreement.

## Dependencies

- Scripts use the Python standard library only and run with `uv run`.
- Browser steps use the `browse` tool described in `references/browser-fill.md`.
- Image rehost uses `curl.exe` against catbox.moe, or postimages.org through the browser.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
