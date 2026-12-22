# Hangs, deadlines and stopping

## Why it hangs

- **It waits for input.** A login, a confirmation or a pager waits forever where nobody can type. Use the tool's non-interactive flag, or close its stdin (`< /dev/null` in Git Bash, `$null | cmd` in PowerShell).
- **Something still holds its port or file**, often a process that an interrupted run left behind. Look before you start it again: `Get-NetTCPConnection -LocalPort <port> -State Listen` gives the `OwningProcess`, and `Get-CimInstance Win32_Process -Filter "ProcessId=<id>"` its command line and parent.
- **A click froze the console.** With QuickEdit on, a click starts a selection and stops all output until Esc. The `ps-wizard` module turns it off for a run.

## Deadlines

Run a long command in the background and let the host report its end; a loop that sleeps and reads the output blocks everything behind it. Watch a remote state with one background job that prints only on a change.

A command of unknown length gets a deadline that also stops it:

```powershell
$p = Start-Process <exe> -ArgumentList '<args>' -PassThru -WindowStyle Hidden
if (-not $p.WaitForExit(600000)) { taskkill /PID $p.Id /T /F }
$p.ExitCode
```

In Git Bash that is `timeout 600 <cmd>`, and in Bun `Bun.spawn(cmd, { timeout: 600000 })`. `Start-Process -Wait` has no deadline.

Split a scan of a whole drive by folder and save each part as it ends: it outlasts most tool limits and then keeps running unseen.

## Stopping what you started

Stop only what this session started, by the PID it recorded. A name or a command-line pattern also matches the shell that runs the stop, and other people's work. A PID can be reused, so record the start time with it:

```powershell
$p = Start-Process <exe> -ArgumentList '<args>' -PassThru -WindowStyle Hidden
"$($p.Id) $($p.StartTime.ToFileTimeUtc())" | Set-Content "$env:TEMP\<job>.pid"
```

```powershell
$id, $start = (Get-Content "$env:TEMP\<job>.pid") -split ' '
$p = Get-Process -Id $id -ErrorAction Ignore
if ($p -and $p.StartTime.ToFileTimeUtc() -eq $start) { taskkill /PID $id /T /F }
```

- **`Stop-Process` leaves the children running**; `taskkill /T` takes the tree. Where the parent is already gone, find them by `ParentProcessId`.
- **With no PID file**, match the PID, the start time and the full command line right before you stop it. If one does not match, it is another process, and [needs the owner's yes](../SKILL.md#a-gotcha-is-not-permission).
- **After an interrupted run**, read the process list before you start again.

## Prompts in a script

- **`Read-Host` takes keys pressed earlier**, so an Enter from a previous step answers it at once. **Seen once.** Empty the buffer first: `while ([Console]::KeyAvailable) { [void][Console]::ReadKey($true) }`. With stdin redirected it returns `$null` at once: check `[Console]::IsInputRedirected`.
- **`ConfirmImpact = 'High'`** prompts, and throws under `-NonInteractive`. `$ConfirmPreference = 'None'` silences it by saying yes to every call, the destructive ones too. Use `Medium`, and ask your own yes-or-no question.
