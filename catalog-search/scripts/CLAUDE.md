# scripts

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Two Bun scripts that fetch performer pages from FreeOnes and Babepedia and cross-check their cup-size and real-or-fake values.

## Key Files

| File                  | Description                                                                                                                                                                                                                                                       |
| --------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `fetch-resumable.mjs` | Resumable fetch for one site (`freeones` or `babepedia`); reads a roster of `{ name }`, merges rows into `<outdir>/<site>.json`, and keeps only `ok` rows so a rerun fetches what is missing. Configured by the `CONC`, `DELAY` and `LIMIT` environment variables |
| `cups.mjs`            | Cross-checks the two site files into `cups.csv` and `cups-report.md`; each field gets the status `agree`, `single`, `conflict` or `unknown`                                                                                                                       |

## For AI Agents

- The scripts share a file contract. Change both together: rows carry `name` and `ok`, and `cups.mjs` throws when either key is missing.
- Keep one writer per output file. `fetch-resumable.mjs` merges into an existing file, so two sessions writing one file produce mixed shapes.
- A new site needs an entry in the `SITES` map of `fetch-resumable.mjs` and a change in `cups.mjs` before its data reaches the report.

## Dependencies

- `bun`, which runs both scripts. They use only `node:fs`, `node:path` and the global `fetch`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
