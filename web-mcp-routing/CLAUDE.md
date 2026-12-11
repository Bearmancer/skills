# web-mcp-routing

**Parent context:** `../CLAUDE.md`

## Purpose

Generic routing for the web-data MCP servers (Firecrawl, TinyFish, Tavily, Exa, ZenRows, Bright Data, Apify, ScrapeGraph): which tool for which job, the escalation ladder, the failure ledger and briefing, per-server limits, cost and gotchas, and anti-patterns. It holds no site facts. A domain skill owns its sites and its own route order.

## Key Files

| File       | Description                                                                                                          |
| ---------- | -------------------------------------------------------------------------------------------------------------------- |
| `SKILL.md` | Entry point: precedence, procedure, ladder, worked chains, anti-patterns, delegation pointer, file index, provenance |

## Subdirectories

| Directory     | Purpose                                                                                       |
| ------------- | --------------------------------------------------------------------------------------------- |
| `references/` | Goal table, failure ledger and briefing, and one card per server (see `references/CLAUDE.md`) |

## For AI Agents

- Each rule has one home here. Per-site facts, measured dead routes, banned domains and owner route orders live in the domain skill that owns the site (`music-lookup-artists`, `catalog-search`), never in this folder. Those skills reach this one by name.
- The cards are distilled from `~/.agents/references/mcp/` (server pages dated 2026-12-11). Regenerate a card from that set and the live tool list; do not patch a figure by hand. Re-check tool names against the live list first: ScrapeGraph already differs by host.
- `research-rigorously` keeps its own surface registry, fetch ladder and generated routing table (key pools, round paradigms, failure classes). That order is the pipeline's own and wins inside a run; this skill holds the per-server mechanics it points to.
- Keep the goal table and the ladder in `SKILL.md` in step: a tool moved on one moves on the other.

## Dependencies

- None at run time. Source of the cards: `~/.agents/references/mcp/` (registry, server indexes), which may be absent on another host.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
