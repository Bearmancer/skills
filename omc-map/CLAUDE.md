# omc-map

**Parent context:** `../CLAUDE.md`

## Purpose

Routes a task to every oh-my-claudecode skill it needs and runs them one at a time in delivery order.

## Key Files

| File       | Description                                                              |
| ---------- | ------------------------------------------------------------------------ |
| `SKILL.md` | Skill entry point: routing rules for look-alike skills and the run order |

## For AI Agents

- The look-alike pairs (plan vs ralplan vs sdd, review vs interrogate vs verify, debug vs trace vs why, execute vs ralph vs autopilot vs launch) are decided only in `SKILL.md`.

## Dependencies

- The `oh-my-claudecode:` skills it names, outside this repository.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
