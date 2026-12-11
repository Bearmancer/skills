# agents

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Prompts for the subagents that the skill-creator workflow spawns.

## Key Files

| File            | Description                                                                                      |
| --------------- | ------------------------------------------------------------------------------------------------ |
| `grader.md`     | Grader: evaluates expectations against an execution transcript and its outputs                   |
| `comparator.md` | Blind comparator: compares two outputs without knowing which produced which                      |
| `analyzer.md`   | Post-hoc analyzer, and the "Analyzing Benchmark Results" prompt that `SKILL.md` names by heading |

## For AI Agents

- Keep the `grading.json` expectation fields `text`, `passed` and `evidence` identical across `grader.md`, `../references/schemas.md` and `../eval-viewer/viewer.html`.
- Do not rename the "Analyzing Benchmark Results" heading in `analyzer.md`. `SKILL.md` points to it by that heading.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
