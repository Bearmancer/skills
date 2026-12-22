Set-TimeZone -Id 'India Standard Time'; [TimeZoneInfo]::ClearCachedData()
$who = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$pr = New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited
$ac = New-ScheduledTaskAction -Execute cmd.exe -Argument '/c exit 0'
function Reg($s, $tr) { $n = "p-$(Get-Random)"; $a = @{ TaskName = $n; Action = $ac; Settings = $s; Principal = $pr }; if ($tr) { $a.Trigger = $tr }; try { Register-ScheduledTask @a -ErrorAction Stop | Out-Null; $k = Get-ScheduledTask $n; "limit [$($k.Settings.ExecutionTimeLimit)] boundary [$($k.Triggers.StartBoundary)] user [$($k.Principal.UserId)] task-parsed [$(if ($tr) { ([DateTimeOffset]$k.Triggers[0].StartBoundary).ToLocalTime().ToString('HH:mm') })]" } catch { "register threw $_" }; Unregister-ScheduledTask $n -Confirm:$false -ErrorAction Ignore }
$s = New-ScheduledTaskSettingsSet; $s.ExecutionTimeLimit = ''; "'' -> $(Reg $s)"
$s = New-ScheduledTaskSettingsSet; $s.ExecutionTimeLimit = 'PT0S'; "PT0S string -> $(Reg $s)"
$tr = New-ScheduledTaskTrigger -Daily -At '09:00AM'; "in memory $($tr.StartBoundary)"; "daily 9 -> $(Reg (New-ScheduledTaskSettingsSet) $tr)"
"running: "; $n = "p-$(Get-Random)"; Register-ScheduledTask -TaskName $n -Principal $pr -Action (New-ScheduledTaskAction -Execute ping.exe -Argument '-n 20 127.0.0.1') |
	Out-Null; Start-ScheduledTask $n; Start-Sleep 2; "running result $((Get-ScheduledTaskInfo $n).LastTaskResult) ping $(@(Get-Process ping -ErrorAction Ignore).Count)"; Unregister-ScheduledTask $n -Confirm:$false; Start-Sleep 1; "after unregister ping $(@(Get-Process ping -ErrorAction Ignore).Count)"
$d = New-ScheduledTaskSettingsSet; "defaults: disallow $($d.DisallowStartIfOnBatteries) stop $($d.StopIfGoingOnBatteries) limit $($d.ExecutionTimeLimit) multi $($d.MultipleInstances) startwhenavailable $($d.StartWhenAvailable)"
"== acl with a foreign explicit grant"
$t = "$env:TEMP\acl3"; [void](New-Item -ItemType Directory "$t\sub" -Force); 'x' > "$t\f.txt"; 'x' > "$t\sub\g.txt"; icacls $t /grant 'Everyone:(OI)(CI)R' |
	Out-Null
icacls $t /inheritance:r /grant:r "$($env:USERNAME):(OI)(CI)F" 'SYSTEM:(OI)(CI)F' 'Administrators:(OI)(CI)F' /remove:g Everyone; icacls "$t\*" /reset /T |
	Out-Null; icacls $t /T; "read [$(Get-Content "$t\sub\g.txt")]"
"== shortcut association"
cmd /c "assoc .ps1 & ftype Microsoft.PowerShellScript.1"
"== defterm: MainWindowHandle of a plain console"
$p = Start-Process pwsh -ArgumentList '-NoProfile', '-Command', 'Start-Sleep 8' -PassThru; Start-Sleep 4; $p.Refresh(); "handle $($p.MainWindowHandle)"; Get-Process WindowsTerminal, OpenConsole, conhost -ErrorAction Ignore |
	Select-Object -ExpandProperty Name |
	Sort-Object -Unique
