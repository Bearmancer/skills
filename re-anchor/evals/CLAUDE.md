# evals

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Eval cases for the re-anchor skill, each run against a fixture repository.

## Key Files

| File              | Description                                                                                                     |
| ----------------- | --------------------------------------------------------------------------------------------------------------- |
| `make-fixture.sh` | Builds the fixture root: bare `origin`, `Dev`, `Desktop`, and an OMC state folder, with git repositories inside |

## Subdirectories

| Directory                | Purpose                                                                                                |
| ------------------------ | ------------------------------------------------------------------------------------------------------ |
| `branch-prune/`          | Case that prunes merged and stale branches (see `branch-prune/CLAUDE.md`)                              |
| `docs-drydock/`          | Case that migrates documentation to the drydock layout (see `docs-drydock/CLAUDE.md`)                  |
| `handoff-consolidation/` | Case that consolidates handoff documents to one per repository (see `handoff-consolidation/CLAUDE.md`) |

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
