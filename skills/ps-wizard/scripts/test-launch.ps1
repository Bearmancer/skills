#Requires -Version 7.0
<#
.SYNOPSIS
    Smoke test: launches a generated secret-bearing wizard with pwsh -File, types a synthetic value at the hidden prompt, and asserts completion plus the #348 no-trace checks (value absent from wizard.log, transcript.log and PSReadLine history, present only in the file sink).
#>
$ErrorActionPreference = 'Stop'
$principal = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'test-launch.ps1 needs an elevated shell.' }
Get-CimInstance Win32_Process |
	Where-Object { $_.CommandLine -match 'ps-wizard-smoke-wizard' } |
	ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class PsWizardWin32 {
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
}
'@
$desktop = [Environment]::GetFolderPath('Desktop')
$runbase = Join-Path $desktop 'ps-wizard\ps-wizard-smoke-wizard'
$wizard = "$env:TEMP\ps-wizard-smoke-wizard.ps1"
$sink = "$env:TEMP\ps-wizard-smoke-sink.txt"
$dummy = "SMR-$([guid]::NewGuid().ToString('N').Substring(0,12))"
$body = @'
#Requires -Version 7.0
#Requires -RunAsAdministrator
Import-Module (Get-Item (@('.agents\skills', '.claude\skills', '.claude\plugins\synced\*\bearmancer\skills', '.claude\plugins\cache\bearmancer\bearmancer\*\skills') | ForEach-Object { "$HOME\$_\ps-wizard\PsWizard.psm1" }) -ErrorAction Ignore | Sort-Object LastWriteTime | Select-Object -Last 1).FullName -Force
$code = Start-WizardRun -Title 'Smoke wizard' -Steps 3
try {
    Assert-WizardPrerequisite -Path @('C:\Windows\System32')
    Invoke-WizardStep 'Secret'
    $secret = Read-SecretValue -Prompt 'SMR dummy secret' -Name 'SMR-dummy'
    Write-PersistedValue -Key 'SMR-dummy' -Value $secret -Sink File -Path "$env:TEMP\ps-wizard-smoke-sink.txt"
    Invoke-WizardStep 'Verify'
    Test-WizardGoal 'run is live' { $true }
    $code = Complete-WizardRun
}
catch { $code = Complete-WizardFailure $_ }
finally { Stop-WizardRun }
exit $code
'@
[IO.File]::WriteAllText($wizard, $body)
Remove-Item -Force -LiteralPath $sink -ErrorAction SilentlyContinue

$start = Get-Date
$pwsh = (Get-Command pwsh -ErrorAction Stop).Source
$proc = Start-Process -FilePath $pwsh -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $wizard) -PassThru -WindowStyle Normal
$pid2 = $null
$deadline = (Get-Date).AddSeconds(15)
while (-not $pid2 -and (Get-Date) -lt $deadline) {
	Start-Sleep -Milliseconds 300
	$found = @(Get-CimInstance Win32_Process -Filter "Name like 'pwsh%'" | Where-Object { $_.CommandLine -match 'ps-wizard-smoke-wizard' })
	if ($found) {
		$pid2 = $found |
			ForEach-Object { $p = Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue; if ($p -and $p.MainWindowHandle -ne 0) { $p.Id } } |
			Select-Object -First 1
		if (-not $pid2) { $pid2 = $found[0].ProcessId }
	}
}
if (-not $pid2) { $pid2 = $proc.Id }
$typed = $false
$deadline = (Get-Date).AddSeconds(60)
while (-not $typed -and (Get-Date) -lt $deadline) {
	$logs = @(Get-ChildItem $runbase -Recurse -Filter wizard.log -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -gt $start })
	$prompted = @($logs | Where-Object { (Get-Content $_.FullName -Raw) -match ': Secret' } | Select-Object -First 1).Count -gt 0
	if ($prompted -and $pid2) {
		$wsh = New-Object -ComObject WScript.Shell
		$deadline2 = (Get-Date).AddSeconds(20)
		while (-not $typed -and (Get-Date) -lt $deadline2) {
			$target = Get-Process -Id $pid2 -ErrorAction SilentlyContinue
			if ($target -and $target.MainWindowHandle -ne 0) {
				[PsWizardWin32]::ShowWindow($target.MainWindowHandle, 9) | Out-Null
				$typed = [PsWizardWin32]::SetForegroundWindow($target.MainWindowHandle)
			}
			if (-not $typed) { Start-Sleep -Milliseconds 300 }
		}
		if ($typed) { $wsh.SendKeys("$dummy~") }
	}
	if (-not $typed) { Start-Sleep -Milliseconds 500 }
}
$done = $null
$deadline = (Get-Date).AddSeconds(90)
while (-not $done -and (Get-Date) -lt $deadline) {
	Start-Sleep -Milliseconds 500
	$done = @(Get-ChildItem $runbase -Recurse -Filter wizard.log -ErrorAction SilentlyContinue |
			Where-Object { $_.LastWriteTime -gt $start -and (Get-Content $_.FullName -Raw) -match 'done, all \d+ checks passed' } |
			Select-Object -First 1)
	if ($done) { $done = $done[0] }
}
$runDir = ''
if ($done) { $runDir = $done.DirectoryName }
else {
	$latest = @(Get-ChildItem $runbase -Recurse -Filter wizard.log -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -gt $start } | Sort-Object LastWriteTime -Descending | Select-Object -First 1)
	if ($latest) { $runDir = $latest[0].DirectoryName }
}
function Test-NoTrace {
	param([string]$Path)
	-not $Path -or -not (Test-Path -LiteralPath $Path) -or -not ((Get-Content -LiteralPath $Path -Raw) -cmatch [regex]::Escape($dummy))
}
$persisted = (Test-Path -LiteralPath $sink) -and ((Get-Content -LiteralPath $sink -Raw) -cmatch [regex]::Escape($dummy))
$wizardProc = $null
if ($pid2) { $wizardProc = Get-Process -Id $pid2 -ErrorAction SilentlyContinue }
$procDetail = if ($wizardProc) { "pid=$($wizardProc.Id) handle=$($wizardProc.MainWindowHandle) title='$($wizardProc.MainWindowTitle)'" } else { "pid=$pid2 missing" }
$checks = @(
	@{ Name = 'smoke-launch'; Ok = [bool]$done; Detail = "run dir: $runDir, done line: $([bool]$done), $procDetail" }
	@{ Name = 'no-trace wizard.log'; Ok = ($done -and (Test-NoTrace (Join-Path $runDir 'wizard.log'))); Detail = "$runDir\wizard.log" }
	@{ Name = 'no-trace transcript.log'; Ok = ($done -and (Test-NoTrace (Join-Path $runDir 'transcript.log'))); Detail = "$runDir\transcript.log" }
	@{ Name = 'no-trace PSReadLine history'; Ok = (Test-NoTrace (Get-PSReadLineOption).HistorySavePath); Detail = 'current user history' }
	@{ Name = 'secret persisted'; Ok = [bool]$done -and $persisted; Detail = "sink holds dummy: $persisted" }
	@{ Name = 'keys sent to wizard'; Ok = $typed; Detail = 'SetForegroundWindow and SendKeys reached the wizard window' }
)
$pass = $true
foreach ($c in $checks) {
	if ($c.Ok) { Write-Output "PASS $($c.Name) :: $($c.Detail)" } else { Write-Output "FAIL $($c.Name) :: $($c.Detail)"; $pass = $false }
}
Get-CimInstance Win32_Process |
	Where-Object { $_.CommandLine -match 'ps-wizard-smoke-wizard' } |
	ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
if ($runDir -and $pass) { Remove-Item -Recurse -Force -LiteralPath $runDir -ErrorAction SilentlyContinue }
Remove-Item -Force -LiteralPath $wizard, $sink -ErrorAction SilentlyContinue
exit $pass ? 0 : 1
