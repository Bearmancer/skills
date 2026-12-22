# bugs in the module, run through a wizard-shaped script
$t = Join-Path $env:TEMP 'pw'; [void](New-Item -ItemType Directory $t -Force)
$module = (Resolve-Path "$PSScriptRoot\..\skills\ps-wizard\PsWizard.psm1").Path
function Run([string]$Name, [string]$Body, [int]$Limit = 60) {
	"`n=== $Name"
	$f = Join-Path $t "$Name.ps1"
	"Import-Module '$module' -Force`n`$t = '$t'`n$Body" | Set-Content $f
	$p = Start-Process pwsh -ArgumentList '-NoProfile', '-File', $f -PassThru -WindowStyle Hidden -RedirectStandardOutput "$f.out" -RedirectStandardError "$f.err"
	$null = $p.Handle; $sw = [Diagnostics.Stopwatch]::StartNew()
	if (-not $p.WaitForExit($Limit * 1000)) { taskkill /PID $p.Id /T /F | Out-Null; "TIMEOUT after $Limit s" }
	"exit $($p.ExitCode) in $([int]$sw.Elapsed.TotalSeconds) s"
	(Get-Content "$f.out" | Where-Object { $_ -match '^(R:|Check|Failed|Could|Do by|Backup|Log)' }) -join "`n"
	(Get-Content "$f.err" | Select-Object -First 12) -join "`n"
}
Run 'path-empty' '$env:PATH += ";;"; $null = Start-WizardRun -Title T -Steps 1 -Unattended; "R: continued"'
Run 'write-fails' '$null = Start-WizardRun -Title T -Steps 1 -Unattended; try { Write-PersistedValue -Key A -Value 1 -Sink File -Path "$t\no\such\dir.env"; "R: no error thrown" } catch { "R: threw $_" }; try { Write-PersistedValue -Key A -Value 1 -Sink Registry -Path "HKCU:\No\Such"; "R: reg no error thrown" } catch { "R: threw $_" }'
Run 'machine-over-user' '[Environment]::SetEnvironmentVariable("PWT","machine","Machine"); [Environment]::SetEnvironmentVariable("PWT","user","User"); "R: Get-ExistingValue says $(Get-ExistingValue -Key PWT -Sink Environment); a new process sees user"; [Environment]::SetEnvironmentVariable("PWT",$null,"Machine"); [Environment]::SetEnvironmentVariable("PWT",$null,"User")'
Run 'backup-collision' '$null = Start-WizardRun -Title T -Steps 1 -Unattended; "a","b" | % { [void](New-Item -ItemType Directory "$t\$_" -Force); "from $_" | Set-Content "$t\$_\config.json" }; $b = Invoke-QuickBackup -Path "$t\a\config.json","$t\b\config.json"; Get-ChildItem $b -Recurse -File | % { "R: $($_.Name) = $(Get-Content $_)" }'
Run 'grandchild-pipe' '$null = Start-WizardRun -Title T -Steps 1 -Unattended; $sw=[Diagnostics.Stopwatch]::StartNew(); try { $r = Invoke-NativeProcess "$env:SystemRoot\System32\cmd.exe" -ArgumentList "/c","start /b ping -n 40 127.0.0.1" -TimeoutSeconds 5 -CaptureOutput; "R: returned after $([int]$sw.Elapsed.TotalSeconds) s with a 5 s limit" } catch { "R: threw after $([int]$sw.Elapsed.TotalSeconds) s: $_" }' 90
Run 'uninstall-cmdlet-fails' '$null = Start-WizardRun -Title T -Steps 1 -Unattended; Register-InstalledSoftware -Name X -UninstallCommand "Get-Item C:\no-such-thing"; Register-InstalledSoftware -Name Y -UninstallCommand "cmd /c exit 5"; try { throw "boom" } catch { "R: code $(Complete-WizardFailure $_)" }; "R: log: " + ((Get-Content (Get-ChildItem "$([Environment]::GetFolderPath("Desktop"))\ps-wizard\uninstall-cmdlet-fails" -Recurse -Filter wizard.log).FullName | Select-String Uninstalled) -join "|")'
Run 'empty-file-sink' '$null = Start-WizardRun -Title T -Steps 1 -Unattended; [void](New-Item "$t\e.env" -Force); try { Write-PersistedValue -Key A -Value 1 -Sink File -Path "$t\e.env"; "R: " + [IO.File]::ReadAllText("$t\e.env").Replace("`r","\r").Replace("`n","\n") } catch { "R: threw $_" }; [IO.File]::WriteAllText("$t\lf.env","B=2`nA=0`nC=3`n"); Write-PersistedValue -Key A -Value 1 -Sink File -Path "$t\lf.env"; "R: " + [IO.File]::ReadAllText("$t\lf.env").Replace("`r","\r").Replace("`n","\n")'
Run 'missing-existing' '"R: [$(Get-ExistingValue -Key A -Sink File -Path "$t\nofile")] [$(Get-ExistingValue -Key A -Sink Registry -Path "HKCU:\No")]"'
Run 'ps1-target' '"exit 0" | Set-Content "$t\x.ps1"; $null = Start-WizardRun -Title T -Steps 1 -Unattended; try { Invoke-NativeProcess "$t\x.ps1" } catch { "R: threw $_" }'
Run 'nonterminating-step' '$code = Start-WizardRun -Title T -Steps 1 -Unattended; try { Copy-Item "$t\nope" "$t\x"; "R: step went on after a failed Copy-Item"; $code = 0 } catch { $code = Complete-WizardFailure $_ } finally { Stop-WizardRun }; exit $code'
Run 'secrets-in-record' '$env:DATABASE_URL="postgres://me:hunter2@h/db"; $env:GH_PAT="patvalue1"; $env:DB_PWD="pwdvalue1"; $null = Start-WizardRun -Title T -Steps 1 -Unattended; "R: " + ((Get-WizardEnvironmentRecord | Select-String "hunter2|patvalue1|pwdvalue1") -join "|")'
Run 'timeout' '$null = Start-WizardRun -Title T -Steps 1 -Unattended; try { Invoke-NativeProcess "$env:SystemRoot\System32\ping.exe" -ArgumentList "-n","60","127.0.0.1" -TimeoutSeconds 3 -CaptureOutput } catch { "R: threw $_" }'
Run 'dism' '$null = Start-WizardRun -Title T -Steps 1 -Unattended; "R: " + (Get-OptionalFeatureState NetFx3); try { Get-OptionalFeatureState NoSuch } catch { "R: threw $_" }'
Run 'regbackup' '$null = Start-WizardRun -Title T -Steps 1 -Unattended; $b = Invoke-QuickBackup -Path "HKCU:\Environment"; Get-ChildItem $b | % { "R: $($_.Name) $($_.Length)" }'
