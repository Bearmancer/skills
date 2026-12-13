# web-mcp-routing

**Parent context:** `../CLAUDE.md`

## Purpose

Generic routing for the web-data MCP servers (Firecrawl, TinyFish, Tavily, Exa, ZenRows, Bright Data, Apify, ScrapeGraph): which tool for which job, the escalation ladder, the failure ledger and briefing, per-server limits, cost and gotchas, and anti-patterns. It also owns key rotation for those servers (`rotate.py`). It holds no site facts. A domain skill owns its sites and its own route order.

## Key Files

| File        | Description                                                                                                                        |
| ----------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| `SKILL.md`  | Entry point: precedence, procedure, ladder, worked chains, anti-patterns, key rotation, delegation pointer, file index, provenance |
| `rotate.py` | The key-rotation command (`rotate.py --help`); stdlib only; puts its own folder on `sys.path`, so `python -I rotate.py` works      |

## Subdirectories

| Directory     | Purpose                                                                                                                          |
| ------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `references/` | Goal table, failure ledger and briefing, and one card per server, plus `rotation.md` (see `references/CLAUDE.md`)                |
| `rotation/`   | The package behind `rotate.py`: core, usage reads, pool data, fixtures, selfcheck, `e2e/` dev harness (see `rotation/CLAUDE.md`) |
| `hooks/`      | Claude Code hook, OpenCode plugin and host gate, installed by `rotate.py install` (see `hooks/CLAUDE.md`)                        |

## For AI Agents

- Per-site facts, measured dead routes, banned domains and owner route orders live in the domain skill that owns the site (`music-lookup-artists`, `catalog-search`), never here; those skills reach this one by name.
- The cards are distilled from `~/.agents/references/mcp/` (server pages dated 2026-12-11). Regenerate a card from that set and the live tool list; do not patch a figure by hand. Re-check tool names against the live list first: ScrapeGraph already differs by host.
- `research-rigorously` keeps its own surface registry, fetch ladder and generated routing table (round paradigms, failure-class actions). Pools, env vars, resets and vendor error signatures live here (`rotation/pools.json`); it reaches them through `rotate.py` over a JSON contract, never an import or a relative path. That order is the pipeline's own and wins inside a run; this skill holds the per-server mechanics it points to.
- Keep the goal table and the ladder in `SKILL.md` in step: a tool moved on one moves on the other.
- Run the full check bar, never a subset: `uv run web-mcp-routing/rotate.py selfcheck`, plus the hook checks in `hooks/CLAUDE.md`. CI (`.github/workflows/web-mcp-routing-selfcheck.yml`) runs all on ubuntu and windows.
- Invariant: every keyed MCP server launches through `rotate.py`, either directly (stdio) or through the shared broker; `hooks/mcp_gate.py` enforces it.
- Never print, log or paste a key value. A test uses temp fixtures and a `ROTATE_PROFILE` file store, never the real registry or `~/.rigor/keystate.json`. A check that touches the environment or a temp folder cleans it up on failure too.

## Dependencies

- Stdlib Python 3.13 for `rotate.py` (run with `uv run`); `node` for the client hooks in `hooks/`. Rotation reads `~/.secrets/*.env` and the User-scope environment variable of each pool; it is the only reader of those files.
- Source of the cards: `~/.agents/references/mcp/` (registry, server indexes), which may be absent on another host.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
