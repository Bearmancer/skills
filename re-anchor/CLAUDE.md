# re-anchor

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Admin cleanup skill that works across every repository under `$DEV`. It consolidates scattered handoff documents into one per repository, checked against git, reconciles tracker documents with repository documents, migrates repositories to the drydock harness, prunes every branch and worktree so only `main` remains, then plans the remaining work for autopilot.

## Key Files

| File       | Description                                                           |
| ---------- | --------------------------------------------------------------------- |
| `SKILL.md` | Skill entry point: the phases, the trigger phrases, and the end state |

## Subdirectories

| Directory     | Purpose                                                                                                        |
| ------------- | -------------------------------------------------------------------------------------------------------------- |
| `evals/`      | Eval cases for the skill, each with a prompt and graders (see `evals/CLAUDE.md`)                               |
| `references/` | Briefs for spawned agents, the doc-audit and placement rules, and tracker tooling (see `references/CLAUDE.md`) |
| `scripts/`    | Python inventory and corpus helpers (see `scripts/CLAUDE.md`)                                                  |

## For AI Agents

- Spawned agents report progress in their final reply, not in messages. `references/briefs.md` states why.
- Each fact has exactly one home, decided by `references/placement.md`. A tracker document that mirrors a repository file is a duplicate.
- The skill runs on Haiku and Sonnet only, as its description states.

## Dependencies

- `git`, for the branch, worktree and handoff checks.
- The `$DEV` root folder that holds the repositories.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
