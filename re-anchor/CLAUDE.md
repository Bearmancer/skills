# re-anchor

**Parent context:** `../CLAUDE.md`

## Purpose

Admin cleanup across every repository under `$DEV`: one git-checked handoff per repository, tracker docs reconciled with repo docs, drydock migration, every branch and worktree pruned to `master`, remaining work planned for autopilot.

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

- Spawned agents report progress in their final reply, not in messages (`references/briefs.md` says why).
- `references/placement.md` gives each fact one home; a tracker document mirroring a repository file is a duplicate.
- Haiku and Sonnet only.

## Dependencies

- `git`, for the branch, worktree and handoff checks.
- The `$DEV` root folder that holds the repositories.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
