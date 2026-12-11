# scripts

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Checks a generated wizard against the skill's bar, and smoke-tests the module by running a wizard end to end.

## Key Files

| File                | Description                                                                                                                                                                                   |
| ------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `verify-wizard.ps1` | Checks a wizard file: it parses, the analyzer is clean, it has no comments, the skeleton is intact, the step count matches, and goal checks exist                                             |
| `test-launch.ps1`   | Launches a generated secret-bearing wizard with `pwsh -File`, types a synthetic value at the hidden prompt, and asserts that the value reaches only the file sink; requires an elevated shell |

## For AI Agents

- Add a regex check to `verify-wizard.ps1` whenever `SKILL.md` adds a rule that a regex can catch.
- `test-launch.ps1` imports the module from the installed skill path, not from this folder. Refresh the installed copy before the smoke test.

## Dependencies

- PowerShell 7, `PSScriptAnalyzer`, and the Windows interfaces listed in `../CLAUDE.md`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
