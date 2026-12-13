# scripts

**Parent context:** `../CLAUDE.md`

## Purpose

Two Bun scripts: fetch performer pages from FreeOnes and Babepedia, and cross-check their cup-size and real-or-fake values.

## Key Files

| File                  | Description                                                                                                                                                                                                                                                       |
| --------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `fetch-resumable.mjs` | Resumable fetch for one site (`freeones` or `babepedia`); reads a roster of `{ name }`, merges rows into `<outdir>/<site>.json`, and keeps only `ok` rows so a rerun fetches what is missing. Configured by the `CONC`, `DELAY` and `LIMIT` environment variables |
| `cups.mjs`            | Cross-checks the two site files into `cups.csv` and `cups-report.md`; each field gets the status `agree`, `single`, `conflict` or `unknown`                                                                                                                       |

## For AI Agents

- Shared file contract; change both scripts together: the roster is an array of `{ name }`; `fetch-resumable.mjs` writes `<outdir>/<site>.json` rows with `name` and `ok`; `cups.mjs` throws if a row lacks either key.
- One writer per output file. Why: `fetch-resumable.mjs` merges into the existing file, and two sessions once wrote different shapes to one file.
- `cups.mjs` reads only `freeones.json` and `babepedia.json`. A new site needs an entry in the `SITES` map of `fetch-resumable.mjs` and a `cups.mjs` change before its data reaches the report.

## Dependencies

- `bun` runs both (usage lines in their headers); they use only `node:fs`, `node:path` and global `fetch`, against `freeones.com` and `babepedia.com`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
