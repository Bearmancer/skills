# catalog-search

**Parent context:** `../CLAUDE.md`

## Purpose

Finding works in commercial-release catalogs by style rather than tag, and enriching and filtering performer rosters: method, per-source notes, two fetch and cross-check scripts, trigger evals.

## Key Files

| File       | Description                                                                                                                                                                               |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `SKILL.md` | Entry point: method (deanchor, layer resolution, rarest-clause search, match rule, crawl and style card), tag intersection, performer facts, splits, source pointers, fetching, reporting |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `references/` | Read-on-demand notes (see `references/CLAUDE.md`) |
| `scripts/` | Fetch and cross-check scripts (see `scripts/CLAUDE.md`) |
| `evals/` | Task and trigger evals (see `evals/CLAUDE.md`) |

## For AI Agents

- Script file contract, one-writer rule and new-site steps: `scripts/CLAUDE.md`. Eval upkeep: `evals/CLAUDE.md`.
- `references/sources.md`, `references/playbook.md`, `references/performer-filter.md` and `references/javbus-genres.tsv` record measured results: re-measure rather than edit figures by hand. Each fact lives in one file beside its measurement: method in `SKILL.md`, per-site routes, walls and figures in `sources.md`, session numbers and gotchas in `playbook.md`.

## Dependencies

- `bun` runs the scripts (usage lines in their headers); they use only `node:fs`, `node:path` and global `fetch`.
- `freeones.com` and `babepedia.com` pages, fetched over HTTP by `fetch-resumable.mjs`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
