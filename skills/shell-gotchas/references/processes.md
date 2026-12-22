# Hangs, deadlines and stopping

## Why it hangs

- **It waits for input.** A login, a confirmation or a pager waits forever where nobody can type. Use the tool's non-interactive flag, or close its stdin (`< /dev/null` in Git Bash, `$null | cmd` in PowerShell 7).
- **Something still holds its port or file**, often a process that an interrupted run left behind. Look before you start it again: `Get-NetTCPConnection -LocalPort <port> -State Listen` gives the `OwningProcess`, and `Get-CimInstance Win32_Process -Filter "ProcessId=<id>"` its command line and parent.
- **A click froze the console.** With QuickEdit on, a click starts a selection and stops all output until Esc. The `ps-wizard` module turns it off for a run.

## Deadlines

Run a long command in the background and let the host report its end; a loop that sleeps and reads the output blocks everything behind it. Watch a remote state with one background job that prints only on a change.

A command of unknown length gets a deadline that also stops it:

```powershell
$p = Start-Process <exe> -ArgumentList '<args>' -PassThru -WindowStyle Hidden -RedirectStandardOutput out.txt -RedirectStandardError err.txt
$null = $p.Handle   # without this, 5.1 leaves ExitCode empty
if (-not $p.WaitForExit(600000)) { taskkill /PID $p.Id /T /F }
$p.ExitCode
```

`Start-Process -Wait` has no deadline. In Git Bash use `timeout 600 <cmd>`. `Bun.spawn(cmd, { timeout: 600000 })` stops the program and leaves its children running.

Split a scan of a whole drive by folder and save each part as it ends: it outlasts most tool limits and then keeps running unseen.

## Stopping what you started

Stop only what this session started, by the PID it recorded. A name or a command-line pattern also matches the shell that runs the stop, and other people's work. Windows reuses PIDs, so record the start time and the command line too:

```powershell
$p = Start-Process <exe> -ArgumentList '<args>' -PassThru -WindowStyle Hidden
$line = (Get-CimInstance Win32_Process -Filter "ProcessId=$($p.Id)").CommandLine
$p.Id, $p.StartTime.ToFileTimeUtc(), $line | Set-Content "$env:TEMP\<job>.pid"
```

Compare all three right before the stop:

```powershell
$id, $start, $line = Get-Content "$env:TEMP\<job>.pid"
$p = Get-Process -Id $id -ErrorAction Ignore
$now = (Get-CimInstance Win32_Process -Filter "ProcessId=$id").CommandLine
if ($p -and $id -ne $PID -and $p.StartTime.ToFileTimeUtc() -eq $start -and $now -eq $line) { taskkill /PID $id /T /F }
```

- **`Stop-Process` leaves the children running**; `taskkill /T` takes the tree. Where the parent is already gone, find them by `ParentProcessId`.
- **Only when no PID file exists**, establish the same three from the process list and your own launch command. A process that does not match all three is not yours, and stopping it [needs the owner's yes](../SKILL.md#a-gotcha-is-not-permission).
- **After an interrupted run**, read the process list before you start again.

## Prompts in a script

- **`Read-Host` takes keys pressed earlier**, so an Enter from a previous step answers it at once. **Seen once.** Empty the buffer first: `while ([Console]::KeyAvailable) { [void][Console]::ReadKey($true) }`. With stdin redirected it returns `$null` at once: check `[Console]::IsInputRedirected`.
- **`ConfirmImpact = 'High'`** prompts, and throws under `-NonInteractive`. `$ConfirmPreference = 'None'` silences it by saying yes to every call, the destructive ones too. Use `Medium`, and ask your own yes-or-no question.
