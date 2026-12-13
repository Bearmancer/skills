# ps-wizard

**Parent context:** `../CLAUDE.md`

## Purpose

The PsWizard PowerShell module that generated `.ps1` wizards import, plus scripts that check a wizard and smoke-test the module.

## Key Files

| File            | Description                                                                                                |
| --------------- | ---------------------------------------------------------------------------------------------------------- |
| `SKILL.md`      | Skill entry point: wizard skeleton, toolbox, authoring steps, run and diagnose guide                       |
| `PsWizard.psm1` | The module: run lifecycle, prompts, persisted values, backup, native-process and DISM helpers, goal checks |

## Subdirectories

| Directory     | Purpose                                                                                                                                                                                             |
| ------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `agents/` | `openai.yaml` agent listing (see `agents/CLAUDE.md`) |
| `references/` | `windows-task-scheduler.md` (see `references/CLAUDE.md`) |
| `scripts/` | `verify-wizard.ps1`, `test-launch.ps1` (see `scripts/CLAUDE.md`) |

## For AI Agents

- Add every new module function to the `Export-ModuleMember` list at the end of `PsWizard.psm1`; unlisted functions are private. Keep its `.SYNOPSIS` help: `SKILL.md` sends readers to `Get-Help`, not the source.
- `Write-WizardLog` must never throw: `Complete-WizardFailure` logs through it, and a logging error would hide the real one.
- Never log or print a secret value; `Read-SecretValue` and `Write-PersistedValue` record names only. `test-launch.ps1` fails when the value reaches `wizard.log`, `transcript.log` or PSReadLine history.
- `test-launch.ps1` and its generated wizard import the module from the installed `$HOME\.agents\skills\ps-wizard` path, not from this folder. Refresh the installed copy first, or the smoke test runs old code.
- `verify-wizard.ps1` encodes the wizard rules as regex checks (the `$patterns` table and the named checks). When `SKILL.md` adds a regex-catchable rule, add the check there too. It fails any wizard comment, so wizards stay comment-free; the module keeps its help blocks.
- The module uses tab indentation.

## Dependencies

- PowerShell 7 (`#Requires -Version 7.0`).
- `PSScriptAnalyzer`, used by `verify-wizard.ps1`.
- `dism.exe` and `reg.exe`, called by the module's feature and backup helpers.
- `WScript.Shell` COM object (`SendKeys`) and `user32.dll` (`ShowWindow`, `SetForegroundWindow`), used by `test-launch.ps1`; `AppActivate` fails for elevated consoles.
- `PSReadLine` history option, read by `test-launch.ps1`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
