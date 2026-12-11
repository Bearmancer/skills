# registry

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Source of truth for the search surfaces the skill can use.

## Key Files

| File            | Description                                                                                                                                                                                                     |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `registry.yaml` | Routing registry. A surface id is `<server>.<capability>`. Routes inside one capability are tried in this order: mcp, cli, post, then http or a local tool. MCP routes belong only to surfaces an agent answers |

## For AI Agents

- `../references/routing.md` is generated from this file by `rr gen-routing`. Change the registry, then regenerate.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
