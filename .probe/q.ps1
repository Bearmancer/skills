$W = Join-Path $env:RUNNER_TEMP ("q" + $PSVersionTable.PSVersion.Major); New-Item -ItemType Directory -Force $W |
	Out-Null; Set-Location $W
"### PS $($PSVersionTable.PSVersion) out=$([Console]::OutputEncoding.WebName) in=$([Console]::InputEncoding.WebName) OE=$($OutputEncoding.WebName)"
$enc = New-Object System.Text.UTF8Encoding $false
[IO.File]::WriteAllText("$W\argv.py", "import sys`nprint(len(sys.argv)-1, ascii(sys.argv[1:]))`n", $enc)
[IO.File]::WriteAllText("$W\viapy.cmd", "@python `"%~dp0argv.py`" %*`r`n", $enc)
function P($n, [scriptblock]$b) { "--- $n"; try { & $b 2>&1 | Out-String -Width 220 | ForEach-Object { $_.TrimEnd() } } catch { "THROWN: $($_.FullyQualifiedErrorId) :: $($_.Exception.Message)" } }
P 'shim fixes' {
	'dq-wrapped amp'; .\viapy.cmd '"q=a&sort=b"'
	'dq-wrapped pipe'; .\viapy.cmd '"a|b"'
	'dq-wrapped inner bs-escaped'; .\viapy.cmd '".n+\"|\"+.s"'
	'space amp'; .\viapy.cmd 'q=a&sort=b c'
	if ($PSVersionTable.PSVersion.Major -ge 7) { $PSNativeCommandArgumentPassing = 'Standard'; 'Standard amp'; .\viapy.cmd 'q=a&sort=b'; 'Standard quotes'; .\viapy.cmd 'a "b" c' }
}
P 'exe fixes' { 'bs-escaped'; python argv.py '.n+\"|\"+.s'; 'bs-escaped sp'; python argv.py 'a \"b\" c' }
P 'az' { az version --query '"keys(@)[?@==''azure-cli'']"' -o tsv; az version --query "keys(@)[?@ == 'azure-cli']" -o tsv; az version --query "keys(@)[?@=='azure-cli']" -o tsv }
P 'mojibake' { $env:PYTHONUTF8 = 1; $x = python -c "print(chr(0xe9)+chr(0x2192))"; ($x.ToCharArray() | ForEach-Object { '{0:x4}' -f [int]$_ }) -join ' '; $o = [Console]::OutputEncoding; [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false; $x = python -c "print(chr(0xe9)+chr(0x2192))"; ($x.ToCharArray() | ForEach-Object { '{0:x4}' -f [int]$_ }) -join ' '; [Console]::OutputEncoding = $o; Remove-Item Env:PYTHONUTF8 }
P 'brackets' { [IO.File]::WriteAllText("$W\b[1].txt", 'x'); "TP $(Test-Path 'b[1].txt')"; "GC [$(Get-Content 'b[1].txt')]"; "GCL [$(Get-Content -LiteralPath 'b[1].txt')]"; Remove-Item 'b[1].txt'; "after rm: $(Test-Path -LiteralPath 'b[1].txt')" }
P 'document mid pipeline' { [IO.File]::WriteAllText("$W\doc.txt", 'x'); [IO.File]::WriteAllText("$W\noext", 'x'); try { '1' | .\doc.txt | Out-String } catch { "A $($_.FullyQualifiedErrorId) $($_.Exception.Message)" }; try { '1' | .\noext | Out-String } catch { "B $($_.FullyQualifiedErrorId) $($_.Exception.Message)" } }
P 'port owner' { $l = New-Object Net.Sockets.TcpListener ([Net.IPAddress]::Loopback, 45871); $l.Start(); Get-NetTCPConnection -LocalPort 45871 -State Listen | Select-Object LocalPort, OwningProcess; "me $PID"; $l.Stop() }
P 'tree kill' {
	[IO.File]::WriteAllText("$W\par.py", "import subprocess,sys,time`nsubprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'])`ntime.sleep(60)`n", $enc)
	$p = Start-Process python -ArgumentList 'par.py' -PassThru -WindowStyle Hidden; Start-Sleep 3
	$k = (Get-CimInstance Win32_Process -Filter "ParentProcessId=$($p.Id)" | Where-Object Name -eq 'python.exe').ProcessId; "child $k"
	"in time: $($p.WaitForExit(500))"
	Stop-Process -Id $p.Id -Force; Start-Sleep 1; "child alive after Stop-Process parent: $([bool](Get-Process -Id $k -ErrorAction Ignore))"
	if ($k) { Stop-Process -Id $k -Force }
	$p = Start-Process python -ArgumentList 'par.py' -PassThru -WindowStyle Hidden; Start-Sleep 3
	$k = (Get-CimInstance Win32_Process -Filter "ParentProcessId=$($p.Id)" | Where-Object Name -eq 'python.exe').ProcessId
	taskkill /PID $p.Id /T /F; Start-Sleep 1; "child alive after taskkill /T: $([bool](Get-Process -Id $k -ErrorAction Ignore))"
}
P 'task xml' {
	schtasks /create /tn zzq /tr notepad /sc once /st 23:59 /f
	$x = schtasks /query /tn zzq /xml; $x.Count; ($x | Select-Object -First 3) -join '|'
	Export-ScheduledTask zzq | Set-Content t.xml -Encoding Unicode; schtasks /create /tn zzr /xml t.xml /f; $LASTEXITCODE
	Export-ScheduledTask zzq | Set-Content t8.xml -Encoding UTF8; schtasks /create /tn zzs /xml t8.xml /f; $LASTEXITCODE
	Register-ScheduledTask -TaskName zzt -Xml (Export-ScheduledTask zzq) | Select-Object TaskName
	'zzq', 'zzr', 'zzs', 'zzt' | ForEach-Object { schtasks /delete /tn $_ /f 2>$null }
}
P 'which bash' { $o = $env:PATH; $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot;C:\Program Files\Git\cmd"; (Get-Command bash).Source; $env:PATH = $o }
P 'case rename dir two step' { New-Item -ItemType Directory tv | Out-Null; Rename-Item tv tv.tmp; Rename-Item tv.tmp TV; (Get-ChildItem -Directory | Where-Object Name -eq tv).Name }
P 'merge-base' { Set-Location $env:GITHUB_WORKSPACE; git merge-base --is-ancestor HEAD HEAD~1; $LASTEXITCODE }
