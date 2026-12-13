# ledger

**Parent context:** `../CLAUDE.md`

## Purpose

An append-only event log (`LEDGER.md`) that stops blind retries, re-argued decisions and spec flip-flopping.

## Key Files

| File       | Description                                                                                               |
| ---------- | --------------------------------------------------------------------------------------------------------- |
| `SKILL.md` | Entry point: where the ledger lives, write lock, lock/cache/temp table, what to record, lifecycle, safety |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                                                                                      |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `references/` | `record.md`, `gates.md`, `lock-churn-spec.md` (see `references/CLAUDE.md`) |

## For AI Agents

- Placement and write-lock rules live only in `SKILL.md` (`references/record.md` points back); edit them there.
- `references/gates.md` and `references/record.md` cross-reference gates by number (for example Gate 5 and the spec change log): renumber or rename in both.
- The gates read the `record.md` section names (Established facts, Hypotheses, Attempts, Decisions, Spec change log, Resume point, Artifacts to revert); change them in both files.
- Never move EPIC content into the ledger (see `SKILL.md`).

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
