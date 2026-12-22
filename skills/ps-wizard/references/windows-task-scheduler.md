# Windows scheduled tasks

Use the `ScheduledTasks` cmdlets, which work from PowerShell 7.

```powershell
$task = @{
    TaskName  = '<name>'
    Action    = New-ScheduledTaskAction -Execute (Join-Path $PSHOME 'pwsh.exe') -Argument '-NoProfile -ExecutionPolicy Bypass -File "<script>"' -WorkingDirectory '<folder>'
    Trigger   = New-ScheduledTaskTrigger -Daily -At '09:00'
    Settings  = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([timespan]::Zero)
    Principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
}
Register-ScheduledTask @task
```

## Choose

- **`-LogonType`**: `Interactive` runs on the desktop, and only while the user is logged on. `S4U` runs without a logon and stores no password, in session 0, so it can show no window. It also has no password for the network, so a share that opens in your shell refuses it.
- **`-RunLevel Highest`** gives an admin's task its admin rights without a prompt.
- **Settings:** by default a task does not start on battery, stops when the power goes, is stopped after three days, and skips a start that it missed. The switches above turn all four off.
- **`-WorkingDirectory`**: without it the task starts in `C:\Windows\System32`.

## Traps

- **No time limit is `[timespan]::Zero`.** The parameter refuses the text `PT0S`, and an empty string set on the object later registers as three days.
- **Task Scheduler starts the task, not your shell.** Prove it with a real `Start-ScheduledTask`, then read `(Get-ScheduledTaskInfo -TaskName '<name>').LastTaskResult`: the program's exit code once it ended, 267009 while it runs, 267011 when it has never run.
- **A missing task only prints an error**, and the result is empty. In a `try`, add `-ErrorAction Stop`; the message then holds `No MSFT_ScheduledTask objects found`.
- **`Unregister-ScheduledTask` leaves a running program running.** `Stop-ScheduledTask` first.

## Read it back

`Get-ScheduledTask -TaskName '<name>'` shows what was registered, under names of its own:

- **User:** `.Principal.UserId`. `.Principal.Id` is only the label `Author`.
- **Battery:** `.Settings.DisallowStartIfOnBatteries` and `.StopIfGoingOnBatteries`, both `False` with the switches above.
- **Start time:** `.Triggers[0].StartBoundary` is text with the offset. Compare `([DateTimeOffset]$text).ToLocalTime().ToString('HH:mm')`.
