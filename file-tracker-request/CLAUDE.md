# file-tracker-request

**Parent context:** `../CLAUDE.md`

## Purpose

Posting and checking music requests on the RED and OPS Gazelle trackers: rules (`SKILL.md`), per-site form maps and fill mechanics (`references/`), payload build, fill and verify (`scripts/`).

## Key Files

| File       | Description                                                                            |
| ---------- | -------------------------------------------------------------------------------------- |
| `SKILL.md` | Skill entry point: ground rules, defaults, research, posting procedure, bounty raising |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                                                                                      |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `references/` | Per-site form contracts, browser fill, description rules, failure modes (see `references/CLAUDE.md`) |
| `scripts/` | Payload builder, fill and verify scripts, bundle and payload server, builder test (see `scripts/CLAUDE.md`) |

## For AI Agents

- Research, extraction and source rules live in `../music-lookup-artists/`; `SKILL.md` links into its `references/` (`routing.md`, `exclusions.md`, `sites.md`, `extract.md`, `mcp-playbook.md`). Renaming those files breaks the links.
- The closing block text appears in both `references/description.md` and `CLOSING` in `scripts/build_payload.py`. Edit both (the owner's verbatim wording).
- Bounty tiers: `SKILL.md` and `TIERS` in `scripts/build_payload.py`; change both.
- Site value maps (release types, bitrate codes, media codes) appear in `references/redacted.md`, `references/orpheus.md` and `scripts/build_payload.py`. Keep them agreeing.

## Dependencies

- Scripts use the Python standard library only and run with `uv run`.
- Browser steps use the `browse` tool described in `references/browser-fill.md`.
- Image rehost uses `curl.exe` against catbox.moe, or postimages.org through the browser.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
