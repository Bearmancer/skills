# ledger

**Parent context:** `../CLAUDE.md`

## Purpose

Holds the ledger skill: an append-only event log (`LEDGER.md`) that stops blind retries, re-argued decisions and spec flip-flopping. `SKILL.md` covers placement, the write lock and the lifecycle; the references define the record format and the gate rules.

## Key Files

| File       | Description                                                                                               |
| ---------- | --------------------------------------------------------------------------------------------------------- |
| `SKILL.md` | Entry point: where the ledger lives, write lock, lock/cache/temp table, what to record, lifecycle, safety |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                                                                                      |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `references/` | `record.md` (section layout and entry formats), `gates.md` (the six gates, new-evidence test, re-entry protocol) and `lock-churn-spec.md` (spec for fewer lock create/remove calls and own-lock release; no implementation yet) (see `references/CLAUDE.md`) |

## For AI Agents

- Placement and write-lock rules live only in `SKILL.md`; `references/record.md` points back to them. Edit them there, not in the references, so one meaning keeps one home.
- `references/gates.md` and `references/record.md` cross-reference gates by number (for example Gate 5 and the spec change log). Renumbering or renaming a gate or section means updating both files.
- The section names in the `record.md` layout (Established facts, Hypotheses, Attempts, Decisions, Spec change log, Resume point, Artifacts to revert) are the names the gates read. Change them in both files together.
- `SKILL.md` says to link each ledger section from its EPIC item and to promote lasting facts into the EPIC's Current truths. Do not move EPIC content into the ledger: the split keeps plans short and logs honest.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
