# references

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

The rules behind each music metadata lookup: routing, bans, search-MCP playbook, extraction formats, tagging, and the failure ledger.

## Key Files

| File               | Description                                                                   |
| ------------------ | ----------------------------------------------------------------------------- |
| `routing.md`       | Source matrix and stop rule                                                   |
| `exclusions.md`    | Banned streaming and label domains                                            |
| `sites.md`         | Per-site traps and `toolbox audio lookup` recipes                             |
| `mcp-inventory.md` | MCP route tiers                                                               |
| `mcp-playbook.md`  | Driving Exa, Tavily and Firecrawl; the briefing template; the decision ladder |
| `failures.md`      | Seed ledger of dead routes, copied into every briefing                        |
| `extract.md`       | Tracker-extract JSON schema, artist classification, and cast sheet            |
| `tagging.md`       | Writing FLAC tags through Toolbox, and undo                                   |
| `dvd-tags-json.md` | The `tags.json` schema and research method for concert discs                  |

## For AI Agents

- Each rule has one home. The decision ladder lives in `mcp-playbook.md`, the banned domains in `exclusions.md`, and the route-tier rulings in `mcp-inventory.md`. Do not restate them elsewhere.
- `tagging.md` names the `audio-tagging` skill as the home of the tagging procedure. Add no steps there.
- Only the `DISCOGS_TOKEN` credential is allowed, for one call. Do not add another credential to any reference or script.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
