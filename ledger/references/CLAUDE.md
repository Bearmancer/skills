# references

**Parent context:** `../CLAUDE.md`

## Purpose

The record format and the gate rules for the ledger skill.

## Key Files

| File                 | Description                                                                                  |
| -------------------- | -------------------------------------------------------------------------------------------- |
| `record.md`          | Section layout and entry formats; points back to `SKILL.md` for placement and the write lock |
| `gates.md`           | The six gates, the new-evidence test, and the re-entry protocol                              |
| `lock-churn-spec.md` | Spec for fewer lock create/remove calls and own-lock release; no implementation yet          |

## For AI Agents

- Renumbering a gate or renaming a section means updating both files, because each cross-references the other.
- Placement and write-lock rules live only in `SKILL.md`. Edit them there.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
