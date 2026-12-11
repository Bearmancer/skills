# catalog-search

**Parent context:** `../CLAUDE.md`

## Purpose

Skill for finding works in commercial-release catalogs by style rather than tag, and for enriching and filtering performer rosters. It holds the method, per-source notes, two fetch and cross-check scripts, and trigger evals.

## Key Files

| File       | Description                                                                                                                                                                               |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `SKILL.md` | Entry point: method (deanchor, layer resolution, rarest-clause search, match rule, crawl and style card), tag intersection, performer facts, splits, source pointers, fetching, reporting |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `references/` | `performer-filter.md` (fail-open elimination rule, attribute sources, roster pipeline, calibration), `sources.md` (what each site exposes, slug forms, tag ids, measured rate limits), `playbook.md` (source stack by question type, clause baselines, session gotchas, worked examples), `quality-ranking.md` (1970s quality signals, prototype score, held-out check) and `javbus-genres.tsv` (complete JAVBus genre registry) (see `references/CLAUDE.md`) |
| `scripts/`    | `fetch-resumable.mjs` (resumable FreeOnes and Babepedia fetch) and `cups.mjs` (cross-check the two into `cups.csv` and `cups-report.md`) (see `scripts/CLAUDE.md`)                                                                                                                                                                                                                                                                                            |
| `evals/`      | `evals.json` (four task prompts with assertions) and `trigger-queries.json` (queries with `should_trigger`) (see `evals/CLAUDE.md`)                                                                                                                                                                                                                                                                                                                           |

## For AI Agents

- The two scripts share a file contract: the roster is an array of `{ name }`; `fetch-resumable.mjs` writes `<outdir>/<site>.json` rows with `name` and `ok`; `cups.mjs` throws if a row lacks either key. Change both scripts together.
- `cups.mjs` reads only `freeones.json` and `babepedia.json`. A new site is one new entry in the `SITES` map of `fetch-resumable.mjs`, and also needs a `cups.mjs` change before its data reaches the report.
- Keep one writer per output file. `fetch-resumable.mjs` merges into the existing file, and two sessions once wrote different shapes to one file.
- `evals.json` assertions restate `SKILL.md` and `references/performer-filter.md` (fail-open verdicts, concurrency 1, `/babe/<Slug>` URL form). Update them when those rules change. Their fixtures are not in this folder.
- `references/sources.md`, `references/playbook.md`, `references/performer-filter.md` and `references/javbus-genres.tsv` record measured results from past runs. Re-measure rather than edit the figures by hand. Each fact lives in exactly one file, alongside its measurement: method in `SKILL.md`, per-site routes, walls and figures in `sources.md`, session numbers and gotchas in `playbook.md`.

## Dependencies

- `bun` runs the scripts (usage lines in their headers); they use only `node:fs`, `node:path` and global `fetch`.
- `freeones.com` and `babepedia.com` pages, fetched over HTTP by `fetch-resumable.mjs`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
