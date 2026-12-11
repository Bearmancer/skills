# references

**Parent context:** `../CLAUDE.md`

## Purpose

Read-on-demand notes for the `catalog-search` skill: the performer filter rule, per-site facts, and the retrieval playbook.

## Key Files

| File                  | Description                                                                                                                       |
| --------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `performer-filter.md` | Fail-open elimination rule for works by performer, with attribute sources and the roster pipeline                                 |
| `sources.md`          | What each site exposes, its slug forms, its tag ids, and its measured rate limits                                                 |
| `playbook.md`         | Source stack by question type, tag combination, performer facts, splits, dated session numbers, and session gotchas               |
| `quality-ranking.md`  | Quality signals for 1970s titles with measured coverage, the prototype score, held-out check                                      |
| `javbus-genres.tsv`   | Complete JAVBus genre registry: id, section and label in Japanese and zh-TW (492 rows, 2026-12-12); grep it, do not read it whole |

## For AI Agents

- The figures in these files are measurements from past runs. Re-measure before you rely on one, and do not edit a figure in place without a new measurement.
- Each fact lives in one file beside its measurement date. The parent `CLAUDE.md` states which file holds which kind of fact.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
