# music-lookup-artists

**Parent context:** `../CLAUDE.md`

## Purpose

Music metadata lookups: ranked sources, bans, search-MCP routing, extraction formats, tagging notes.

## Key Files

| File       | Description                                                                                  |
| ---------- | -------------------------------------------------------------------------------------------- |
| `SKILL.md` | Skill entry point: environment contract, failure ledger rule, five task branches, file index |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `references/` | The lookup rules (see `references/CLAUDE.md`) |
| `scripts/` | `mb_release.py`, MusicBrainz query to CSV (see `scripts/CLAUDE.md`) |

## For AI Agents

- `file-tracker-request` consumes the JSON schema in `references/extract.md` (`format_contents.py` reads `works[].cd` and `works[].works[].composer/work`) and links into `routing.md`, `exclusions.md`, `sites.md` and `mcp-playbook.md`. Change the schema or rename these files only together with `../file-tracker-request/`.
- Generic MCP routing (per-server mechanics, the escalation ladder, ledger rules, briefing skeleton) lives in the `web-mcp-routing` skill. This folder keeps only music-site facts and owner rulings; never copy tool limits or generic gotchas back in. Owner route-order rulings go in the "Owner order" section of `references/mcp-playbook.md`.
- The decision ladder has one copy, in `references/mcp-playbook.md` (`routing.md` points to it).
- Banned domains are listed only in `references/exclusions.md`; briefings and searches cite that file.
- The tagging procedure lives in the `audio-tagging` skill; add no steps to `references/tagging.md`.
- One credential, `DISCOGS_TOKEN`, for one call (`SKILL.md`); add no other to any reference or script.

## Dependencies

- `scripts/mb_release.py` imports `musicbrainzngs` and sets its own User-Agent to `music-lookup-artists`.
- `references/` rely on the `toolbox audio lookup` and `toolbox audio tag` commands, the `audio-tagging`, `dvd-concert-curation` and `web-mcp-routing` skills, and the Exa, Tavily, Firecrawl, zenrows and tinyfish MCPs.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
