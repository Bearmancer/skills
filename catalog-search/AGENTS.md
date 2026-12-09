# catalog-search

**Parent context:** `../AGENTS.md`

## Purpose

Skill for finding works in commercial-release catalogs by style rather than tag, and for enriching and filtering performer rosters. It holds the method, per-source notes, two fetch/cross-check scripts and trigger evals.

## Key Files

| File       | Description                                                                                                                           |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| `SKILL.md` | Entry point: deanchor, layer resolution, rarest-clause search, match rule, crawl and style card, performer rules, fetching, reporting |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                         |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `references/` | `performer-filter.md` (fail-open elimination rule, attribute sources, roster pipeline, calibration) and `sources.md` (what each site exposes, slug forms, measured rate limits) |
| `scripts/`    | `fetch-resumable.mjs` (resumable FreeOnes/Babepedia fetch) and `cups.mjs` (cross-check the two into `cups.csv` and `cups-report.md`)                                            |
| `evals/`      | `evals.json` (three task prompts with assertions) and `trigger-queries.json` (queries with `should_trigger`)                                                                    |

## For AI Agents

- The two scripts share a file contract: the roster is an array of `{ name }`; `fetch-resumable.mjs` writes `<outdir>/<site>.json` rows with `name` and `ok`; `cups.mjs` throws if a row lacks either key. Change both scripts together.
- `cups.mjs` reads only `freeones.json` and `babepedia.json`. A new site is one new entry in the `SITES` map of `fetch-resumable.mjs`, and also needs a `cups.mjs` change before its data reaches the report.
- Keep one writer per output file: `fetch-resumable.mjs` merges into the existing file, and two sessions once wrote different shapes to one file.
- `evals.json` assertions restate `SKILL.md` and `references/performer-filter.md` (fail-open verdicts, concurrency 1, `/babe/<Slug>` URL form). Update them when those rules change. Their fixtures are not in this folder.
- `references/sources.md` and `references/performer-filter.md` record measured results from past runs; re-measure rather than edit the figures.

## Dependencies

- `bun` runs the scripts (usage lines in their headers); they use only `node:fs`, `node:path` and global `fetch`.
- `freeones.com` and `babepedia.com` pages, fetched over HTTP by `fetch-resumable.mjs`.
