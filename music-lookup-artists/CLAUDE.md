# music-lookup-artists

**Parent context:** `../CLAUDE.md`

## Purpose

Single home for music metadata lookups: ranked sources, bans, search-MCP routing, extraction formats and tagging notes. `SKILL.md` routes each task to a branch; `references/` holds the rules and `scripts/` one MusicBrainz helper.

## Key Files

| File       | Description                                                                                  |
| ---------- | -------------------------------------------------------------------------------------------- |
| `SKILL.md` | Skill entry point: environment contract, failure ledger rule, five task branches, file index |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `references/` | `routing.md` (source matrix and stop rule), `exclusions.md` (banned streaming and label domains), `sites.md` (per-site traps and `toolbox audio lookup` recipes), `mcp-playbook.md` (owner route order, tally gate, music-site MCP notes, decision ladder, music briefing), `failures.md` (dead-route seed ledger), `extract.md` (tracker-extract JSON, classification, cast sheet), `tagging.md` (Toolbox FLAC tags), `dvd-tags-json.md` (tags.json schema and research method) (see `references/CLAUDE.md`) |
| `scripts/`    | `mb_release.py`: prints one CSV row per recording for each MusicBrainz lucene query given as an argument (see `scripts/CLAUDE.md`)                                                                                                                                                                                                                                                                                                                                                                            |

## For AI Agents

- `file-tracker-request` consumes the JSON schema in `references/extract.md` (`format_contents.py` reads `works[].cd` and `works[].works[].composer/work`) and links into `routing.md`, `exclusions.md`, `sites.md` and `mcp-playbook.md`. Change the schema or rename these files only together with `../file-tracker-request/`.
- Generic MCP routing (per-server mechanics, the escalation ladder, ledger rules, briefing skeleton) lives in the `web-mcp-routing` skill. This folder keeps only music-site facts and owner rulings: do not copy tool limits or generic gotchas back in. Owner route-order rulings go in the "Owner order" section of `references/mcp-playbook.md`.
- The decision ladder has one copy, in `references/mcp-playbook.md`; `routing.md` points to it. Do not restate it elsewhere.
- Banned domains are listed only in `references/exclusions.md`; briefings and searches cite that file.
- `references/tagging.md` states that the tagging procedure lives in the `audio-tagging` skill; do not add steps there.
- `SKILL.md` allows one credential, `DISCOGS_TOKEN`, for one call. Do not add other credentials to any reference or script.

## Dependencies

- `scripts/mb_release.py` imports `musicbrainzngs` and sets its own User-Agent to `music-lookup-artists`.
- `references/` rely on the `toolbox audio lookup` and `toolbox audio tag` commands, the `audio-tagging`, `dvd-concert-curation` and `web-mcp-routing` skills, and the Exa, Tavily, Firecrawl, zenrows and tinyfish MCPs.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
