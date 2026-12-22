---
name: ps-wizard
description: "PowerShell wizard (.ps1) for steps only a human can take: an elevated install, a click, a typed secret, a go-ahead before an irreversible run. Offer it unasked in place of manual instructions. Needs the PC."
---

# PS-Wizard

A **wizard** is one PowerShell 7 script for a procedure that needs admin rights or a person. When a step is one that you cannot take yourself, hand over a wizard that takes the owner through it, not a list of instructions. A job that needs neither is a plain script.

A wizard runs from start to finish and stops only for what a person alone can give: a secret, a typed value, a hands-on step. Every other decision is settled with the owner before the run.

## Build one

1. **Scope it.** Read what the machine already has: installed programs, registry, environment, configs, scheduled tasks. Show the owner the stages in order, and for each value it captures, where it is stored and whether it is secret. Done when the owner has confirmed that list.
2. **Map each step a person takes:** the exact page, the exact action, where the result goes. Take it from the vendor's docs or the live page, and ask when neither shows it. Done when no step rests on a guess.
3. **Write it** from the [skeleton](#skeleton), with the [module's functions](#module) and the [rules](#rules-that-no-check-catches). Edit the existing wizard of a procedure instead of adding a second one. A repeatable setup lives in the repo it sets up, as `scripts\<name>-setup.ps1`; a one-off as `Desktop\ps-wizard\<name>\<name>.ps1`.
4. **Check it.** Fix every FAIL of `pwsh -NoProfile -File scripts/verify-wizard.ps1 -Path <wizard>`. It only reads the text, so also run each command that needs neither admin rights nor a person, on real-sized input, in a shell of its own. Done when every stage has run, or is on the list you give the owner of what has not.
5. **[Open it](#open-it-and-read-the-result)** and read its log.

## Skeleton

Keep this shape and fill in the steps, in dependency order:

```powershell
#Requires -Version 7.0
#Requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'
Import-Module (Get-Item (@('.agents\skills', '.claude\skills', '.claude\plugins\synced\*\bearmancer\skills', '.claude\plugins\cache\bearmancer\bearmancer\*\skills') | ForEach-Object { "$HOME\$_\ps-wizard\PsWizard.psm1" }) -ErrorAction Ignore | Sort-Object LastWriteTime | Select-Object -Last 1).FullName -Force

$code = 1
try {
    Start-WizardRun -Title '<procedure>' -Steps 3
    Assert-WizardPrerequisite -Path @('<a path the job needs>')
    Invoke-WizardStep 'Back up'
    Invoke-QuickBackup -Path @('<only what a step writes>')
    Invoke-WizardStep '<step>'
    Invoke-WizardStep 'Verify'
    Test-WizardGoal '<goal>' { (Get-ExistingValue -Key '<key>' -Sink Environment) -eq '<value>' }
    $code = Complete-WizardRun
}
catch { $code = Complete-WizardFailure $_ }
finally { Stop-WizardRun }
exit $code
```

The import takes the newest installed module, because a saved wizard outlives the plugin version it was written with.

## Module

List what `PsWizard.psm1` offers, then read `Get-Help <function> -Full` for each one you use:

```powershell
pwsh -NoProfile -Command "Import-Module '<this folder>\PsWizard.psm1'; Get-Command -Module PsWizard | Get-Help | Format-Table Name, Synopsis -Wrap"
```

A wizard that asks nothing, such as a long job that nobody watches, starts with `Start-WizardRun -Unattended`. It has to end by itself: give every program it runs a `-TimeoutSeconds` that fits.

## Rules that no check catches

- **Goal checks prove the wanted state**, not the absence of a bad one, which a failed query also shows.
- **Resolve a program to its full `.exe` path**, `(Get-Command <name>.exe).Source`. The bare name can find a `.ps1` shim first.
- **Register an install on the line after it**, so that a run that fails later can undo it.
- **Uninstall before you delete leftovers**, then run the same search again: uninstallers and package managers put folders back.
- **Delete exact paths from a list the wizard prints first.** A path that is missing now may be on an offline drive, so it is no reason to remove its `PATH` entry or shortcut.
- **Run a downloaded installer only after** `Get-AuthenticodeSignature` says `Valid` with the expected signer, or its SHA-256 matches one published somewhere else than the download.
- **Test secret handling with a made-up value of the same shape.** A backup of the place where a secret is stored holds the old secret: tell the owner to delete it once the new one works.
- **Ask for a restart only when** the install or removal reported that it needs one.
- **Reserve a port only while it is free.** On a port in use, `netsh int ipv4 add excludedportrange` exits 1 with "being used by another process".
- **To make a folder private**, set the folder alone, then reset what is in it. With `/T` on the first command, the files end up with an empty access list that nobody can read.

  ```powershell
  icacls <dir> /inheritance:r /grant:r "$($env:USERNAME):(OI)(CI)F" 'SYSTEM:(OI)(CI)F' 'Administrators:(OI)(CI)F' /remove:g <each other account it lists>
  icacls "<dir>\*" /reset /T
  ```

- **Appx cmdlets can fail** in PowerShell from the Microsoft Store. Try `Get-AppxPackage` in the shell that will run the wizard; where it fails, make the removal a `Wait-HumanAction` on `ms-settings:appsfeatures`.
- **Scheduled tasks:** read [windows-task-scheduler.md](references/windows-task-scheduler.md) first.

When a command fails or misquotes, use the `shell-gotchas` skill.

## Open it and read the result

From an elevated shell:

```powershell
pwsh -NoProfile -File scripts/open-wizard.ps1 <wizard>
```

It shows the window on the owner's desktop and exits 0 only once the window is visible there. A bare `Start-Process` opens it in the caller's session, and a background agent host runs in session 0, where nobody can see it.

Without an elevated shell, give the owner one command for an elevated terminal: `pwsh -NoProfile -ExecutionPolicy Bypass -File "<wizard>"`. A double-click opens a `.ps1` in an editor on most machines.

Each run has a folder of its own, `Desktop\ps-wizard\<name>\<time>\`. Read `wizard.log`, and `transcript.log` where the log stops early. No folder means that it ended before its first step, and the error is in the window. Done when the log says that all checks passed, or you have told the owner which one failed.

## Change this skill

- Run `scripts/selfcheck.ps1` from an elevated shell on a logged-on desktop after any change to the skeleton, the module or a script.
- A new rule that a wizard's text can show goes into `scripts/verify-wizard.ps1` instead of this file, with a case in the selfcheck that fails on it.
- Installed wizards keep using the installed module until the plugin is updated.
