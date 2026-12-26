#Requires -Version 7
#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Opens a wizard in a visible elevated window on the logged-on user's desktop, from any Windows session, and proves the window is visible.
#>
[Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSAvoidUsingWriteHost', '', Justification = 'Console launcher.')]
param([Parameter(Mandatory)][string]$Path)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$wizard = (Resolve-Path -LiteralPath $Path).ProviderPath
$parseErrors = $null
[void][Management.Automation.Language.Parser]::ParseFile($wizard, [ref]$null, [ref]$parseErrors)
if ($parseErrors.Count) { throw "$wizard does not parse: $($parseErrors[0].Message)" }
$me = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$desktop = Get-Process explorer -IncludeUserName -ErrorAction SilentlyContinue |
	Where-Object SessionId -NE 0 |
	Sort-Object { $_.UserName -ne $me } |
	Select-Object -First 1
if (-not $desktop) { throw 'No user desktop: nobody is logged on, so no window can be shown.' }

$report = Join-Path ([IO.Path]::GetTempPath()) "open-wizard-$([guid]::NewGuid().ToString('N')).json"
$body = @'
$native = Add-Type -PassThru -Name Win -Namespace OpenWizard -MemberDefinition '[DllImport("kernel32.dll")] public static extern IntPtr GetConsoleWindow(); [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h); [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);'
$window = $native::GetConsoleWindow()
[void]$native::SetForegroundWindow($window)
$state = [ordered]@{ pid = $PID; session = (Get-Process -Id $PID).SessionId; visible = $native::IsWindowVisible($window); exit = $null; screen = '' }
$state | ConvertTo-Json | Set-Content -LiteralPath '__REPORT__.new'
Move-Item -LiteralPath '__REPORT__.new' -Destination '__REPORT__'
& (Join-Path $PSHOME 'pwsh.exe') -NoProfile -ExecutionPolicy Bypass -File '__WIZARD__'
$state.exit = $LASTEXITCODE
if ($state.exit) {
	$ui = $Host.UI.RawUI
	$last = $ui.CursorPosition.Y
	$rows = $ui.GetBufferContents([Management.Automation.Host.Rectangle]::new(0, [math]::Max(0, $last - 15), $ui.BufferSize.Width - 1, $last))
	$state.screen = (0..($rows.GetLength(0) - 1) | ForEach-Object { $y = $_; (-join (0..($rows.GetLength(1) - 1) | ForEach-Object { $rows[$y, $_].Character })).TrimEnd() }) -join "`n"
}
if (Test-Path -LiteralPath '__REPORT__') { $state | ConvertTo-Json | Set-Content -LiteralPath '__REPORT__.new'; Move-Item -LiteralPath '__REPORT__.new' -Destination '__REPORT__' -Force }
exit $state.exit
'@.Replace('__REPORT__', $report.Replace("'", "''")).Replace('__WIZARD__', $wizard.Replace("'", "''"))
$encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($body))
$pwsh = Join-Path $PSHOME 'pwsh.exe'

$task = "open-wizard-$([guid]::NewGuid().ToString('N'))"
$action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\conhost.exe" -Argument "`"$pwsh`" -NoProfile -ExecutionPolicy Bypass -EncodedCommand $encoded"
$principal = New-ScheduledTaskPrincipal -UserId $desktop.UserName -LogonType Interactive -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([timespan]::Zero)
try {
	[void](Register-ScheduledTask -TaskName $task -Action $action -Principal $principal -Settings $settings)
	Start-ScheduledTask -TaskName $task
	$state = $null
	$deadline = (Get-Date).AddSeconds(90)
	while (-not $state -and (Get-Date) -lt $deadline) {
		Start-Sleep -Milliseconds 300
		if (Test-Path -LiteralPath $report) { $state = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json }
	}
	if (-not $state) { throw "The window did not report within 90 s; task result $((Get-ScheduledTaskInfo -TaskName $task).LastTaskResult)." }
	if ($state.session -eq 0 -or -not $state.visible) { throw "The wizard started without a visible window (session $($state.session), visible $($state.visible)); stop pid $($state.pid)." }
	# A wizard that fails at once ends its window process, which ends this wait early.
	Wait-Process -Id $state.pid -Timeout 4 -ErrorAction SilentlyContinue
	$state = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
	if ($state.exit) { throw "The wizard exited at once with code $($state.exit). A log, if the run got that far, is under Desktop\ps-wizard\$([IO.Path]::GetFileNameWithoutExtension($wizard)). Its window ended with:`n$($state.screen)" }
	Write-Host "visible window: pid $($state.pid), session $($state.session), wizard $wizard, $(if ($null -eq $state.exit) { 'running' } else { 'finished, exit 0' })"
}
finally {
	Unregister-ScheduledTask -TaskName $task -Confirm:$false -ErrorAction SilentlyContinue
	Remove-Item -LiteralPath $report, "$report.new" -ErrorAction SilentlyContinue
}
