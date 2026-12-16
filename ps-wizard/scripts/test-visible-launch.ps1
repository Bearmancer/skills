#Requires -Version 7
#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Reproduces a launch from session 0 (a background agent host): the old launch must be refused, open-wizard.ps1 must give a visible window.
#>
[Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSAvoidUsingWriteHost', '', Justification = 'Console test.')]
param()
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$work = Join-Path ([IO.Path]::GetTempPath()) "visible-launch-$([guid]::NewGuid().ToString('N'))"
[void](New-Item -ItemType Directory -Path $work)
$module = Join-Path (Split-Path $PSScriptRoot) 'PsWizard.psm1'
$pwsh = Join-Path $PSHOME 'pwsh.exe'
$failed = 0

function Invoke-InSessionZero([string]$Script, [string]$Argument = '') {
	$name = "visible-launch-$([guid]::NewGuid().ToString('N'))"
	$out = Join-Path $work "$name.txt"
	$text = @"
"host session `$((Get-Process -Id `$PID).SessionId)" | Out-File -LiteralPath '$out'
& '$pwsh' -NoProfile -ExecutionPolicy Bypass -File '$Script' $Argument *>&1 | Out-File -LiteralPath '$out' -Append
"exit `$LASTEXITCODE" | Out-File -LiteralPath '$out' -Append
"@
	$encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($text))
	$principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType S4U -RunLevel Highest
	[void](Register-ScheduledTask -TaskName $name -Principal $principal -Action (New-ScheduledTaskAction -Execute $pwsh -Argument "-NoProfile -ExecutionPolicy Bypass -EncodedCommand $encoded"))
	try {
		Start-ScheduledTask -TaskName $name
		$deadline = (Get-Date).AddSeconds(60)
		do { Start-Sleep -Milliseconds 500; $log = if (Test-Path -LiteralPath $out) { Get-Content -LiteralPath $out -Raw } else { '' } } while ($log -notmatch '(?m)^exit ' -and (Get-Date) -lt $deadline)
		$log
	}
	finally { Stop-ScheduledTask -TaskName $name; Unregister-ScheduledTask -TaskName $name -Confirm:$false }
}

function Assert-Case([string]$Name, [bool]$Pass, [string]$Detail) {
	if (-not $Pass) { $script:failed++ }
	Write-Host "$(if ($Pass) { 'PASS' } else { 'FAIL' }) $Name`n$Detail"
}

try {
	foreach ($mode in 'attended', 'unattended') {
		$switch = if ($mode -eq 'unattended') { ' -Unattended' } else { '' }
		@"
Import-Module '$module' -Force
`$code = Start-WizardRun -Title 'Visible launch test ($mode)' -Steps 1$switch
"session `$((Get-Process -Id `$PID).SessionId)" | Set-Content -LiteralPath '$work\$mode.txt'
Start-Sleep -Seconds 8
exit 0
"@ | Set-Content -LiteralPath "$work\vlt-$mode.ps1"
	}
	$log = Invoke-InSessionZero "$work\vlt-attended.ps1"
	Assert-Case 'attended wizard started in session 0 is refused' ($log -match 'host session 0' -and $log -match 'nobody can see' -and $log -match 'exit 1' -and -not (Test-Path "$work\attended.txt")) (($log -split "`n" | Select-Object -Last 4) -join "`n")
	$log = Invoke-InSessionZero "$work\vlt-unattended.ps1"
	Assert-Case 'unattended wizard may run in session 0' ($log -match 'host session 0' -and $log -match 'exit 0' -and (Test-Path "$work\unattended.txt")) (($log -split "`n" | Select-Object -Last 2) -join "`n")
	$log = Invoke-InSessionZero "$PSScriptRoot\open-wizard.ps1" "'$work\vlt-attended.ps1'"
	$seen = if (Test-Path "$work\attended.txt") { (Get-Content "$work\attended.txt" -Raw).Trim() } else { 'not started' }
	Assert-Case 'open-wizard.ps1 from session 0 gives a visible window' ($log -match 'host session 0' -and $log -match 'visible window' -and $seen -match '^session [1-9]') "$log`nwizard saw: $seen"
}
finally {
	Start-Sleep -Seconds 6
	Remove-Item -LiteralPath $work -Recurse -Force
}
Write-Host "$failed failed"
exit [int]($failed -gt 0)
