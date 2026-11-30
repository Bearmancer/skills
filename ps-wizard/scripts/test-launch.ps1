#Requires -Version 7.0
<#
.SYNOPSIS
    Smoke test: launches a generated secret-bearing wizard through the .ps1 open verb, types a synthetic value at the hidden prompt, and asserts completion plus the #348 no-trace checks (value absent from wizard.log, transcript.log and PSReadLine history, present only in the file sink).
#>
$ErrorActionPreference = 'Stop'
$desktop = [Environment]::GetFolderPath('Desktop')
$runbase = Join-Path $desktop 'ps-wizard\ps-wizard-smoke-wizard'
$wizard = "$env:TEMP\ps-wizard-smoke-wizard.ps1"
$sink = "$env:TEMP\ps-wizard-smoke-sink.txt"
$dummy = "SMR-$([guid]::NewGuid().ToString('N').Substring(0,12))"
$body = @'
#Requires -Version 7.0
#Requires -RunAsAdministrator
Import-Module "$HOME\.agents\skills\ps-wizard\PsWizard.psm1" -Force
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
Invoke-Item $wizard
$pid2 = $null
$deadline = (Get-Date).AddSeconds(30)
while (-not $pid2 -and (Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 300
    $pid2 = @(Get-CimInstance Win32_Process -Filter "Name like 'pwsh%'" | Where-Object { $_.CommandLine -match 'ps-wizard-smoke-wizard' } | Select-Object -First 1 -ExpandProperty ProcessId)
}
$typed = $false
$deadline = (Get-Date).AddSeconds(60)
while (-not $typed -and (Get-Date) -lt $deadline) {
    $logs = @(Get-ChildItem $runbase -Recurse -Filter wizard.log -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -gt $start })
    $prompted = @($logs | Where-Object { (Get-Content $_.FullName -Raw) -match ': Secret' } | Select-Object -First 1).Count -gt 0
    if ($prompted -and $pid2) {
        $wsh = New-Object -ComObject WScript.Shell
        $deadline2 = (Get-Date).AddSeconds(20)
        while (-not $typed -and (Get-Date) -lt $deadline2) {
            $typed = $wsh.AppActivate([int]$pid2)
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
        Where-Object { $_.LastWriteTime -gt $start -and (Get-Content $_.FullName -Raw) -match 'done, all \d+ checks passed' } | Select-Object -First 1)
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
    -not $Path -or -not (Test-Path -LiteralPath $Path) -or ($dummy -notin @(Get-Content -LiteralPath $Path))
}
$persisted = (Test-Path -LiteralPath $sink) -and ($dummy -in @(Get-Content -LiteralPath $sink))
$checks = @(
    @{ Name = 'smoke-launch'; Ok = [bool]$done; Detail = "run dir: $runDir, done line found: $([bool]$done)" }
    @{ Name = 'no-trace wizard.log'; Ok = ($done -and (Test-NoTrace (Join-Path $runDir 'wizard.log'))); Detail = "$runDir\wizard.log" }
    @{ Name = 'no-trace transcript.log'; Ok = ($done -and (Test-NoTrace (Join-Path $runDir 'transcript.log'))); Detail = "$runDir\transcript.log" }
    @{ Name = 'no-trace PSReadLine history'; Ok = (Test-NoTrace (Get-PSReadLineOption).HistorySavePath); Detail = 'current user history' }
    @{ Name = 'secret persisted'; Ok = [bool]$done -and $persisted; Detail = "sink holds dummy: $persisted" }
    @{ Name = 'keys sent to wizard'; Ok = $typed; Detail = 'AppActivate and SendKeys reached the wizard window' }
)
$pass = $true
foreach ($c in $checks) {
    if ($c.Ok) { Write-Output "PASS $($c.Name) :: $($c.Detail)" } else { Write-Output "FAIL $($c.Name) :: $($c.Detail)"; $pass = $false }
}
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'ps-wizard-smoke-wizard' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
if ($runDir) { Remove-Item -Recurse -Force -LiteralPath $runDir -ErrorAction SilentlyContinue }
Remove-Item -Force -LiteralPath $wizard, $sink -ErrorAction SilentlyContinue
exit $pass ? 0 : 1
