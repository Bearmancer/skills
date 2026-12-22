$t = Join-Path $env:TEMP 'pc'; [void](New-Item -ItemType Directory $t -Force)
"== shim order"
$d = "$t\shim"; [void](New-Item -ItemType Directory $d -Force)
Copy-Item "$env:SystemRoot\System32\where.exe" "$d\zz.exe"; 'exit 0' | Set-Content "$d\zz.ps1"
$old = $env:PATH; $env:PATH = "$d;$old"; (Get-Command zz).Source; (Get-Command zz.exe).Source
$d2 = "$t\shim2"; [void](New-Item -ItemType Directory $d2 -Force); Move-Item "$d\zz.ps1" $d2; $env:PATH = "$d;$d2;$old"; "exe folder first: $((Get-Command zz).Source)"; $env:PATH = "$d2;$d;$old"; "ps1 folder first: $((Get-Command zz).Source)"; $env:PATH = $old
"== icacls"
$a = "$t\acl"; [void](New-Item -ItemType Directory "$a\sub" -Force); 'x' |
	Set-Content "$a\f.txt"; 'x' |
	Set-Content "$a\sub\g.txt"
icacls $a /inheritance:r /grant "$($env:USERNAME):(OI)(CI)F" "SYSTEM:(OI)(CI)F" "Administrators:(OI)(CI)F" /T
"-- after /T"; icacls "$a\f.txt"; icacls "$a\sub"; "read: $(Get-Content "$a\f.txt" 2>&1)"
$a = "$t\acl2"; [void](New-Item -ItemType Directory "$a\sub" -Force); 'x' |
	Set-Content "$a\f.txt"; 'x' |
	Set-Content "$a\sub\g.txt"; icacls "$a\f.txt" /grant 'Everyone:R' |
	Out-Null; icacls $a /grant 'Everyone:(OI)(CI)R' |
	Out-Null
icacls $a /inheritance:r /grant:r "$($env:USERNAME):(OI)(CI)F" "SYSTEM:(OI)(CI)F" "Administrators:(OI)(CI)F"
"-- recipe, before reset"; icacls $a; icacls "$a\f.txt"
icacls "$a\*" /reset /T; "-- after reset"; icacls $a /T
"== port exclusion"
$l = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Any, 47811); $l.Start()
netsh int ipv4 add excludedportrange protocol=tcp startport=47811 numberofports=1; "exit $LASTEXITCODE"
$l.Stop(); netsh int ipv4 add excludedportrange protocol=tcp startport=47811 numberofports=1; "free port exit $LASTEXITCODE"; netsh int ipv4 delete excludedportrange protocol=tcp startport=47811 numberofports=1 |
	Out-Null
"== Appx in 7"
try { Import-Module Appx -ErrorAction Stop; "loaded: $((Get-Module Appx).ModuleType)"; "count $(@(Get-AppxPackage -ErrorAction Stop).Count)" } catch { "threw: $_" }
"== DISM cmdlet in 7"
try { (Get-WindowsOptionalFeature -Online -FeatureName NetFx3 -ErrorAction Stop).State } catch { "threw: $_" }
"== automatic variables in the analyzer"
foreach ($v in 'profile', 'host', 'input', 'args', 'pid', 'error', 'matches', 'home', 'event', 'sender') { $r = @(Invoke-ScriptAnalyzer -ScriptDefinition "foreach (`$$v in 1..2) { Get-Item `$$v }" -Severity Warning, Error, ParseError); $r2 = @(Invoke-ScriptAnalyzer -ScriptDefinition "`$$v = 1; Get-Item `$$v" -Severity Warning, Error, ParseError); "$v loop: $($r.RuleName -join ',') | assign: $($r2.RuleName -join ',')" }
"== requires admin refusal text and exit code"
"#Requires -Version 99`n'ran'" | Set-Content "$t\req.ps1"; pwsh -NoProfile -File "$t\req.ps1"; "exit $LASTEXITCODE"
"== task scheduler"
"WorkingDirectory parameter: $((Get-Command New-ScheduledTaskAction).Parameters.ContainsKey('WorkingDirectory'))"
$who = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$name = "probe-$(Get-Random)"
try { New-ScheduledTaskSettingsSet -ExecutionTimeLimit 'PT0S' -ErrorAction Stop | Out-Null; 'PT0S accepted' } catch { "PT0S: $_" }
$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances Parallel -ExecutionTimeLimit ([TimeSpan]::Zero)
"settings: limit [$($s.ExecutionTimeLimit)] multi [$($s.MultipleInstances)] type $($s.MultipleInstances.GetType()) disallow $($s.DisallowStartIfOnBatteries) stop $($s.StopIfGoingOnBatteries) allow [$($s.AllowStartIfOnBatteries)] eq $($s.MultipleInstances -eq 'Parallel')"
$s2 = New-ScheduledTaskSettingsSet; "default limit [$($s2.ExecutionTimeLimit)]"; $s2.ExecutionTimeLimit = ''; "after '' [$($s2.ExecutionTimeLimit)]"; $s2.ExecutionTimeLimit = 'PT0S'; "after PT0S [$($s2.ExecutionTimeLimit)]"
$pr = New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited; "principal in memory: Id [$($pr.Id)] UserId [$($pr.UserId)] DisplayName [$($pr.DisplayName)]"
$tr = New-ScheduledTaskTrigger -Daily -At '09:00AM'; "boundary in memory $($tr.StartBoundary)"
$ac = New-ScheduledTaskAction -Execute (Join-Path $PSHOME 'pwsh.exe') -Argument "-NoProfile -Command `"(Get-Location).Path | Set-Content '$t\cwd.txt'; exit 3`""
Register-ScheduledTask -TaskName $name -Action $ac -Trigger $tr -Settings $s -Principal $pr | Out-Null
$k = Get-ScheduledTask -TaskName $name; "registered: state $($k.State) Id [$($k.Principal.Id)] UserId [$($k.Principal.UserId)] boundary $($k.Triggers[0].StartBoundary) limit $($k.Settings.ExecutionTimeLimit) class $($k.Triggers[0].CimClass.CimClassName)"
"never run: $((Get-ScheduledTaskInfo -TaskName $name).LastTaskResult)"
(Export-ScheduledTask -TaskName $name) -split "`n" | Select-String 'UserId|ExecutionTimeLimit|MultipleInstances|Context'
Start-ScheduledTask -TaskName $name; Start-Sleep 8; "after run: $((Get-ScheduledTaskInfo -TaskName $name).LastTaskResult) cwd $(Get-Content "$t\cwd.txt" -ErrorAction Ignore)"
Unregister-ScheduledTask -TaskName $name -Confirm:$false
$e = $null; $m = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue -ErrorVariable e; "missing task: result [$m] error [$e]"; try { Get-ScheduledTask -TaskName $name; 'did not throw' } catch { "threw $_" }
$bad = "probe2-$(Get-Random)"; try { Register-ScheduledTask -TaskName $bad -Action (New-ScheduledTaskAction -Execute cmd.exe -Argument '/c cd > cwd.txt' -WorkingDirectory $t) -Principal $pr | Out-Null; Start-ScheduledTask $bad; Start-Sleep 5; "wd: $(Get-Content "$t\cwd.txt")" } catch { "threw $_" }; Unregister-ScheduledTask $bad -Confirm:$false
