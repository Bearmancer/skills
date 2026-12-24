# Registers the one scheduled task that runs the keeper, at the owner's log on and every minute, or removes it.
param([string]$Name = 'WebDataHub', [switch]$Remove)
$ErrorActionPreference = 'Stop'

if ($Remove) {
	Unregister-ScheduledTask -TaskName $Name -Confirm:$false
	# The name under which toast.ps1 sends the notifications.
	Remove-Item 'HKCU:\Software\Classes\AppUserModelId\WebDataHub' -Recurse -ErrorAction SilentlyContinue
	return
}

$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
# wscript.exe has no window, and launch.js hides the one the keeper's console would have.
$bun = (Get-Command bun -CommandType Application | Select-Object -First 1).Source
$action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\wscript.exe" `
	-Argument "//B //Nologo //E:JScript `"$PSScriptRoot\launch.js`" `"$bun`""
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
