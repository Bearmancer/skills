$W = Join-Path $env:RUNNER_TEMP ("r" + $PSVersionTable.PSVersion.Major); New-Item -ItemType Directory -Force $W |
	Out-Null; Set-Location $W
"### PS $($PSVersionTable.PSVersion)"
$enc = New-Object System.Text.UTF8Encoding $false
[IO.File]::WriteAllText("$W\argv.py", "import sys`nprint(sys.argv[1:])`n", $enc)
[IO.File]::WriteAllText("$W\argv.cmd", "@uv run `"%~dp0argv.py`" %*`r`n", $enc)
function P($n, [scriptblock]$b) { "--- $n"; try { & $b 2>&1 | Out-String -Width 200 | ForEach-Object { $_.TrimEnd() } } catch { "THROWN: $($_.FullyQualifiedErrorId) :: $($_.Exception.Message)" } }
P 'uv argv' { uv run argv.py 'a "b" c' '.n+"|"+.s' '' 'q&r' '/x' 'end\'; 'cmd:'; .\argv.cmd 'a "b" c' 'q r&s'; .\argv.cmd 'q&r'; 'wrapped:'; .\argv.cmd '"q&r"' }
P '5.1 forms' { uv run argv.py a '""' b; uv run argv.py '.n+\"|\"+.s' }
P 'iso date' { $d = ('{"d":"2026-01-02T03:04:05Z"}' | ConvertFrom-Json).d; $d.GetType().Name; try { $d.Substring(0, 10) } catch { "ERR $($_.Exception.Message)" } }
P 'parsefile' { '"$n: x"' | Set-Content bad.ps1; $file = "$W\bad.ps1"; $errors = $null; [void][System.Management.Automation.Language.Parser]::ParseFile($file, [ref]$null, [ref]$errors); $errors.Count; $errors[0].ErrorId }
P 'deadline' { $p = Start-Process python -ArgumentList '-c', '"import time;time.sleep(60)"' -PassThru -WindowStyle Hidden; if (-not $p.WaitForExit(1500)) { taskkill /PID $p.Id /T /F }; Start-Sleep 1; "exit [$($p.ExitCode)] alive $([bool](Get-Process -Id $p.Id -ErrorAction Ignore))" }
P 'pidfile start' { $p = Start-Process python -ArgumentList '-c', '"import time;time.sleep(60)"' -PassThru -WindowStyle Hidden; "$($p.Id) $($p.StartTime.ToFileTimeUtc())" | Set-Content "$env:TEMP\job.pid"; Get-Content "$env:TEMP\job.pid" }
P 'pidfile stop' { $id, $start = (Get-Content "$env:TEMP\job.pid") -split ' '; $p = Get-Process -Id $id -ErrorAction Ignore; "match $($p.StartTime.ToFileTimeUtc() -eq $start) wrong $($p.StartTime.ToFileTimeUtc() -eq '123')"; if ($p -and $p.StartTime.ToFileTimeUtc() -eq $start) { taskkill /PID $id /T /F }; Start-Sleep 1; "alive $([bool](Get-Process -Id $id -ErrorAction Ignore))" }
P 'null stdin' { $null | python -c 'import sys;print(repr(sys.stdin.read()))' }
P 'nonewline' { "a`nb" | Set-Content n.txt -NoNewline; ([IO.File]::ReadAllBytes("$W\n.txt") | ForEach-Object { '{0:x2}' -f $_ }) -join ' ' }
P 'bash glob' { 'x' > g.txt; & 'C:\Program Files\Git\bin\bash.exe' -c 'printf "[%s]" "$@"' _ '*.txt' 'a *.txt' "it's" "it's x" }
P 'include' { Get-ChildItem -Recurse -Include '*.cmd', '*.py' | Select-Object -Expand Name }
P 'quoted exe' { & "$env:SystemRoot\System32\where.exe" where }
P 'gh states' { gh search prs --repo Bearmancer/skills --limit 300 --json state --jq '[.[].state] | group_by(.) | map([.[0], length]) | .[] | @tsv' }
P 'jq file' { '.a+"|"+.b' | Set-Content f.jq -Encoding ascii; '{"a":"1","b":"2"}' | jq -r -f f.jq }
P 'set-content bom' { 'x' | Set-Content b8.txt -Encoding utf8; ([IO.File]::ReadAllBytes("$W\b8.txt") | ForEach-Object { '{0:x2}' -f $_ }) -join ' ' }
