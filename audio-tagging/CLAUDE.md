# audio-tagging

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Skill for tagging classical FLAC folders with the `toolbox audio` command, and for finding MusicBrainz and Discogs release IDs. The skill adds the order of steps and the checks; each step is one `toolbox` command.

## Key Files

| File       | Description                                                    |
| ---------- | -------------------------------------------------------------- |
| `SKILL.md` | Skill entry point: invariants, command order, checks, and undo |

## For AI Agents

- Every tag value comes from toolbox code. Do not edit a tag by hand, guess a disc layout, or fix a value that toolbox wrote.
- Only `toolbox audio tag <folder> <release> --write` writes tags. `probe`, `verify`, `lookup`, `search` and `tag` without `--write` write nothing.
- After any edit to a Toolbox `.cs` file, run `dotnet publish src/App -c Release` first. Otherwise the old executable runs without any error.

## Dependencies

- The `toolbox` executable, published from the Toolbox repository and on PATH.
- `dotnet`, for the publish step.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
