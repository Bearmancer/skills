#Requires -Version 7.0
#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Checks the skeleton in SKILL.md, the module, the verifier and open-wizard.ps1. Exits 0 only when every check passes.
.DESCRIPTION
    With -Installed it checks the newest installed module, the one that wizards
    import on this PC, in place of the module in this folder.

    Opens wizards from session 0, where a background agent host runs, and types
    into the visible one: a synthetic secret, never a real one. Needs a logged-on
    desktop. Leave the window that it opens alone.
#>
[Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSAvoidUsingWriteHost', '', Justification = 'Console check.')]
param([switch]$Installed)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$pwsh = Join-Path $PSHOME 'pwsh.exe'
$skeleton = [regex]::Match((Get-Content -LiteralPath (Join-Path (Split-Path $PSScriptRoot) 'SKILL.md') -Raw), '(?s)```powershell\r?\n(#Requires.*?)```').Groups[1].Value
$import = [regex]::Match($skeleton, '(?m)^Import-Module .+$').Value.Trim()
$module = $Installed ? (& $pwsh -NoProfile -Command "`$ErrorActionPreference = 'Stop'; $import; (Get-Module PsWizard).Path") : (Join-Path (Split-Path $PSScriptRoot) 'PsWizard.psm1')
if (-not $module) { throw 'No installed ps-wizard module found.' }
Write-Host "Module: $module"
$runs = Join-Path ([Environment]::GetFolderPath('Desktop')) 'ps-wizard'
$tag = "selfcheck-$([guid]::NewGuid().ToString('N').Substring(0, 8))"
$work = Join-Path ([IO.Path]::GetTempPath()) "$tag it's here"
[void](New-Item -ItemType Directory -Path $work)
$failed = 0

function Assert-Case([string]$Name, [scriptblock]$Check) {
	$detail = ''
	try { $ok = [bool](& $Check) } catch { $ok = $false; $detail = " :: $($_.Exception.Message)" }
	if (-not $ok) { $script:failed++ }
	Write-Host "$($ok ? 'PASS' : 'FAIL') $Name$detail"
}

function Get-Thrown([scriptblock]$Action) {
	try { [void](& $Action); '' } catch { $_.Exception.Message }
}

function New-TestWizard([string]$Name, [string]$Start, [string]$Body, [string]$OnError = '') {
	$file = Join-Path $work "$tag-$Name.ps1"
	@"
`$ErrorActionPreference = 'Stop'
Import-Module '$($module.Replace("'", "''"))' -Force
`$out = '$($file.Replace("'", "''")).txt'
`$code = 1
try {
	Start-WizardRun -Title '$Name' $Start
	$Body
	`$code = Complete-WizardRun
}
catch { $OnError; `$code = Complete-WizardFailure `$_ }
finally { Stop-WizardRun }
exit `$code
"@ | Set-Content -LiteralPath $file
	$file
}

function Start-InSessionZero([string]$Command, [string]$User = '') {
	$name = "$tag-$([guid]::NewGuid().ToString('N'))"
	$out = Join-Path $work "$name.txt"
	$quoted = $out.Replace("'", "''")
	$text = "$Command`n""host session `$((Get-Process -Id `$PID).SessionId) exit `$LASTEXITCODE"" | Out-File -LiteralPath '$quoted' -Append"
	$text = $text.Replace('__OUT__', $quoted)
	$encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($text))
	$principal = $User ? (New-ScheduledTaskPrincipal -UserId $User -LogonType ServiceAccount -RunLevel Highest) :
	(New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType S4U -RunLevel Highest)
	[void](Register-ScheduledTask -TaskName $name -Principal $principal -Action (New-ScheduledTaskAction -Execute $pwsh -Argument "-NoProfile -ExecutionPolicy Bypass -EncodedCommand $encoded"))
	Start-ScheduledTask -TaskName $name
	[pscustomobject]@{ Name = $name; Out = $out }
}

function Wait-InSessionZero($Task) {
	$deadline = (Get-Date).AddSeconds(120)
	do { Start-Sleep -Milliseconds 300; $log = (Test-Path -LiteralPath $Task.Out) ? [string](Get-Content -LiteralPath $Task.Out -Raw) : '' }
	while ($log -notmatch '(?m)^host session \d+ exit' -and (Get-Date) -lt $deadline)
	Stop-ScheduledTask -TaskName $Task.Name
	Unregister-ScheduledTask -TaskName $Task.Name -Confirm:$false
	$log
}

# Types into the console of a process: each text goes in once its prompt stands on the cursor's row.
$typist = @'
param([int]$Id, [string]$Plan)
Add-Type -Namespace Self -Name Con -MemberDefinition @"
[StructLayout(LayoutKind.Sequential)] public struct Key { public ushort Type, Pad; public int Down; public ushort Repeat, Vk, Scan, Char; public uint Ctl; }
[StructLayout(LayoutKind.Sequential)] public struct Info { public short W, H, X, Y; public ushort Attr; public short L, T, R, B, MaxW, MaxH; }
[DllImport("kernel32.dll")] public static extern bool FreeConsole();
[DllImport("kernel32.dll", SetLastError = true)] public static extern bool AttachConsole(uint id);
[DllImport("kernel32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr CreateFileW(string n, uint a, uint s, IntPtr p, uint c, uint f, IntPtr t);
[DllImport("kernel32.dll")] public static extern bool WriteConsoleInputW(IntPtr h, Key[] k, uint n, out uint w);
[DllImport("kernel32.dll")] public static extern bool GetConsoleScreenBufferInfo(IntPtr h, out Info i);
[DllImport("kernel32.dll", CharSet = CharSet.Unicode)] public static extern bool ReadConsoleOutputCharacterW(IntPtr h, System.Text.StringBuilder b, uint n, int at, out uint r);
public static string Row(IntPtr h) { Info i; uint r; GetConsoleScreenBufferInfo(h, out i); var b = new System.Text.StringBuilder(i.W + 1); ReadConsoleOutputCharacterW(h, b, (uint)i.W, i.Y << 16, out r); return b.ToString(); }
public static bool Type(IntPtr h, string s) { var k = new Key[s.Length * 2]; uint w; for (int i = 0; i < k.Length; i++) { char c = s[i / 2]; k[i].Type = 1; k[i].Down = 1 - i % 2; k[i].Repeat = 1; k[i].Char = c; if (c == '\r') k[i].Vk = 13; } return WriteConsoleInputW(h, k, (uint)k.Length, out w) && w == k.Length; }
"@
[void][Self.Con]::FreeConsole()
if (-not [Self.Con]::AttachConsole($Id)) { exit 90 }
$in = [Self.Con]::CreateFileW('CONIN$', 3221225472, 3, 0, 3, 0, 0)
$screen = [Self.Con]::CreateFileW('CONOUT$', 3221225472, 3, 0, 3, 0, 0)
$step = 0
foreach ($pair in Get-Content -LiteralPath $Plan -Raw | ConvertFrom-Json) {
	$step++
	$deadline = (Get-Date).AddSeconds(25)
	while (-not [Self.Con]::Row($screen).Contains($pair.wait)) { if ((Get-Date) -gt $deadline) { exit $step }; Start-Sleep -Milliseconds 100 }
	if (-not [Self.Con]::Type($in, $pair.type)) { exit 91 }
}
exit 0
'@

try {
	Write-Host '== Skeleton and verifier'
	function Test-Verifier([string]$Text) {
		$file = Join-Path $work 'verify.ps1'
		Set-Content -LiteralPath $file -Value $Text
		$lines = & "$PSScriptRoot\verify-wizard.ps1" -Path $file
		@($lines | Where-Object { $_ -match '^FAIL (.+?) ::' } | ForEach-Object { $Matches[1] })
	}
	Assert-Case 'the skeleton passes the verifier' { $skeleton -and -not (Test-Verifier $skeleton) }
	Assert-Case 'a helper function may take parameters' { -not (Test-Verifier $skeleton.Replace('$code = 1', "function Get-It {`nparam(`$X)`n`$X`n}`n`$code = 1")) }
	$last = "Invoke-WizardStep 'Verify'"
	foreach ($case in @(
			, @('no-comments', '$code = 1', "# note`n`$code = 1")
			, @('no-param-block', '$ErrorActionPreference', "param()`n`$ErrorActionPreference")
			, @('skeleton:errors-stop', '$ErrorActionPreference = ''Stop''', '')
			, @('skeleton:start-in-try', "try {", "Start-WizardRun -Title 'x' -Steps 3`ntry {")
			, @('step-count', $last, "$last`nInvoke-WizardStep 'More'")
			, @('goal-checks', 'Test-WizardGoal', 'Write-Output')
			, @('backup-present', 'Invoke-QuickBackup -Path', 'Remove-Item -LiteralPath')
			, @('pattern:Read-Host', $last, "$last`nRead-Host 'Name'")
			, @('pattern:Remove-Item wildcard', $last, "$last`nRemove-Item C:\x\*.log")
			, @('installs-registered', $last, "$last`nInvoke-NativeProcess `$winget -ArgumentList 'install', 'X.Y'")
			, @('installs-registered', $last, "$last`nInvoke-NativeProcess `$msi -ArgumentList @(`n'/qn'`n'/i'`n`$file`n)")
			, @('installs-registered', $last, "$last`nInvoke-NativeProcess `$uv -ArgumentList 'tool', 'install', 'x'")
			, @('installs-registered', $last, "$last`nInvoke-NativeProcess `$npm -ArgumentList 'install', '-g', 'x'")
			, @('unattended-asks-nothing', '-Steps 3', "-Steps 3 -Unattended`nWait-HumanAction 'Click'")
			, @('blocker-consent', $last, "$last`nClose-BlockingProcess -ProcessName 'x'")
			, @('secret:not-echoed', $last, "$last`nWrite-WizardStatus `"got `$apiToken`"")
			, @('path:required-exist', $last, "`$script:tool = 'C:\no such\a.exe'`nAssert-WizardPrerequisite -Path @(`$tool)`n$last")
			, @('path:required-exist', $last, "[string]`$tool = 'C:\no such\a.exe'`nAssert-WizardPrerequisite -Path @(`$script:tool)`n$last")
			, @('path:required-exist', 'Assert-WizardPrerequisite -Path @(', 'Assert-WizardPrerequisite -Path @(''C:\Program Files (x86)\no such'', ')
		)) {
		Assert-Case "the verifier fails $($case[0])" { $case[0] -in (Test-Verifier $skeleton.Replace($case[1], $case[2])) }
	}
	Assert-Case 'an install inside a project, or another program''s /i, needs no registration' { 'installs-registered' -notin (Test-Verifier $skeleton.Replace($last, "$last`nInvoke-NativeProcess `$npm -ArgumentList 'install'`nInvoke-NativeProcess `$uv -ArgumentList 'pip', 'install', 'x'`nInvoke-NativeProcess `$xcopy -ArgumentList 'C:\a', 'C:\b', '/i'")) }
	$fake = Join-Path $work 'home'
	$copies = '.claude\plugins\cache\bearmancer\bearmancer\9.9.9\skills', '.agents\skills' | ForEach-Object {
		[void](New-Item -ItemType Directory -Path "$fake\$_\ps-wizard" -Force)
		Copy-Item -LiteralPath $module -Destination "$fake\$_\ps-wizard" -PassThru
	}
	foreach ($new in $copies) {
		$copies | ForEach-Object { $_.LastWriteTime = (Get-Date).AddDays($_ -eq $new ? 0 : -1) }
		Assert-Case "the import line takes the newest module, in $($new.Directory.Parent.Parent.Name)" { (& $pwsh -NoProfile -Command "Set-Variable HOME '$($fake.Replace("'", "''"))' -Force; $import; (Get-Module PsWizard).Path") -eq $new.FullName }
	}

	Write-Host '== Module'
	$env:SELF_PAT = 'pat-value'; $env:SELF_URL = 'postgres://me:url-value@host/db'; $env:SELF_CMD = 'x --api-key cmd-value -File y'
	$path = $env:PATH
	$env:PATH += ';;'
	Import-Module $module -Force
	Assert-Case 'every exported function has a synopsis' { -not (Get-Command -Module PsWizard | Where-Object { (Get-Help $_.Name).Synopsis -match "^\s*$($_.Name)\s" }) }
	try { Start-WizardRun -Title 'Module checks' -Steps 1 -ScriptPath "$tag.ps1" -Unattended 6>$null }
	finally { $env:PATH = $path }
	$log = (Get-ChildItem -LiteralPath (Join-Path $runs $tag) -Recurse -Filter wizard.log).FullName
	Assert-Case 'the environment record is whole, with PATH ending in ;;' { (Get-Content -LiteralPath $log -Raw) -match '(?s)== Environment record begin.*== Process chain.*== Fixed drives.*== Environment record end' }
	Assert-Case 'the record masks secrets by name, in a URL and on a command line' {
		$text = Get-Content -LiteralPath $log -Raw
		$text -notmatch 'pat-value|url-value|cmd-value' -and $text -match 'SELF_URL=postgres://me:\*\*\*@host/db' -and $text -match 'SELF_CMD=x --api-key \*\*\* -File y'
	}
	Assert-Case 'a failed write throws' { (Get-Thrown { Write-PersistedValue -Key A -Value 1 -Sink File -Path "$work\no\dir.env" }) -and (Get-Thrown { Write-PersistedValue -Key A -Value 1 -Sink Registry -Path 'HKCU:\No\Such' }) }
	Assert-Case 'a file sink keeps its order and line endings' {
		[IO.File]::WriteAllText("$work\lf.env", "B=2`nA=0`nC=3`nA=9`n")
		[IO.File]::WriteAllText("$work\crlf.env", "B=2`r`nC=3")
		[IO.File]::WriteAllText("$work\empty.env", '')
		foreach ($name in 'lf', 'crlf', 'empty', 'new') { Write-PersistedValue -Key A -Value 1 -Sink File -Path "$work\$name.env" }
		$got = 'lf', 'crlf', 'empty', 'new' | ForEach-Object { [IO.File]::ReadAllText("$work\$_.env") }
		$want = "B=2`nA=1`nC=3`n", "B=2`r`nC=3`r`nA=1`r`n", "A=1`r`n", "A=1`r`n"
		if (Compare-Object $want $got -SyncWindow 0) { throw ($got | ConvertTo-Json -Compress) }
		$true
	}
	Assert-Case 'a file sink keeps the encoding, and refuses one it cannot read' {
		$text = "B=$([char]0xe9)`r`nA=1`r`n"
		foreach ($name in 'utf-8', 'utf-16', 'utf-16BE') {
			[IO.File]::WriteAllText("$work\enc.env", $text.Replace('A=1', 'A=0'), [Text.Encoding]::GetEncoding($name))
			Write-PersistedValue -Key A -Value 1 -Sink File -Path "$work\enc.env"
			$want = [Text.Encoding]::GetEncoding($name).GetPreamble() + [Text.Encoding]::GetEncoding($name).GetBytes($text)
			if ("$want" -ne "$([IO.File]::ReadAllBytes("$work\enc.env"))") { throw $name }
		}
		[IO.File]::WriteAllBytes("$work\ansi.env", [byte[]](66, 61, 233, 13, 10))
		(Get-Thrown { Write-PersistedValue -Key A -Value 1 -Sink File -Path "$work\ansi.env" }) -and (Get-Item -LiteralPath "$work\ansi.env").Length -eq 5
	}
	Assert-Case 'a number goes into the registry as a number' {
		$key = "HKCU:\Software\$tag"
		[void](New-Item -Path $key)
		Set-ItemProperty -LiteralPath $key -Name Old -Value '0'
		Set-ItemProperty -LiteralPath $key -Name Expand -Value '%TEMP%' -Type ExpandString
		try {
			Write-PersistedValue -Key Old -Value 1 -Sink Registry -Path $key
			Write-PersistedValue -Key Long -Value 1L -Sink Registry -Path $key
			foreach ($pair in @('KeepD', 0, 'DWord', 4294967295), @('KeepQ', 0, 'QWord', 1)) {
				Set-ItemProperty -LiteralPath $key -Name $pair[0] -Value $pair[1] -Type $pair[2]
				Write-PersistedValue -Key $pair[0] -Value $pair[3] -Sink Registry -Path $key
				if ((Get-ExistingValue -Key $pair[0] -Sink Registry -Path $key) -ne $pair[3]) { throw "$($pair[0]) reads back wrong" }
			}
			Write-PersistedValue -Key Expand -Value '%TMP%' -Sink Registry -Path $key
			Write-PersistedValue -Key N -Value 1 -Sink Registry -Path $key
			Write-PersistedValue -Key '(default)' -Value 'whole key' -Sink Registry -Path $key
			Write-PersistedValue -Key T -Value '1' -Sink Registry -Path $key
			$kinds = 'N', 'Old', 'Long', 'Expand', 'KeepD', 'KeepQ' |
				ForEach-Object { (Get-Item -LiteralPath $key).GetValueKind($_) }
			"$kinds" -eq 'DWord DWord QWord ExpandString DWord QWord' -and (Get-ExistingValue -Key '(default)' -Sink Registry -Path $key) -eq 'whole key' -and (Get-Item -LiteralPath $key).GetValueKind('T') -eq 'String'
		}
		finally { Remove-Item -LiteralPath $key }
	}
	Assert-Case 'a file sink writes to a hidden file, and a shorter text leaves no rest' {
		'A=a long old value' | Set-Content -LiteralPath "$work\hidden.env"
		(Get-Item -LiteralPath "$work\hidden.env").Attributes = 'Hidden'
		Write-PersistedValue -Key A -Value 1 -Sink File -Path "$work\hidden.env"
		[IO.File]::ReadAllText("$work\hidden.env") -eq "A=1`r`n"
	}
	Assert-Case 'an unattended run throws where it would ask' { (Get-Thrown { Wait-HumanAction 'Click' 6>$null }) -match 'started with -Unattended' }
	Assert-Case 'an existing value reads back, and none is $null' {
		(Get-ExistingValue -Key C -Sink File -Path "$work\lf.env") -eq '3' -and $null -eq (Get-ExistingValue -Key X -Sink File -Path "$work\lf.env") -and
		$null -eq (Get-ExistingValue -Key X -Sink File -Path "$work\none") -and $null -eq (Get-ExistingValue -Key X -Sink Registry -Path 'HKCU:\No\Such') -and
		(Get-ExistingValue -Key TEMP -Sink Registry -Path 'HKCU:\Environment')
	}
	Assert-Case 'the User value wins over Machine, as in a new process' {
		try {
			[Environment]::SetEnvironmentVariable($tag, 'machine', 'Machine')
			$first = Get-ExistingValue -Key $tag -Sink Environment
			Write-PersistedValue -Key $tag -Value (ConvertTo-SecureString 'user' -AsPlainText -Force) -Sink Environment
			$first -eq 'machine' -and (Get-ExistingValue -Key $tag -Sink Environment) -eq 'user'
		}
		finally { 'Machine', 'User' | ForEach-Object { [Environment]::SetEnvironmentVariable($tag, $null, $_) } }
	}
	Assert-Case 'a backup keeps both of two files with one name, and each export of a registry key' {
		foreach ($d in 'a', 'b') { [void](New-Item -ItemType Directory -Path "$work\$d"); "from $d" | Set-Content -LiteralPath "$work\$d\same.json" }
		$folder = Invoke-QuickBackup -Path "$work\a\same.json", "$work\b\same.json", "$work\a", 'HKCU:\Environment', "$work\none" 6>$null
		$kept = Get-ChildItem -LiteralPath $folder -Recurse -Filter same.json | Get-Content | Sort-Object
		[void](Invoke-QuickBackup -Path 'HKCU:\Environment' 6>$null)
		"$kept" -eq 'from a from a from b' -and @(Get-ChildItem -LiteralPath $folder -Recurse -Filter HKEY_CURRENT_USER_Environment.reg).Count -eq 2
	}
	$cmd = "$env:SystemRoot\System32\cmd.exe"
	Assert-Case 'a program returns its output and exit code' { $r = Invoke-NativeProcess $cmd -ArgumentList '/c', 'echo hi& exit 7' -CaptureOutput; $r.ExitCode -eq 7 -and $r.Output -eq "hi`r`n" }
	Assert-Case 'a child that keeps the output open does not hold the run' {
		$clock = [Diagnostics.Stopwatch]::StartNew()
		$r = Invoke-NativeProcess $cmd -ArgumentList '/c', 'echo hi& start /b ping -n 20 127.0.0.1' -CaptureOutput
		$r.Output -match '^hi' -and $clock.Elapsed.TotalSeconds -lt 10
	}
	Assert-Case 'captured output loses its byte-order mark' {
		[IO.File]::WriteAllText("$work\bom.txt", 'text', [Text.UTF8Encoding]::new($true))
		(Invoke-NativeProcess $cmd -ArgumentList '/c', 'type', "$work\bom.txt" -CaptureOutput).Output -eq 'text'
	}
	Copy-Item "$env:SystemRoot\System32\ping.exe" "$work\$tag.exe"
	Assert-Case 'a program past its limit is stopped with its children' {
		$thrown = Get-Thrown { Invoke-NativeProcess $cmd -ArgumentList '/c', "$tag.exe -n 60 127.0.0.1" -WorkingDirectory $work -TimeoutSeconds 2 -CaptureOutput }
		Start-Sleep -Seconds 1
		$thrown -match 'did not finish within 2 s' -and -not (Get-Process -Name $tag -ErrorAction Ignore)
	}
	Assert-Case 'a .ps1 shim is refused with the way out' { (Get-Thrown { Invoke-NativeProcess "$work\x.ps1" }) -match 'is a script, not a program' }
	Assert-Case 'a feature state is read, and a failed query throws' { (Get-OptionalFeatureState NetFx3) -match '^(En|Dis)abled' -and (Get-Thrown { Get-OptionalFeatureState NoSuchFeature }) -match 'failed for NoSuchFeature' }
	Assert-Case 'a blocker needs consent, then closes' {
		$blocker = Start-Process "$work\$tag.exe" -ArgumentList '-n 60 127.0.0.1' -PassThru -WindowStyle Hidden
		$refused = Get-Thrown { Close-BlockingProcess -ProcessName "$tag.exe" }
		Close-BlockingProcess -ProcessName "$tag.exe" -NoUnsavedWork
		$refused -match 'Close these apps first' -and $blocker.HasExited
	}
	Assert-Case 'a wizard does not close the app it runs under' { (Get-Thrown { Close-BlockingProcess -ProcessName pwsh -NoUnsavedWork -WhatIf }) -match 'runs under pwsh' }
	Assert-Case 'a wizard does not start under an app it changes' { (Get-Thrown { Assert-WizardPrerequisite -NotUnder 'pwsh.exe' }) -match 'started by pwsh' -and -not (Get-Thrown { Assert-WizardPrerequisite -NotUnder 'no-such-app' }) }
	Assert-Case 'logging never throws, even with the log out of reach' {
		$held = [IO.File]::Open($log, 'Open', 'ReadWrite', 'None')
		try { -not (Get-Thrown { Write-WizardLog 'x' 3>$null }) } finally { $held.Dispose() }
	}
	Assert-Case 'a goal passes only on exactly $true, and a failed goal makes the exit code 1' {
		Test-WizardGoal 'yes' { 'text'; $true } 6>$null
		$one = Complete-WizardRun 6>$null
		Test-WizardGoal 'text' { 'True' } 6>$null
		$one -eq 0 -and (Complete-WizardRun 6>$null) -eq 1
	}
	Assert-Case 'a failed run uninstalls newest first, and lists what it could not and the backup' {
		Register-InstalledSoftware -Name First -UninstallCommand "Add-Content -LiteralPath '$($work.Replace("'", "''"))\order.txt' 'first'"
		Register-InstalledSoftware -Name Broken -UninstallCommand 'Get-Item C:\no-such-thing'
		Register-InstalledSoftware -Name Windowed -UninstallCommand 'msiexec.exe /x "{00000000-0000-0000-0000-000000000001}" /qn'
		Register-InstalledSoftware -Name WindowedExit -UninstallCommand 'msiexec.exe /x "{00000000-0000-0000-0000-000000000001}" /qn; exit $LASTEXITCODE'
		Register-InstalledSoftware -Name InBlock -UninstallCommand 'if ($true) { msiexec.exe /x "{00000000-0000-0000-0000-000000000001}" /qn }  # note'
		Register-InstalledSoftware -Name Plain -UninstallCommand 'cmd.exe /c exit 5; exit $LASTEXITCODE'
		[void](New-Item -ItemType Directory -Path "$work\left\one", "$work\left\two" -Force)
		$left = "$work\left".Replace("'", "''")
		Register-InstalledSoftware -Name Nested -UninstallCommand "Remove-Item -LiteralPath `"`$(Join-Path '$left' one)`"; Get-ChildItem -LiteralPath '$left' | Where-Object { Test-Path -LiteralPath `$_.FullName } | Remove-Item"
		Register-InstalledSoftware -Name Last -UninstallCommand "Add-Content -LiteralPath '$($work.Replace("'", "''"))\order.txt' 'last'"
		$code = try { throw 'boom' } catch { Complete-WizardFailure $_ 6>$null }
		$text = Get-Content -LiteralPath $log -Raw
		$code -eq 1 -and -not (Get-ChildItem -LiteralPath "$work\left") -and "$(Get-Content -LiteralPath "$work\order.txt")" -eq 'last first' -and $text -match 'Do by hand: Uninstall Broken' -and $text -match 'Do by hand: Uninstall Windowed \(exit 1605\)' -and $text -match 'Do by hand: Uninstall WindowedExit \(exit 1605\)' -and
		$text -match 'Do by hand: Uninstall InBlock \(exit 1605\)' -and $text -match 'Do by hand: Uninstall Plain \(exit 5\)' -and $text -match 'INFO: Backup: '
	}
	Stop-WizardRun

	Write-Host '== Launches from session 0'
	$secret = "SELF-$([guid]::NewGuid().ToString('N'))"
	$refused = New-TestWizard 'refused' '-Steps 1' '"ran" | Set-Content -LiteralPath $out' '"$_" | Set-Content -LiteralPath $out'
	$unattended = New-TestWizard 'unattended' '-Steps 1 -Unattended' '"session $((Get-Process -Id $PID).SessionId) as $([Environment]::UserName)" | Set-Content -LiteralPath $out; Test-WizardGoal ''ran'' { $true }'
	$system = New-TestWizard 'system' '-Steps 1 -Unattended' '"session $((Get-Process -Id $PID).SessionId) as $([Environment]::UserName)" | Set-Content -LiteralPath $out; Test-WizardGoal ''ran'' { $true }'
	$fails = New-TestWizard 'fails' '-Steps 1 -Unattended' 'throw ''boom'''
	$early = Join-Path $work "$tag-early.ps1"
	"#Requires -Version 99`n'never'" | Set-Content -LiteralPath $early
	$typed = New-TestWizard 'typed' '-Steps 1' @'
Invoke-WizardStep 'Type'
	[Console]::Write('early key: '); while (-not [Console]::KeyAvailable) { Start-Sleep -Milliseconds 100 }
	Wait-HumanAction 'Do it'
	$plain = Read-PlainValue 'Plain value'
	Write-PersistedValue -Key SECRET -Value (Read-SecretValue 'Secret value' -Name SECRET) -Sink File -Path $out
	Test-WizardGoal 'typed' { $plain -eq 'plain-typed-value' }
'@
	$open = "& '$pwsh' -NoProfile -ExecutionPolicy Bypass -File '$($PSScriptRoot.Replace("'", "''"))\open-wizard.ps1' '{0}' *>&1 | Out-File -LiteralPath '__OUT__' -Append"
	$direct = "& '$pwsh' -NoProfile -ExecutionPolicy Bypass -File '{0}'"
	# The two run directly open no window, so they run beside the rest. Those that open one go one at a time: windows
	# that open together on a busy machine can each take longer than open-wizard.ps1 waits.
	$beside = @{
		refused    = Start-InSessionZero ($direct -f $refused.Replace("'", "''"))
		unattended = Start-InSessionZero ($direct -f $unattended.Replace("'", "''"))
	}
	$logs = @{
		system = Wait-InSessionZero (Start-InSessionZero ($open -f $system.Replace("'", "''")) 'SYSTEM')
		fails  = Wait-InSessionZero (Start-InSessionZero ($open -f $fails.Replace("'", "''")))
		early  = Wait-InSessionZero (Start-InSessionZero ($open -f $early.Replace("'", "''")))
	}
	foreach ($name in $beside.Keys) { $logs[$name] = Wait-InSessionZero $beside[$name] }
	function Get-Said([string]$File) { (Test-Path -LiteralPath "$File.txt") ? [string](Get-Content -LiteralPath "$File.txt" -Raw) : '' }
	Assert-Case 'a wizard that needs a person is refused there and ends by itself' { $logs.refused -match 'host session 0 exit 1' -and (Get-Said $refused) -match 'nobody can see' ? $true : $(throw "$($logs.refused) $(Get-Said $refused)") }
	Assert-Case 'an unattended one runs there' { $logs.unattended -match 'host session 0 exit 0' -and (Get-Said $unattended) -match '^session 0' ? $true : $(throw "$($logs.unattended) $(Get-Said $unattended)") }
	Assert-Case 'open-wizard.ps1 run by SYSTEM reaches the desktop as its user' { $logs.system -match 'finished, exit 0' -and (Get-Said $system) -match "^session [1-9]\d* as $([regex]::Escape([Environment]::UserName))" ? $true : $(throw "$($logs.system) $(Get-Said $system)") }
	Assert-Case 'open-wizard.ps1 reports a wizard that fails at once' { $logs.fails -match 'exited at once with code 1' -and $logs.fails -match 'exit 1' ? $true : $(throw $logs.fails) }
	Assert-Case 'open-wizard.ps1 passes on the error of one that never started' { $logs.early -match 'exited at once with code 1' -and ($logs.early -replace '\s') -match '#requires' ? $true : $(throw $logs.early) }

	$opened = Wait-InSessionZero (Start-InSessionZero ($open -f $typed.Replace("'", "''")))
	Assert-Case 'open-wizard.ps1 gives a visible window' { $opened -match 'visible window: pid \d+, session [1-9]' -and $opened -match 'running' ? $true : $(throw $opened) }
	if ($opened -match 'visible window: pid (\d+)') {
		$id = [int]$Matches[1]
		$typistFile = Join-Path $work 'typist.ps1'
		Set-Content -LiteralPath $typistFile -Value $typist
		$planFile = Join-Path $work 'plan.json'
		@(
			@{ wait = 'early key'; type = "`r" }
			@{ wait = 'Press ENTER only after'; type = "`r" }
			@{ wait = 'Plain value'; type = "plain-typed-value`r" }
			@{ wait = 'Secret value'; type = "$secret`r" }
			@{ wait = 'Press ENTER to close'; type = "`r" }
		) | ConvertTo-Json | Set-Content -LiteralPath $planFile
		$window = Get-Process -Id $id
		$hand = Start-Process $pwsh -ArgumentList '-NoProfile', '-File', "`"$typistFile`"", '-Id', $id, '-Plan', "`"$planFile`"" -PassThru -WindowStyle Hidden
		if (-not $hand.WaitForExit(90000)) { $hand.Kill() }
		Assert-Case 'every prompt waits for its own key, and ENTER closes the window' { $hand.ExitCode -eq 0 -and $window.WaitForExit(10000) ? $true : $(throw "typist exit $($hand.ExitCode)") }
		$run = (Get-ChildItem -LiteralPath (Join-Path $runs "$tag-typed") -Directory | Select-Object -First 1).FullName
		Assert-Case 'the run passes and the secret reaches its sink' { (Get-Content -LiteralPath "$run\wizard.log" -Raw) -match 'done, all 1 checks passed' -and (Get-Said $typed) -match "SECRET=$secret" }
		foreach ($file in 'wizard.log', 'transcript.log') { Assert-Case "no typed value is in $file" { $text = Get-Content -LiteralPath "$run\$file" -Raw; $text.Contains('Do it') -and -not $text.Contains($secret) -and -not $text.Contains('plain-typed-value') } }
		Assert-Case 'no typed value is in the PSReadLine history' {
			$history = Join-Path $env:APPDATA 'Microsoft\Windows\PowerShell\PSReadLine'
			-not (Get-ChildItem -Path $history -Filter *_history.txt -ErrorAction Ignore | Select-String -SimpleMatch $secret, 'plain-typed-value')
		}
		if (-not $window.HasExited) { $window.Kill($true) }
	}
}
finally {
	Remove-Item Env:SELF_PAT, Env:SELF_URL, Env:SELF_CMD -ErrorAction Ignore
	Get-ChildItem -LiteralPath $runs -Filter "$tag*" -ErrorAction Ignore | Remove-Item -Recurse -Force
	Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction Ignore
}
Write-Host "$failed failed"
exit [int]($failed -gt 0)
