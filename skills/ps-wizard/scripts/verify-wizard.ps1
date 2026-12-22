#Requires -Version 7.0
<#
.SYNOPSIS
    Checks a wizard's text against every rule of the skill that text can show.
.DESCRIPTION
    Prints one PASS, FAIL or SKIP line per check and exits 1 when any check
    fails. It reads the wizard and never runs it.
.PARAMETER Path
    The wizard to check.
.EXAMPLE
    pwsh -File verify-wizard.ps1 -Path C:\path\to\wizard.ps1
#>
[CmdletBinding()]
param([Parameter(Mandatory)][string]$Path)

$ErrorActionPreference = 'Stop'
$failures = @()

function Add-Result {
	param([string]$Name, [bool]$Ok, [string]$Detail)
	if ($Ok) { Write-Output "PASS $Name" }
	else {
		Write-Output "FAIL $Name :: $Detail"
		$script:failures += "$Name :: $Detail"
	}
}

if (-not (Test-Path -LiteralPath $Path)) {
	Write-Output "FAIL file :: missing $Path"
	exit 1
}
$text = Get-Content -LiteralPath $Path -Raw
$lines = @($text -split "`r?`n")

$tokens = $null
$parseErrors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseInput($text, [ref]$tokens, [ref]$parseErrors)
Add-Result 'parse' (@($parseErrors).Count -eq 0) (($parseErrors | ForEach-Object { "L$($_.Extent.StartLineNumber) $($_.Message)" }) -join '; ')

if (-not (Get-Command Invoke-ScriptAnalyzer -ErrorAction SilentlyContinue)) { Import-Module PSScriptAnalyzer }
$findings = @(Invoke-ScriptAnalyzer -Path $Path -Severity Warning, Error, ParseError)
Add-Result 'analyzer' ($findings.Count -eq 0) (($findings | ForEach-Object { "L$($_.Line) $($_.RuleName)" }) -join '; ')

$comments = @($tokens | Where-Object { $_.Kind -eq 'Comment' -and $_.Text -notmatch '^#Requires\s' })
Add-Result 'no-comments' ($comments.Count -eq 0) ("comment(s) at line(s) " + (($comments | ForEach-Object { $_.Extent.StartLineNumber }) -join ','))

Add-Result 'requires-pwsh7' ($text -match '#Requires\s+-Version\s+7') 'missing #Requires -Version 7.0'
Add-Result 'requires-admin' ($text -match '#Requires\s+-RunAsAdministrator') 'missing #Requires -RunAsAdministrator'
Add-Result 'module-import' ($text -match 'Import-Module\s+[^\r\n]*PsWizard\.psm1') 'missing Import-Module of PsWizard.psm1'

Add-Result 'skeleton:errors-stop' ($text -match "(?m)^\s*\`$ErrorActionPreference\s*=\s*'Stop'") 'missing $ErrorActionPreference = ''Stop'': a failed step would only print, and the next one would run'

foreach ($call in 'Start-WizardRun', 'Complete-WizardRun', 'Complete-WizardFailure', 'Stop-WizardRun') {
	Add-Result "skeleton:$call" ($text -match [regex]::Escape($call)) "no $call call"
}
$commands = @($ast.FindAll({ $args[0] -is [System.Management.Automation.Language.CommandAst] }, $true))
function Test-InTry($Node) {
	for ($up = $Node.Parent; $up; $up = $up.Parent) { if ($up -is [System.Management.Automation.Language.TryStatementAst]) { return $true } }
	$false
}
$outside = @($commands | Where-Object { $_.GetCommandName() -eq 'Start-WizardRun' -and -not (Test-InTry $_) })
Add-Result 'skeleton:start-in-try' ($outside.Count -eq 0) 'Start-WizardRun stands outside the try, so its refusal closes the window unread'
Add-Result 'skeleton:exit' ($text -match '(?m)^\s*exit\s+\$') 'no exit with the returned code'

Add-Result 'no-param-block' (-not $ast.ParamBlock) 'a wizard exposes no parameters'

$steps = [regex]::Match($text, 'Start-WizardRun[^\r\n]*-Steps\s+(\d+)')
$stepCalls = @([regex]::Matches($text, 'Invoke-WizardStep\s')).Count
if ($steps.Success) {
	Add-Result 'step-count' ([int]$steps.Groups[1].Value -eq $stepCalls) "-Steps says $($steps.Groups[1].Value), the file has $stepCalls Invoke-WizardStep calls"
}
else { Add-Result 'step-count' $false 'Start-WizardRun has no literal -Steps count' }

Add-Result 'goal-checks' ($text -match 'Test-WizardGoal\s') 'no Test-WizardGoal call'

$patterns = [ordered]@{
	'Write-Error'           = 'Write-Error'
	'Select-Object -Unique' = 'Select-Object\s+-Unique'
	'SilentlyContinue'      = 'SilentlyContinue'
	'Start-Process -Wait'   = 'Start-Process[^|\r\n]*-Wait'
	'setx'                  = '\bsetx\b'
	'Remove-Item wildcard'  = 'Remove-Item[^\r\n|;]*(-Include|-Filter|\*)'
	'extra suppression'     = 'SuppressMessageAttribute'
	'negative state check'  = "-ne\s+'(Enabled|Disabled)'"
	'powershell 5.1'        = '\bpowershell\.exe\b|-UseWindowsPowerShell'
	'Confirm-Choice'        = '\bConfirm-Choice\b'
	'Read-Host'             = '\bRead-Host\b'
}
foreach ($name in $patterns.Keys) {
	$hitLines = @(for ($i = 0; $i -lt $lines.Count; $i++) { if ($lines[$i] -match $patterns[$name]) { $i + 1 } })
	Add-Result "pattern:$name" ($hitLines.Count -eq 0) ("line(s) " + ($hitLines -join ','))
}

$installCalls = @([regex]::Matches($text, '(?i)\b(winget\s+install|Install-Module|Install-Package|npm\s+i(nstall)?\s+-g|bun\s+(add|install)\s+-g)\b')).Count
foreach ($command in $commands | Where-Object { $_.GetCommandName() -eq 'Invoke-NativeProcess' }) {
	$words = @($command.FindAll({ $args[0] -is [System.Management.Automation.Language.StringConstantExpressionAst] }, $true).Value)
	$machineWide = $command.Extent.Text -match '(winget|choco|scoop)' -or $words -match '^(-g|--global|tool)$'
	if (($command.Extent.Text -match 'msi' -and $words -match '^(/i|/package)$') -or ($machineWide -and $words -match '^(install|add)$')) { $installCalls++ }
}
$registerCalls = @([regex]::Matches($text, 'Register-InstalledSoftware\s')).Count
if ($installCalls -gt 0) {
	Add-Result 'installs-registered' ($registerCalls -ge $installCalls) "$installCalls install command(s), $registerCalls Register-InstalledSoftware call(s)"
}
else { Write-Output 'SKIP installs-registered :: no install recognised' }

if ($text -match 'Start-WizardRun[^\r\n]*-Unattended') {
	Add-Result 'unattended-asks-nothing' ($text -notmatch '\b(Wait-HumanAction|Read-PlainValue|Read-SecretValue)\b') 'an -Unattended run stops with an error where it asks a person'
}

if ($text -match 'Write-PersistedValue\s|Remove-Item\s') {
	Add-Result 'backup-present' ($text -match 'Invoke-QuickBackup\s') 'the wizard writes or deletes but never backs up'
}
else { Write-Output 'SKIP backup-present :: no writes or deletes found' }

$closeCalls = @([regex]::Matches($text, 'Close-BlockingProcess[^\r\n]*'))
$unconsented = @($closeCalls | Where-Object { $_.Value -notmatch '-NoUnsavedWork|-AllowUnsavedWorkLoss' })
if ($closeCalls.Count -gt 0) {
	Add-Result 'blocker-consent' ($unconsented.Count -eq 0) 'Close-BlockingProcess without -NoUnsavedWork or -AllowUnsavedWorkLoss'
}
else { Write-Output 'SKIP blocker-consent :: no Close-BlockingProcess call' }

$relativeLaunches = @()
$bunxLaunches = @()
$secretEcho = @()
for ($i = 0; $i -lt $lines.Count; $i++) {
	if ($lines[$i] -match 'Write-(WizardStatus|WizardLog|Host|Verbose|Warning|Output)\s[^\r\n]*\$(?:\w*(?:Token|Secret|Password|ApiKey)\w*)') { $secretEcho += ($i + 1) }
	if ($lines[$i] -notmatch 'Invoke-NativeProcess') { continue }
	$m = [regex]::Match($lines[$i], 'Invoke-NativeProcess\s+(?:-FilePath\s+)?(\S+)')
	if ($m.Success -and $m.Groups[1].Value -match "^'(?![A-Za-z]:)") { $relativeLaunches += ($i + 1) }
	if ($lines[$i] -match '\.bunx') { $bunxLaunches += ($i + 1) }
}
Add-Result 'launch:absolute-literal' ($relativeLaunches.Count -eq 0) ("non-drive literal launch path at line(s) " + ($relativeLaunches -join ',') + '; pass a resolved variable instead')
Add-Result 'launch:no-bunx' ($bunxLaunches.Count -eq 0) ("a .bunx launcher at line(s) " + ($bunxLaunches -join ',') + '; start the .exe')
Add-Result 'secret:not-echoed' ($secretEcho.Count -eq 0) ("a secret-named variable reaches output at line(s) " + ($secretEcho -join ','))

$pathMap = @{}
foreach ($node in $ast.FindAll({ $args[0] -is [System.Management.Automation.Language.AssignmentStatementAst] }, $true)) {
	$value = $node.Right.Find({ $args[0] -is [System.Management.Automation.Language.StringConstantExpressionAst] }, $false)
	if ($value -and $value.Extent.Text -eq $node.Right.Extent.Text) { $pathMap[($node.Left.Extent.Text -replace '^.*\$(\w+:)?')] = $value.Value }
}
$required = @(foreach ($command in $commands | Where-Object { $_.GetCommandName() -eq 'Assert-WizardPrerequisite' }) {
		foreach ($node in $command.FindAll({ $true }, $true)) {
			if ($node -is [System.Management.Automation.Language.StringConstantExpressionAst]) { $node.Value }
			elseif ($node -is [System.Management.Automation.Language.VariableExpressionAst]) { $pathMap[($node.Extent.Text -replace '^.*\$(\w+:)?')] }
		}
	}) | Where-Object { $_ -match '^[A-Za-z]:\\' }
$missingPaths = @($required | Sort-Object -Unique | Where-Object { -not (Test-Path -LiteralPath $_) })
Add-Result 'path:required-exist' ($missingPaths.Count -eq 0) ("missing literal path(s): " + ($missingPaths -join ' | '))
Write-Output "INFO required literal paths checked: $(@($required | Sort-Object -Unique).Count)"

if ($failures.Count -gt 0) {
	Write-Output "RESULT $($failures.Count) check(s) failed"
	exit 1
}
Write-Output 'RESULT all checks passed'
exit 0
