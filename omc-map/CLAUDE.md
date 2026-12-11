# omc-map

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Skill that routes a task to every oh-my-claudecode skill it needs and runs them one at a time in delivery order. It decides which skills run and in what order; each routed skill decides how it runs.

## Key Files

| File       | Description                                                              |
| ---------- | ------------------------------------------------------------------------ |
| `SKILL.md` | Skill entry point: routing rules for look-alike skills and the run order |

## For AI Agents

- Use this skill instead of the native map, which picks one skill per row and never chains.
- The look-alike pairs it resolves (plan vs ralplan vs sdd, review vs interrogate vs verify, debug vs trace vs why, execute vs ralph vs autopilot vs launch) are decided in `SKILL.md`. Change them there only.

## Dependencies

- The `oh-my-claudecode:` skills it names. Their own folders are outside this repository.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
