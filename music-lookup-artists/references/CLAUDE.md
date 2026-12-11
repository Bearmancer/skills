# references

**Parent context:** `../CLAUDE.md`

## Purpose

The rules behind each music metadata lookup: routing, bans, search-MCP playbook, extraction formats, tagging, and the failure ledger.

## Key Files

| File               | Description                                                                             |
| ------------------ | --------------------------------------------------------------------------------------- |
| `routing.md`       | Source matrix and stop rule                                                             |
| `exclusions.md`    | Banned streaming and label domains                                                      |
| `sites.md`         | Per-site traps and `toolbox audio lookup` recipes                                       |
| `mcp-playbook.md`  | Owner route order and tally gate, music-site MCP notes, decision ladder, music briefing |
| `failures.md`      | Seed ledger of dead routes, copied into every briefing                                  |
| `extract.md`       | Tracker-extract JSON schema, artist classification, and cast sheet                      |
| `tagging.md`       | Writing FLAC tags through Toolbox, and undo                                             |
| `dvd-tags-json.md` | The `tags.json` schema and research method for concert discs                            |

## For AI Agents

- Each rule has one home. The decision ladder and owner route order live in `mcp-playbook.md`, the banned domains in `exclusions.md`. Generic MCP routing is in the `web-mcp-routing` skill. Do not restate any of them elsewhere.
- `tagging.md` names the `audio-tagging` skill as the home of the tagging procedure. Add no steps there.
- Only the `DISCOGS_TOKEN` credential is allowed, for one call. Do not add another credential to any reference or script.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
