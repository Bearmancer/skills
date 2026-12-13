# audio-tagging

**Parent context:** `../CLAUDE.md`

## Purpose

Tagging classical FLAC folders with `toolbox audio` and finding MusicBrainz and Discogs release IDs.

## Key Files

| File       | Description                                                    |
| ---------- | -------------------------------------------------------------- |
| `SKILL.md` | Skill entry point: invariants, command order, checks, and undo |

## For AI Agents

- The invariants (toolbox derives every tag value, only `--write` writes, republish after a `.cs` edit) live in `SKILL.md` § Invariants.

## Dependencies

- The `toolbox` executable, published from the Toolbox repository and on PATH.
- `dotnet`, for the publish step.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
