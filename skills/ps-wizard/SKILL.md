---
name: ps-wizard
description: "PowerShell wizard (.ps1) for steps only a human can take: an elevated install, a click, a typed secret, a go-ahead before an irreversible run. Offer it unasked in place of manual instructions. Needs the PC."
---

# PS-Wizard

A **wizard** is one PowerShell 7 script for a procedure that needs admin rights or a person. When a step is one that you cannot take yourself, hand over a wizard that takes the owner through it, not a list of instructions. A job that needs neither is a plain script: the smallest one that does it, linted and run on real-sized input.

A wizard runs from start to finish and stops only for what a person alone can give: a secret, a typed value, a hands-on step, the go-ahead for something that cannot be undone. It has no pauses for pacing, and every other decision is settled with the owner before the run, with the question tool.

## Build one

1. **Scope it.** Read what the machine already has: installed programs, registry, environment, configs, scheduled tasks, and any folder that a tool keeps private. Show the owner the stages in order, and for each value it captures, where it is stored and whether it is secret. Done when the owner has confirmed that list.
2. **Map each step a person takes:** the exact page, the exact action, where the result goes. Take it from the vendor's docs or the live page, and ask when neither shows it. Done when no step rests on a guess.
3. **Write it** from the [skeleton](#skeleton), with the [module's functions](#module) and the [rules](#rules-that-no-check-catches). Edit the existing wizard of a procedure instead of adding a second one. A repeatable setup lives in the repo it sets up, as `scripts\<name>-setup.ps1`; a one-off as `Desktop\ps-wizard\<name>\<name>.ps1`.
4. **Check it.** Fix every FAIL of `pwsh -NoProfile -File scripts/verify-wizard.ps1 -Path <wizard>`. It only reads the text, so also run what you safely can in a shell of its own: a command that changes nothing on the real, full-sized input, one that writes on a copy. Done when each stage has run that way, or is on the list you give the owner of what has not. Then run `pwsh -NoProfile -File scripts/selfcheck.ps1 -Installed` from an elevated shell: it proves the module that the wizard will import on this PC, with a made-up secret typed into a real window.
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

List what `PsWizard.psm1` offers, then read `Get-Help <function> -Full` for each one you use. Neither needs the module's code in your context.

```powershell
pwsh -NoProfile -Command "Import-Module '<this folder>\PsWizard.psm1'; Get-Command -Module PsWizard | Get-Help | Format-Table Name, Synopsis -Wrap"
```

`Start-WizardRun` logs a full record of the environment. Any other script, such as a detached worker, gets the same lines from `Get-WizardEnvironmentRecord` for a log of its own.

A long job, or one that nobody watches after the UAC prompt, starts with `Start-WizardRun -Unattended`: it holds no window open at the end, may run in session 0, and must ask nothing. It has to end by itself. Give every program it runs a `-TimeoutSeconds` that fits, and a job that can stall a limit on the time without progress: past it, stop the whole process tree and exit with 124.

## Rules that no check catches

- **Before the first step that cannot be undone**, print exactly what it will change and stop: `Wait-HumanAction '<what happens next>' -Prompt 'Press ENTER to go ahead, or close this window to cancel'`.
- **Resolve a program to its full path**, `(Get-Command <name>.exe).Source`, or its `.cmd` where it has no `.exe`. The bare name can find a `.ps1` shim first. Make that exact call once in a shell of its own before you deliver, since the verifier never starts anything, and have the wizard test the `ExitCode` that comes back.
- **Register an install only when** the program was absent before the run and the install ended well. A rollback uninstalls what is registered.
- **Read a config before you write it**, and take from it whatever the machine already declares, such as a source or a path, instead of writing your own into the wizard.
- **A wizard that closes an app, or rewrites or deletes its config,** must not run under that app: name it in `Assert-WizardPrerequisite -NotUnder`.
- **Uninstall before you delete leftovers**, then run the same search again: uninstallers and package managers put folders back.
- **Delete exact paths from a list the wizard prints first.** A path that is missing now may be on an offline drive, so it is no reason to remove its `PATH` entry or shortcut.
- **Run a downloaded installer only after** `Get-AuthenticodeSignature` says `Valid` with the expected signer, or its SHA-256 matches one published somewhere else than the download.
- **Test secret handling with a made-up value of the same shape.** A backup of the place where a secret is stored holds the old secret: tell the owner to delete it once the new one works.
- **Ask for a restart only when** the install or removal reported that it needs one.
- **Change `PATH` in the User's own list**, read without expanding it: `(Get-Item HKCU:\Environment).GetValue('Path', '', 'DoNotExpandEnvironmentNames')`. Write it back with `Set-ItemProperty HKCU:\Environment Path <new list> -Type ExpandString`; programs see it after the next sign-in. `Get-ExistingValue` can return the Machine list instead, and writing that back copies it into the User's.
- **Reserve a port only while it is free.** On a port in use, `netsh int ipv4 add excludedportrange` exits 1 with "being used by another process". Look first: `Get-NetTCPConnection -LocalPort <port>`.
- **A tool that says its folder is not private** found another account in the folder's access list; the Bailian CLI's `~/.bailian` and `~/.bailian/oauth` are one example, where `MuseSandboxUsers` or an account that no longer exists is enough. Read the error, look with `icacls <dir>`, and change that folder only: give it a new list, then reset what is in it. `icacls` refuses the whole change when a listed account no longer exists, and with `/grant ...(OI)(CI)F /T` it leaves the files with an empty list that nobody can read.

  ```powershell
  $acl = [Security.AccessControl.DirectorySecurity]::new()
  $acl.SetAccessRuleProtection($true, $false)
  foreach ($sid in [Security.Principal.WindowsIdentity]::GetCurrent().User.Value, 'S-1-5-18', 'S-1-5-32-544') {
      $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new([Security.Principal.SecurityIdentifier]$sid, 'FullControl', 'ContainerInherit, ObjectInherit', 'None', 'Allow'))
  }
  Set-Acl -LiteralPath <dir> -AclObject $acl
  icacls "<dir>\*" /reset /T
  ```

  That leaves you, SYSTEM and Administrators.

- **Removing an Appx app of one user is a step for the owner:** `Wait-HumanAction` with `-Url ms-settings:appsfeatures`. Check it by the app's file or uninstall entry, not `Get-AppxPackage`, which some packaged versions of PowerShell cannot run.
- **Scheduled tasks:** read [windows-task-scheduler.md](references/windows-task-scheduler.md) first.

When a command fails or misquotes, use the `shell-gotchas` skill.

## Open it and read the result

From an elevated shell:

```powershell
pwsh -NoProfile -File scripts/open-wizard.ps1 <wizard>
```

It shows the window on the owner's desktop and exits 0 only once the window is visible there. A bare `Start-Process` opens it in the caller's session, and a background agent host runs in session 0, where nobody can see it. `Start-WizardRun` refuses session 0 for that reason, unless the run is `-Unattended`.

Without an elevated shell, give the owner one command for an elevated terminal: `pwsh -NoProfile -ExecutionPolicy Bypass -File "<wizard>"`. Where the owner wants to double-click, ship a launcher that starts that command elevated (`Start-Process pwsh -Verb RunAs`): a double-click on the `.ps1` itself opens an editor unless `HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.ps1\UserChoice` names PowerShell.

Each run has a folder of its own, `Desktop\ps-wizard\<name>\<time>\`, with `wizard.log`, `transcript.log`, `backup\` and `output\`. Read `wizard.log`, and the transcript where the log stops early. No folder means that it ended before its first step: `open-wizard.ps1` prints the last lines of its window. Done when the log says that all checks passed, or you have told the owner which one failed.

| Symptom                                               | Cause                                                                                                                          |
| ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| A prompt was answered in the second it appeared       | An ENTER typed earlier. The module discards those: report it as a bug.                                                         |
| Output froze until Esc                                | A click started a QuickEdit selection. The module turns that off: report it as a bug.                                          |
| `Class not registered` from a DISM cmdlet             | The packaged PowerShell, whose `$PSHOME` is under `WindowsApps`. Use `Get-OptionalFeatureState` and `Disable-OptionalFeature`. |
| Folders that were removed are back                    | An uninstaller put them there. Search again after it.                                                                          |
| `... is not a valid application for this OS platform` | The path is not a program. Find the `.exe`.                                                                                    |

## Change this skill

- Run `scripts/selfcheck.ps1` from an elevated shell on a logged-on desktop after any change to the skeleton, the module or a script.
- A new module function goes on the `Export-ModuleMember` list at the end of the file and has a `.SYNOPSIS`; one that is not listed is private, and nothing says so. A wizard has no comments, while the module keeps its help.
- `Write-WizardLog` must never throw, because the failure handler reports through it.
- No secret's value is ever logged or printed.
- A new rule that a wizard's text can show goes into `scripts/verify-wizard.ps1` instead of this file, with a case in the selfcheck that fails on it.
