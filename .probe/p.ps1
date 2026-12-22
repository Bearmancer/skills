# throwaway: runs under pwsh 7 and Windows PowerShell 5.1
$ErrorActionPreference = 'Continue'
$W = Join-Path $env:RUNNER_TEMP ("w" + $PSVersionTable.PSVersion.Major); New-Item -ItemType Directory -Force $W |
	Out-Null; Set-Location $W
"### PS $($PSVersionTable.PSVersion) native-passing=$PSNativeCommandArgumentPassing useEAP=$PSNativeCommandUseErrorActionPreference"
$enc = New-Object System.Text.UTF8Encoding $false
[IO.File]::WriteAllText("$W\argv.py", "import sys`nprint(len(sys.argv)-1, sys.argv[1:])`n", $enc)
[IO.File]::WriteAllText("$W\argv.cmd", "@echo off`r`necho RAW [%*]`r`necho ONE [%1]`r`n", $enc)
[IO.File]::WriteAllText("$W\viapy.cmd", "@python `"%~dp0argv.py`" %*`r`n", $enc)
[IO.File]::WriteAllText("$W\ex.cmd", "@exit /b %1`r`n", $enc)
function P($n, [scriptblock]$b) { "--- $n"; try { & $b 2>&1 | Out-String -Width 220 | ForEach-Object { $_.TrimEnd() } } catch { "THROWN: $($_.FullyQualifiedErrorId) :: $($_.Exception.Message)" } }
function Parse($n, $s) { $t = $null; $e = $null; [void][System.Management.Automation.Language.Parser]::ParseInput($s, [ref]$t, [ref]$e); "--- parse $n : $s"; if ($e) { $e | ForEach-Object { "  $($_.ErrorId): $($_.Message)" } } else { '  no error' } }

P 'empty arg literal' { python argv.py a '' b }
P 'empty arg var' { $e = ''; python argv.py a $e b }
P 'null arg var' { $e = $null; python argv.py a $e b }
P 'assign Host' { $Host = 'x' }
P 'param Host' { function f($Host) { $Host }; f 'x' }
P 'var?' { $var = 'V'; "[$var?query=1]"; "[${var}?q]" }
Parse 'var colon' '$n=1; "#$n: x"'
Parse 'var colon scope' '$n=1; "$n:abc"'
P 'var colon scope run' { $n = 1; "[$n:abc]" }
P 'compress flatten' { New-Item -ItemType Directory -Force z\s | Out-Null; 'a' > z\a.txt; 'b' > z\s\b.txt; $f = Get-ChildItem z -Recurse -File; Compress-Archive -Path $f.FullName -DestinationPath flat.zip -Force; Compress-Archive -Path (Get-ChildItem z).FullName -DestinationPath tree.zip -Force; Add-Type -A System.IO.Compression.FileSystem; foreach ($q in 'flat', 'tree') { $a = [IO.Compression.ZipFile]::OpenRead("$W\$q.zip"); "$q : $($a.Entries.FullName -join ' ')"; $a.Dispose() } }
P 'case rename dir' { New-Item -ItemType Directory tv | Out-Null; Rename-Item tv TV; (Get-ChildItem -Directory | Where-Object Name -eq 'tv').Name }
P 'case rename file' { 'x' > cf.txt; Rename-Item cf.txt CF.txt; (Get-ChildItem | Where-Object Name -eq 'cf.txt').Name }
P 'where mutate one' { $i = @([pscustomobject]@{k = 1; value = 'o' }, [pscustomobject]@{k = 2; value = 'o' }); ($i | Where-Object { $_.k -eq 1 }).value = 'x'; $i }
P 'where mutate many' { $i = @([pscustomobject]@{k = 1; value = 'o' }, [pscustomobject]@{k = 1; value = 'o' }); ($i | Where-Object { $_.k -eq 1 }).value = 'x'; $i }
P 'where mutate struct/hash' { $i = @(@{k = 1; value = 'o' }, @{k = 1; value = 'o' }); ($i | Where-Object { $_.k -eq 1 }).value = 'x'; $i | ForEach-Object { $_.value } }
P 'replace bool' { 'keep true here' -replace 'abc'.Contains('a') }
P 'array substring' { $b = cmd /c 'echo ab& echo cd'; $b.GetType().Name; $b.Length; $b.Substring(0, 5) }
P 'one line index' { $b = cmd /c 'echo abc'; $b[0]; @($b)[0] }
Parse '<<<' 'git commit -F - <<< "x"'
Parse 'curly single' ("`$x = 'it" + [char]0x2019 + "s'")
Parse 'curly double' ('$x = "say ' + [char]0x201C + 'hi' + [char]0x201D + '"')
P 'like backtick' { $s = 'a `b` c'; $s -like '*`b`*'; $s -like '*``b``*'; $s.Contains('`b`') }
P 'pair flatten' { $p = @(@('k', 'v')); $p.Count; $p[0][0]; $q = @(, @('k', 'v')); $q.Count; $q[0][0] }
P 'pipe exit: native|cmdlet' { $global:LASTEXITCODE = 0; .\ex.cmd 7 | Select-String x; $LASTEXITCODE }
P 'pipe exit: native|Select -First' { $global:LASTEXITCODE = 99; cmd /c 'for /l %i in (1,1,2000) do @echo line%i & exit 7' | Select-Object -First 1; $LASTEXITCODE }
P 'pipe exit: py|Select -First' { $global:LASTEXITCODE = 99; python -c 'import sys;[print(i) for i in range(200000)];sys.exit(7)' | Select-Object -First 1; $LASTEXITCODE }
P 'pipe exit: native|native' { cmd /c 'exit 7' | findstr x; $LASTEXITCODE; cmd /c 'echo x& exit 7' | findstr x; $LASTEXITCODE }
P 'native EAP' { $ErrorActionPreference = 'Stop'; $PSNativeCommandUseErrorActionPreference = $true; try { cmd /c 'exit 1' 2>$null; 'continued' } catch { "caught $($_.FullyQualifiedErrorId)" } }
P 'f format' { $a = 1, 2; '{0}/{1}' -f $a.Count + 1, 'x' ; '{0}/{1}' -f ($a.Count + 1), 'x' }
P 'f as param' { Write-Output '{0}' -f 'x' }
P 'try nonterm' { try { Get-Item C:\nope; 'after' } catch { 'caught' } }
P 'try stop' { try { Get-Item C:\nope -ErrorAction Stop; 'after' } catch { 'caught' } }
P 'write-error in catch' { $ErrorActionPreference = 'Stop'; try { try { throw 'a' } catch { Write-Error 'b'; 'cleanup ran' } } catch { "outer: $_" } }
P 'unique pso' { @([pscustomobject]@{A = 1 }, [pscustomobject]@{A = 2 }, [pscustomobject]@{A = 3 }) | Select-Object -Unique; 'by key:'; @([pscustomobject]@{A = 1 }, [pscustomobject]@{A = 2 }, [pscustomobject]@{A = 2 }) | Sort-Object A -Unique }
P 'start-process exit' { .\ex.cmd 7; Start-Process cmd -ArgumentList '/c exit 3' -Wait; "LEC $LASTEXITCODE"; $p = Start-Process cmd -ArgumentList '/c exit 3' -Wait -PassThru; "PT $($p.ExitCode)"; $p = Start-Process cmd -ArgumentList '/c exit 3' -PassThru; $r = $p.WaitForExit(10000); "WFE $r [$($p.ExitCode)]"; $p = Start-Process cmd -ArgumentList '/c exit 3' -PassThru; $null = $p.Handle; $r = $p.WaitForExit(10000); "WFE+handle $r [$($p.ExitCode)]" }
P 'start-process args with spaces' { Start-Process python -ArgumentList 'argv.py', 'a b', 'c' -NoNewWindow -Wait; Start-Process python -ArgumentList 'argv.py', '"a b"', 'c' -NoNewWindow -Wait }
P 'proc names' { (Get-CimInstance Win32_Process -Filter "ProcessId=$PID").Name; (Get-Process -Id $PID).ProcessName; (Get-Process -Id $PID).Path }
P 'enum json' { @{d = [DayOfWeek]::Monday } | ConvertTo-Json -Compress }
P 'json depth' { @{a = @{b = @{c = @{d = 1 } } } } | ConvertTo-Json -Compress }
P 'json trailing comma' { '{"a":[1,2,],}' | ConvertFrom-Json | ConvertTo-Json -Compress }
P 'json comment' { "{`"a`":1 // c`n}" | ConvertFrom-Json | ConvertTo-Json -Compress }
P 'json single elem array' { ConvertTo-Json @(1) -Compress; @(1) | ConvertTo-Json -Compress }
P 'redirect bytes' { 'é' > r.txt; ([IO.File]::ReadAllBytes("$W\r.txt") | ForEach-Object { '{0:x2}' -f $_ }) -join ' '; 'é' | Out-File o.txt; ([IO.File]::ReadAllBytes("$W\o.txt") | ForEach-Object { '{0:x2}' -f $_ }) -join ' '; 'é' | Set-Content s.txt; ([IO.File]::ReadAllBytes("$W\s.txt") | ForEach-Object { '{0:x2}' -f $_ }) -join ' ' }
P 'path entry is a file' { $o = $env:PATH; $env:PATH = "$W\ex.cmd;C:\Windows\System32"; (Get-Command ex -ErrorAction SilentlyContinue).Source; $env:PATH = "$W;C:\Windows\System32"; (Get-Command ex -ErrorAction SilentlyContinue).Source; $env:PATH = $o }
Parse 'dashes' "Get-Date`n---`nGet-Date"
P 'dashes run' { Invoke-Expression "'a'`n---`n'b'" }
Parse 'env path expr' '$env:LOCALAPPDATA\npm\pnpm.cmd'
Parse 'env path arg' 'Test-Path $env:LOCALAPPDATA\npm\pnpm.cmd'
P 'inner quotes exe' { python argv.py 'a "b" c'; python argv.py '.name+"|"+.status'; python argv.py '{a: .x, b: .y}'; python -c 'print("hi")' }
P 'amp exe' { python argv.py 'search/issues?q=a&sort=b' }
Parse 'inline dq python' 'python -c "x = f(a) ?? b; print("hi")"'
P 'quotes to cmd shim' { foreach ($s in 'plain', 'a b', 'a "b" c', '.n+"|"+.s', 'a?b=c', 'q=a&sort=b', 'x y&z', 'a|b', '[?total,total]', '100%', 'a^b', "it's") { "<$s>"; .\viapy.cmd $s } }
P 'native stderr merge' { cmd /c 'echo oops 1>&2' 2>&1 | ForEach-Object { "$($_.GetType().Name): $_" } }
P 'native stderr file redirect under Stop' { $ErrorActionPreference = 'Stop'; try { cmd /c 'echo oops 1>&2' 2>$null; "ok $LASTEXITCODE" } catch { "caught $($_.FullyQualifiedErrorId)" }; try { $x = cmd /c 'echo oops 1>&2' 2>&1; "ok2 $x" } catch { "caught2 $($_.FullyQualifiedErrorId)" } }
P 'simplematch matches' { 'a|b a|b' > m.txt; (Select-String -Path m.txt -Pattern 'a|b' -SimpleMatch -AllMatches).Matches.Count; (Select-String -Path m.txt -Pattern ([regex]::Escape('a|b')) -AllMatches).Matches.Count }
P 'non-exe in pipeline' { 'x' > noext; $env:PATHEXT; '1' | .\noext }
P 'filter two' { Get-ChildItem -Filter '*.cmd', '*.py' }
P 'silent query' { Get-Item C:\nope -ErrorAction SilentlyContinue; 'nothing above' }
P 'brackets path' { 'x' > 'br [1].txt' ; New-Item -ItemType File -Force 'lit' | Out-Null; [IO.File]::WriteAllText("$W\b[1].txt", 'x'); Test-Path 'b[1].txt'; Test-Path -LiteralPath 'b[1].txt'; Get-Content 'b[1].txt' }
P 'cp1252 pipe' { $x = python -c "print(chr(0x2192))" 2>&1; "$($x[-1])"; $env:PYTHONUTF8 = 1; python -c "print(ascii(chr(0x2192)))"; $y = python -c "import sys;print(sys.stdout.encoding)"; $y; Remove-Item Env:PYTHONUTF8 }
P 'appx' { try { (Get-AppxPackage -ErrorAction Stop | Measure-Object).Count } catch { "ERR $($_.Exception.Message)" } }
P 'optfeature' { try { (Get-WindowsOptionalFeature -Online -FeatureName TelnetClient -ErrorAction Stop).State } catch { "ERR $($_.Exception.Message)" } }
P 'uv shim' { Get-Command npm, npx, az, gh, jq, bash, sort, find, tar, curl -All -ErrorAction SilentlyContinue | Select-Object Name, CommandType, Source }
