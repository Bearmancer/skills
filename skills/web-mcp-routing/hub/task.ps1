# Registers the one scheduled task that runs the keeper, at the owner's log on and every minute, starts it, or removes
# it. Run it from the installed folder: the task runs from the Hub's own folder and follows what is installed here. It
# runs no keeper itself, so that a terminal run as administrator starts no Hub that a plain keeper could not stop.
param([string]$Name = 'WebDataHub', [switch]$Remove)
$ErrorActionPreference = 'Stop'

if ($Remove) {
	Unregister-ScheduledTask -TaskName $Name -Confirm:$false
	# The name under which toast.ps1 sends the notifications.
	Remove-Item 'HKCU:\Software\Classes\AppUserModelId\WebDataHub' -Recurse -ErrorAction SilentlyContinue
	return
}

$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$bun = (Get-Command bun -CommandType Application | Select-Object -First 1).Source
$folder = "$env:USERPROFILE\.rigor\hub"
if (Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue) { Stop-ScheduledTask -TaskName $Name }
# The launcher never runs from the installed files, which an update may break.
$null = New-Item -ItemType Directory -Force $folder
Copy-Item "$PSScriptRoot\launch.js" $folder -Force
# wscript.exe has no window, and launch.js hides the one the keeper's console would have.
$action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\wscript.exe" `
	-Argument "//B //Nologo //E:JScript `"$folder\launch.js`" `"$bun`" `"$PSScriptRoot`""
$triggers = @(
	New-ScheduledTaskTrigger -AtLogOn -User $user
	New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 1)
)
# Interactive: it runs only while the owner is logged on, in their session, so that it can show a notification.
# https://learn.microsoft.com/windows/win32/taskschd/principal-logontype
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive
# By default a task neither starts nor goes on while the PC runs on its battery.
# A task runs below normal priority unless told otherwise, and the Hub it starts would too:
# https://learn.microsoft.com/windows/win32/taskschd/tasksettings-priority
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
	-MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -Priority 4
$null = Register-ScheduledTask -TaskName $Name -Action $action -Trigger $triggers -Principal $principal `
	-Settings $settings -Force
# The task's first run makes the copy that the Hub and the keeper then run from, and starts the Hub.
Start-ScheduledTask -TaskName $Name
$port = if ($env:HUB_PORT) { $env:HUB_PORT } else { 8787 }
$until = (Get-Date).AddSeconds(30)
do {
	try {
		if ((Invoke-RestMethod "http://127.0.0.1:$port/check" -TimeoutSec 2).name -eq 'web-data-hub') { return }
	}
	catch {
	# Nothing answers yet.
	}
	# Also after an answer of another program, or the loop would spin.
	Start-Sleep -Milliseconds 500
} while ((Get-Date) -lt $until)
throw "the Hub did not answer within 30 seconds: see $folder\hub.log"
