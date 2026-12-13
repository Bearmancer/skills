# references

**Parent context:** `../CLAUDE.md`

## Purpose

Spawned-agent briefs, the doc-audit procedure, the placement rule, tuning data.

## Key Files

| File            | Description                                                                                                    |
| --------------- | -------------------------------------------------------------------------------------------------------------- |
| `briefs.md`     | Briefs for the agents the procedure spawns; each asks for progress in the agent's final reply, not in messages |
| `doc-audit.md`  | Read-only audit of one repository's docs and its linked tracker docs, one repository per round                 |
| `doc-audit.tsv` | Tab-separated companion table for `doc-audit.md`                                                               |
| `placement.md`  | Each fact has exactly one home; a tracker doc that mirrors a repository file is a duplicate                    |
| `tuning.tsv`    | Tab-separated table with the columns `budget`, `chars`, `matched` and `claims`                                 |

## Subdirectories

| Directory   | Purpose                                    |
| ----------- | ------------------------------------------ |
| `trackers/` | Tracker tooling (see `trackers/CLAUDE.md`) |

## For AI Agents

- Read `placement.md` before moving or deleting a doc: it decides which copy survives.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
