$ErrorActionPreference = 'Continue'
# Every PowerShell block of device-fetch.md, credentials.md, triage.md, run as written, with ports filled in.
$s = 'skills/arr-api-reference'
New-Item -ItemType Directory "$HOME\.secrets" -Force | Out-Null; Set-Content "$HOME\.secrets\Sonarr.env" "# x`nSONARR_API_KEY = a=b"
sc.exe create SABnzbd binPath= '"C:\Windows\System32\notepad.exe" -f C:\sab dir\sabnzbd.ini' | Out-Null
New-NetFirewallRule -DisplayName 'my Sonarr rule' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8989 -RemoteAddress 100.64.0.0/10 | Out-Null
$l = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Any, 8989); $l.Start()
foreach ($f in 'device-fetch', 'credentials', 'triage') {
	$text = Get-Content "$s/references/$f.md" -Raw
	foreach ($m in [regex]::Matches($text, '(?ms)^[ ]*```powershell\r?\n(.*?)^[ ]*```')) {
		$code = $m.Groups[1].Value.Replace('<port>|<port>', '^8989$').Replace('<port>', '8989')
		"=== $f"; $t = Get-Date
		try { . ([scriptblock]::Create($code)) *> $env:TEMP\o.txt; Get-Content $env:TEMP\o.txt } catch { "ERROR $_" }
		"--- $([int]((Get-Date) - $t).TotalSeconds) s"
	}
}
"secrets: $($secrets.Keys) = $($secrets.SONARR_API_KEY)"
'=== verify_service'; $t = Get-Date; uv run $s/scripts/verify_service.py SABnzbd 8989; "exit $LASTEXITCODE, $([int]((Get-Date) - $t).TotalSeconds) s"
'=== registry'; Set-Content $env:TEMP\r.py "import sys; sys.path.insert(0, r'$((Resolve-Path "$s/scripts").Path)'); import arr_scripts; print(arr_scripts.sab_ini())"; uv run $env:TEMP\r.py
