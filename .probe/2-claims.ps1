"== listing"
pwsh -NoProfile -Command "Import-Module '$PSScriptRoot\..\skills\ps-wizard\PsWizard.psm1'; Get-Command -Module PsWizard | Get-Help | Format-Table Name, Synopsis -Wrap"
$body = [regex]::Match((Get-Content "$PSScriptRoot\..\skills\ps-wizard\references\windows-task-scheduler.md" -Raw), '(?s)```powershell\r?\n(.*?)```').Groups[1].Value
$f = "$env:TEMP\a b"; [void](New-Item -ItemType Directory $f -Force); '(Get-Location).Path > here.txt; exit 7' |
	Set-Content "$f\s.ps1"
. ([scriptblock]::Create($body.Replace('<name>', 'probe-ref').Replace('<script>', "$f\s.ps1").Replace('<folder>', $f)))
Start-ScheduledTask probe-ref; Start-Sleep 6; "result $((Get-ScheduledTaskInfo probe-ref).LastTaskResult) cwd $(Get-Content "$f\here.txt")"
$k = Get-ScheduledTask probe-ref; "user $($k.Principal.UserId) id $($k.Principal.Id) bat $($k.Settings.DisallowStartIfOnBatteries) $($k.Settings.StopIfGoingOnBatteries) limit $($k.Settings.ExecutionTimeLimit) hibernate/idle? $($k.Triggers[0].StartBoundary)"
Unregister-ScheduledTask probe-ref -Confirm:$false
try { Get-ScheduledTask nope-x -ErrorAction Stop } catch { "caught $_" }
