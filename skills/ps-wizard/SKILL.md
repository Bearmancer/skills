---
name: ps-wizard
description: "PowerShell wizard (.ps1) for steps only a human can take: an elevated install, a click, a typed secret, a go-ahead before an irreversible run. Offer it unasked in place of manual instructions. Needs the PC."
---

# PS-Wizard

A wizard is one `.ps1` under pwsh 7 for a procedure needing admin rights or a human action. A job with neither is a plain script: the smallest `.ps1`, run on real-sized input, linted. Shell commands failing or quoting wrong: see `shell-gotchas` first.

Deliver it unasked: any step you cannot do yourself (elevation, a human click or physical action, a human go-ahead before an irreversible live run) becomes a wizard, never a list of manual instructions in chat.

Wizards run start to finish with no pacing pauses, whoever starts them. The only stops are human-only input: a secret, a typed value, or a hands-on step; an interactive run also ends with one ENTER to close the window (`Stop-WizardRun`; skipped when input or output is redirected, as in agent launches). Settle decisions before the run via the question tool, never mid-run.

A long or detached run (a lane launcher, a job nobody watches after UAC) starts with `Start-WizardRun -Unattended`: `Stop-WizardRun` then skips the closing ENTER hold, so no key press follows the UAC prompt. Such a wizard must also end itself when the job stalls (a stall limit with a process-tree kill, exit code 124), never wait on a hung child.

Logging is maximal by default. `Start-WizardRun` writes an environment record to `wizard.log` and the transcript: `$PSVersionTable`, OS build, user and elevation, PID and parent chain, cwd, execution policies, cultures, console encodings, loaded modules, PATH one entry per line, every environment variable (value `***` when the name matches KEY, TOKEN, SECRET, PASSWORD, PASS, CREDENTIAL, AUTH or COOKIE), and fixed-drive free space. `Get-WizardEnvironmentRecord` returns the same lines for any other script (a detached worker writes them to its own `env.log`); do not copy it.

## Skeleton

Every wizard is exactly this shape, steps filled in; no comments, no `param()` block.

```powershell
#Requires -Version 7.0
#Requires -RunAsAdministrator
Import-Module (Get-Item (@('.agents\skills', '.claude\skills', '.claude\plugins\synced\*\bearmancer\skills', '.claude\plugins\cache\bearmancer\bearmancer\*\skills') | ForEach-Object { "$HOME\$_\ps-wizard\PsWizard.psm1" }) -ErrorAction Ignore | Sort-Object LastWriteTime | Select-Object -Last 1).FullName -Force

$code = Start-WizardRun -Title '<procedure>' -Steps <n>
try {
    Assert-WizardPrerequisite -Path @('<paths the job needs>')
    Invoke-WizardStep 'Back up'
    Invoke-QuickBackup -Path @('<only the sinks a step writes>')
    Invoke-WizardStep '<step>'
    # ... one Invoke-WizardStep per step, dependency order ...
    Invoke-WizardStep 'Verify'
    Test-WizardGoal '<goal>' { <prove the goal state; last output exactly $true> }
    $code = Complete-WizardRun
}
catch { $code = Complete-WizardFailure $_ }
finally { Stop-WizardRun }
exit $code
```

## Toolbox (PsWizard.psm1)

Never read the module into context; use `Get-Help <function> -Full` for details.

- Run: `Start-WizardRun` (`-Unattended` skips the closing hold), `Get-WizardEnvironmentRecord`, `Invoke-WizardStep`, `Stop-WizardRun`, `Complete-WizardRun` (exit code), `Complete-WizardFailure` (logs, uninstalls registered installs, exit 1)
- Output: `Write-WizardStatus -Level Info|Step|Ok|Warn|Fail` (screen + log), `Write-WizardLog` (log only)
- Human-only: `Read-SecretValue` (hidden, returns SecureString), `Read-PlainValue` (ENTER keeps current), `Wait-HumanAction -Url` (hands-on step)
- Values: `Get-ExistingValue`, `Write-PersistedValue -Sink Environment|Registry|File` (accepts SecureString; logs names only)
- Work: `Invoke-QuickBackup`, `Invoke-NativeProcess` (timeout + exit code; absolute paths), `Close-BlockingProcess` (`-NoUnsavedWork` or prior-consent `-AllowUnsavedWorkLoss`), `Get-OptionalFeatureState` / `Disable-OptionalFeature` (dism.exe), `Register-InstalledSoftware`
- Checks: `Assert-WizardPrerequisite`, `Test-WizardGoal`, `Add-ManualFollowUp`

Module maintenance:

- Add every new module function to the `Export-ModuleMember` list at the end of `PsWizard.psm1` (unlisted is private) and keep its `.SYNOPSIS`; the module uses tab indentation.
- `Write-WizardLog` must never throw: `Complete-WizardFailure` logs through it, and a logging error would hide the real one.
- Wizards and `test-launch.ps1` import the newest installed `PsWizard.psm1`, not this folder: a plain skill install, or the `bearmancer` plugin's folder under `$HOME\.claude\plugins`. Why: a saved wizard outlives the install, and the plugin's folder changes with each version. Update the installed copy first or the smoke test runs old code.
- When this file adds a regex-catchable wizard rule, add the check to `scripts/verify-wizard.ps1` (`$patterns` table or a named check). Wizards stay comment-free; the module keeps help blocks.
- Never log or print a secret value; `test-launch.ps1` fails when it reaches `wizard.log`, `transcript.log` or PSReadLine history.

## Native targets and private state

`Get-Command <tool>` resolves a `.ps1` shim before the real `.exe` when both are on PATH, and `Invoke-NativeProcess` cannot start a `.ps1` ("not a valid application for this OS platform"). Resolve the executable explicitly with `Get-Command <tool>.exe`, assert that path, and exercise the exact resolution and first native call in a scratch pwsh before delivery; the verifier checks shape, not startup.

A tool keeping private state may refuse to write because its directory's ACL admits another principal. Read the error, inspect with `icacls`, fix only that directory: disable inheritance, grant the current user, SYSTEM and Administrators, then reset the children (`icacls "<dir>\*" /reset /T`). Never add `(OI)(CI)` grants with `/T`: `icacls` drops the flags on files and can leave them with an empty DACL. The Bailian CLI's `~/.bailian` and `~/.bailian/oauth` are one example; `MuseSandboxUsers` and orphan SIDs fail its check.

## Authoring

1. Scope: read the machine first (installed programs, registry, env vars, configs, tasks, and any private-state directory the tool guards). Show the owner the ordered stages and each captured value's sink and secrecy; confirm before writing.
2. Map each stage's journey: exact URL, exact action, where the value lands. Never invent UI steps; check docs or ask.
3. Fill the skeleton: one backup of exactly the sinks written; register every install right after it. A failed goal check does not uninstall; only a thrown error does.
4. Verify: `pwsh -File scripts/verify-wizard.ps1 -Path <wizard>`, fixing every FAIL. Then smoke with `pwsh -File scripts/test-launch.ps1` from an elevated shell: it launches a generated wizard with `pwsh -File` (not the `.ps1` open verb), types a synthetic secret at the hidden prompt, and asserts completion plus the #348 no-trace checks (value absent from `wizard.log`, `transcript.log`, PSReadLine history; present only in the sink). Then exercise each non-elevated, non-human stage command in a scratch pwsh on real-sized input; trace the rest statically and say which ran for real.

Judgement rules the verifier cannot check:

- Refuse to start when an ancestor process is an app the wizard closes or whose config it deletes (walk `Win32_Process.ParentProcessId`; anchor names with `(\.exe)?$`).
- Per-user Appx removal is a human gate (`ms-settings:appsfeatures`); the Appx module does not load in pwsh 7. Verify by file or uninstall entry, never `Get-AppxPackage`.
- Uninstall before deleting leftovers, then rescan with the same discovery function; package managers recreate folders.
- Delete exact known paths only, never globs; print the resolved list first. A missing target is not grounds to prune a PATH entry or shortcut (offline share).
- Run a downloaded installer only after a Valid Authenticode signature from the expected signer, or a SHA-256 published apart from the download.
- Read existing config before writing it; never hardcode a source the machine already declares.
- Run the analyzer; never use an automatic variable (`$profile`, `$host`, `$input`, `$args`, `$pid`, `$error`) as a loop variable (the analyzer rejects it).
- Mark a reboot only when a disable/install reports it. Scheduled tasks: read `references/windows-task-scheduler.md` first.
- Never add a port exclusion (`netsh int ipv4 add excludedportrange`) on a port a process already holds. Why: it exits 1 with "being used by another process" (Bazarr held the port). Probe the port first.
- Never verify secret handling with a real secret; use a synthetic value of the same shape.

## Run and diagnose

Open every wizard a person must see with `pwsh -NoProfile -File scripts/open-wizard.ps1 <wizard>` from an elevated shell, by agent or owner. It shows the window on the logged-on user's desktop from any Windows session and exits 0 only after the window reported itself visible there. Never use a bare `Start-Process`: it opens the window in the caller's session, and a background agent host runs in session 0, so the launch reports success while the owner sees nothing and a prompt waits forever. `Start-WizardRun` refuses session 0 unless the run is `-Unattended`, the opt-out for a wizard that asks nothing. `scripts/test-visible-launch.ps1` reproduces the failure from session 0 and must pass after any change to either. Read the run's `wizard.log` for the result. Double-click runs it only where `.ps1` is associated with the PowerShell open verb; check `HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.ps1\UserChoice`. Where it is an editor (VS Code), double-click opens the file: run `pwsh -NoProfile -ExecutionPolicy Bypass -File <wizard>` from an elevated terminal, or ship a launcher. A wizard with `#Requires -RunAsAdministrator` needs an elevated terminal when run by hand; a non-elevated run shows the refusal in the kept-open window. No run folder on the Desktop means the run died before step 1; read the error in the window. Artifacts: `Desktop\ps-wizard\<name>\<stamp>\` — `wizard.log`, `transcript.log`, `backup\`, `output\`. When `wizard.log` stops early, the failure is in the transcript.

| Symptom                                               | Cause                                                                                                     |
| ----------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| Gate passed in the same second it opened              | Buffered ENTER (module clears the queue; report if seen)                                                  |
| Output frozen until Esc                               | QuickEdit click (module disables it; report if seen)                                                      |
| `Class not registered` on a DISM cmdlet               | Use the module's dism.exe helpers                                                                         |
| Paths "removed" but present at verification           | Uninstall recreated them; rescan                                                                          |
| Double-click opens the editor                         | `.ps1` UserChoice is an editor (e.g. `VSCodeInsiders.ps1`); use `pwsh -File`                              |
| `... is not a valid application for this OS platform` | `Invoke-NativeProcess` got a `.ps1` shim; resolve the `.exe`                                              |
| Smoke keys never reach the wizard                     | `AppActivate` fails for elevated consoles; use `ShowWindow` + `SetForegroundWindow` on `MainWindowHandle` |
| Tool reports its state directory is not private       | Its ACL admits another principal; fix that directory only                                                 |

One wizard per procedure: edit the existing file, never a `-v2` or dated copy. Repeatable setup lives at `scripts\<name>-setup.ps1` in the owning repo (committed); ephemeral at `Desktop\ps-wizard\<name>\<name>.ps1`.
