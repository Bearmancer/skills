$W = Join-Path $env:RUNNER_TEMP ("s" + $PSVersionTable.PSVersion.Major); New-Item -ItemType Directory -Force $W |
	Out-Null; Set-Location $W
"### PS $($PSVersionTable.PSVersion)"
function P($n, [scriptblock]$b) { "--- $n"; try { & $b 2>&1 | Out-String -Width 200 | ForEach-Object { $_.TrimEnd() } } catch { "THROWN: $($_.FullyQualifiedErrorId) :: $($_.Exception.Message)" } }
"import subprocess,sys,time`nprint('hi',flush=True)`nsubprocess.Popen([sys.executable,'-c','import time;time.sleep(25)#kid'])`ntime.sleep(25)" |
	Set-Content par.py -Encoding ascii
function Kids { @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object CommandLine -match '#kid').Count }
P 'deadline' { $p = Start-Process python -ArgumentList 'par.py' -PassThru -WindowStyle Hidden -RedirectStandardOutput out.txt -RedirectStandardError err.txt; if (-not $p.WaitForExit(3000)) { taskkill /PID $p.Id /T /F }; $p.ExitCode; "out [$(Get-Content out.txt)] kids $(Kids)" }
P 'start' { $p = Start-Process python -ArgumentList 'par.py' -PassThru -WindowStyle Hidden; $line = (Get-CimInstance Win32_Process -Filter "ProcessId=$($p.Id)").CommandLine; $p.Id, $p.StartTime.ToFileTimeUtc(), $line | Set-Content "$env:TEMP\j.pid"; Get-Content "$env:TEMP\j.pid"; Start-Sleep 2; "kids $(Kids)" }
P 'stop' { $id, $start, $line = Get-Content "$env:TEMP\j.pid"; $p = Get-Process -Id $id -ErrorAction Ignore; $now = (Get-CimInstance Win32_Process -Filter "ProcessId=$id").CommandLine; if ($p -and $id -ne $PID -and $p.StartTime.ToFileTimeUtc() -eq $start -and $now -eq $line) { taskkill /PID $id /T /F }; "kids $(Kids)" }
P 'bat %1' { "@echo off`r`necho [%1] [%*]" | Set-Content b.cmd -Encoding ascii; .\b.cmd 'a=b,c;d' }
P 'compileall' { New-Item -ItemType Directory c -Force | Out-Null; 'x=(' | Set-Content c\b.py; uv run -m compileall -q c; $LASTEXITCODE }
P 'curl' { '{"a":1}' | Set-Content body.json -Encoding ascii; curl.exe -s -o NUL -w '%{http_code}' -d "@body.json" https://api.github.com/markdown; curl -d @body.json https://api.github.com/markdown }
P 'resave' { $r = Get-Command pwsh; [IO.File]::WriteAllText("$W\u.json", '{"a":1}', [Text.Encoding]::Unicode); pwsh -NoProfile -c "(Get-Content -Raw u.json) | Set-Content u2.json"; ([IO.File]::ReadAllBytes("$W\u2.json") | ForEach-Object { '{0:x2}' -f $_ }) -join ' ' }
P 'exe legacy cmd' { cmd /c echo 'a "b" c' '' z }
P 'sc 5.1 quotes' { New-Service zzs -BinaryPathName 'C:\z.exe' | Out-Null; sc.exe config zzs binPath= '\"C:\a b\x.exe\" -arg'; (Get-CimInstance Win32_Service -Filter "Name='zzs'").PathName; sc.exe delete zzs }
