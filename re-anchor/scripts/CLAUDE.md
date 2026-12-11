# scripts

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Two standalone Python scripts for the re-anchor audit. Each declares its own dependencies in a PEP 723 header and requires Python 3.13.

## Key Files

| File            | Description                                                                                                                                                                        |
| --------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `inventory.py`  | Builds an inventory of docs in git repositories: a `git` helper, `kind_of` for classifying a path, and `doc_entry`, which builds one entry per doc from the previous run's entries |
| `doc_corpus.py` | Scans a repository's docs for dated lines and history wording, with the same `DATED` and `HISTORY` patterns as the Fibery script; defines the hash helpers `fnv`, `imul` and `mix` |

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
