# evals

**Parent context:** `../CLAUDE.md`

## Purpose

Trigger and task evaluations for the `catalog-search` skill.

## Key Files

| File                   | Description                                                          |
| ---------------------- | -------------------------------------------------------------------- |
| `evals.json`           | Four task prompts, each with an expected output and assertions       |
| `trigger-queries.json` | Queries with `should_trigger` set, for checking when the skill loads |

## For AI Agents

- The assertions restate `SKILL.md` and `references/performer-filter.md` (fail-open verdicts, concurrency 1, `/babe/<Slug>` URL form). Update them when those rules change.
- The fixtures these prompts read are not in this folder.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
