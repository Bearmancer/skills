# registry

**Parent context:** `../CLAUDE.md`

## Purpose

Source of truth for the search surfaces the skill can use.

## Key Files

| File            | Description                                                                                                                                                                                                     |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `registry.yaml` | Routing registry. A surface id is `<server>.<capability>`. Routes inside one capability are tried in this order: mcp, cli, post, then http or a local tool. MCP routes belong only to surfaces an agent answers |

## For AI Agents

- Key pools, env vars, resets and error signatures are not here: they live in `web-mcp-routing/rotation/pools.json` (ADR 0051). A keyed server keeps only `pool`, `keyed`, `auth` and `key: {header, prefix, base_url}`.
- `../references/routing.md` is generated from this file by `rr gen-routing`. Change the registry, then regenerate.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
