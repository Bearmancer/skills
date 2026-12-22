function P($n, [scriptblock]$b) { "--- $n"; try { & $b 2>&1 | Out-String -Width 220 | ForEach-Object { $_.TrimEnd() } } catch { "THROWN: $($_.FullyQualifiedErrorId) :: $($_.Exception.Message)" } }
Set-Location $env:RUNNER_TEMP
P 'pwsh -Command exit' { pwsh -NoProfile -Command 'cmd /c exit 3010'; $LASTEXITCODE; pwsh -NoProfile -Command 'cmd /c exit 3010; exit $LASTEXITCODE'; $LASTEXITCODE; powershell -NoProfile -Command 'cmd /c exit 3010'; $LASTEXITCODE }
P 'pwsh -File exit' { 'cmd /c exit 3010' | Set-Content e.ps1; pwsh -NoProfile -File e.ps1; $LASTEXITCODE; "cmd /c exit 3010`nexit `$LASTEXITCODE" | Set-Content e2.ps1; pwsh -NoProfile -File e2.ps1; $LASTEXITCODE }
P 'confirm' { 'function Z { [CmdletBinding(SupportsShouldProcess, ConfirmImpact="High")]param() if ($PSCmdlet.ShouldProcess("t")) { "DID" } }; try { Z } catch { "ERR $($_.FullyQualifiedErrorId) $($_.Exception.GetType().Name)" }; $ConfirmPreference="None"; Z' | Set-Content c.ps1; pwsh -NoProfile -NonInteractive -File c.ps1 }
P 'read-host redirected' { '$a = Read-Host "x"; "[$a] null=$($null -eq $a) redir=$([Console]::IsInputRedirected)"' | Set-Content rh.ps1; cmd /c 'pwsh -NoProfile -File rh.ps1 < nul'; cmd /c 'pwsh -NoProfile -NonInteractive -File rh.ps1 < nul' }
P 'service quoting' {
	New-Service -Name zzprobe -BinaryPathName '\"C:\Windows\System32\svchost.exe\" -k x' | Out-Null
	(Get-CimInstance Win32_Service -Filter "Name='zzprobe'").PathName
	Start-Service zzprobe
	try { Set-CimInstance -InputObject (Get-CimInstance Win32_Service -Filter "Name='zzprobe'") -Property @{PathName = 'C:\x.exe' } -ErrorAction Stop; 'set ok' } catch { "ERR $($_.Exception.Message)" }
	$r = Get-CimInstance Win32_Service -Filter "Name='zzprobe'" |
		Invoke-CimMethod -MethodName Change -Arguments @{PathName = '"C:\Program Files\x.exe" -a' }; "Change ret $($r.ReturnValue)"
	(Get-CimInstance Win32_Service -Filter "Name='zzprobe'").PathName
	sc.exe config zzprobe binPath= '"C:\Program Files\y.exe" -b'
	(Get-CimInstance Win32_Service -Filter "Name='zzprobe'").PathName
	sc.exe delete zzprobe
	New-Service -Name zzprobe -BinaryPathName 'C:\z.exe' | Select-Object Name
	sc.exe delete zzprobe
}
P 'gh' {
	gh --version
	gh help environment | Select-String 'PROMPT' -Context 0, 2
	"-- no slash, -f"; gh api search/issues -f q=repo:cli/cli+is:pr; $LASTEXITCODE
	"-- slash, -f"; gh api /search/issues -f 'q=repo:Bearmancer/skills is:pr' --jq .total_count; $LASTEXITCODE
	"-- -X GET"; gh api -X GET search/issues -f 'q=repo:Bearmancer/skills is:pr' --jq .total_count
	"-- inline"; gh api 'search/issues?q=repo:Bearmancer/skills+is:pr&per_page=1' --jq .total_count
	"-- contents -f"; gh api repos/Bearmancer/skills/contents/README.md -f ref=master --jq .name
	"-- contents -X GET -f"; gh api -X GET repos/Bearmancer/skills/contents/README.md -f ref=master --jq .name
	"-- jq spaces"; gh api repos/Bearmancer/skills --jq '{a: .name, b: .id}'
	"-- jq quotes"; gh api repos/Bearmancer/skills --jq '.name+"|"+.default_branch'
	"-- state all"; gh search issues --repo Bearmancer/skills --state all
	"-- pr view hints"; gh pr view 221 -R Bearmancer/skills --json title, mergeable
	"-- pr view plain"; gh pr view 221 -R Bearmancer/skills | Select-Object -First 15
	"-- bad field"; gh pr view 221 -R Bearmancer/skills --json isOpen; $LASTEXITCODE
	"-- id"; gh pr view 221 -R Bearmancer/skills --json id
	"-- help sub-issue"; gh issue edit --help |
		Select-String 'sub|parent'; gh issue create --help |
		Select-String 'sub|parent'
}
P 'gh ps5' { '$o = gh api repos/Bearmancer/skills --jq ''.name+"|"+.default_branch'' 2>&1; "$o"; $o = gh api repos/Bearmancer/skills --jq ''{a: .name, b: .id}'' 2>&1; "$o"; $o = gh api ''search/issues?q=repo:Bearmancer/skills&per_page=1'' --jq .total_count 2>&1; "$o"' | Set-Content g5.ps1; powershell -NoProfile -ExecutionPolicy Bypass -File g5.ps1 }
P 'gh no auth' { $t = $env:GH_TOKEN; $env:GH_TOKEN = ''; $env:GITHUB_TOKEN = ''; $env:GH_CONFIG_DIR = "$env:RUNNER_TEMP\ghempty"; $sw = [Diagnostics.Stopwatch]::StartNew(); cmd /c 'gh pr list -R cli/cli < nul'; "exit $LASTEXITCODE in $($sw.ElapsedMilliseconds) ms"; $env:GH_TOKEN = $t }
P 'az' { az version --query '"azure-cli"' -o tsv; az version --query 'keys(@)[?@==`azure-cli`||@==`x`]' -o tsv; az version --query "keys(@)[?contains(@,'cli')]" -o tsv; az version --query "keys(@) | [0]" -o tsv }
P 'dotnet' {
	dotnet --version
	New-Item -ItemType Directory -Force dn | Out-Null; Set-Location dn
	'using System.Text.Json; Console.WriteLine(JsonSerializer.Serialize(new { a = 1 }));' |
		Set-Content a.cs; dotnet run a.cs |
		Select-Object -Last 6
	"#:property JsonSerializerIsReflectionEnabledByDefault=true`nusing System.Text.Json; Console.WriteLine(JsonSerializer.Serialize(new { a = 1 }));" |
		Set-Content b.cs; dotnet run b.cs |
		Select-Object -Last 6
	dotnet restore --help | Select-String 'cache'
	Set-Location ..
}
P 'trailing comma STJ' { $o = [System.Text.Json.JsonDocumentOptions]@{AllowTrailingCommas = $true; CommentHandling = 'Skip' }; [System.Text.Json.Nodes.JsonNode]::Parse("{`"a`":[1,2,], // c`n}", $null, $o).ToJsonString() }
P 'formatter mixed' { Install-Module PSScriptAnalyzer -Force -Scope CurrentUser; [IO.File]::WriteAllText("$PWD\lf.txt", "a`nb`nc"); cmd /c 'pwsh -NoProfile -Command "Get-Content -Raw lf.txt" > out.txt'; $b = [IO.File]::ReadAllBytes("$PWD\out.txt"); ($b | ForEach-Object { '{0:x2}' -f $_ }) -join ' '; Invoke-Formatter -ScriptDefinition ([IO.File]::ReadAllText("$PWD\out.txt")) }
