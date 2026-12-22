param(
	[Parameter(Mandatory, Position = 0)][ValidateSet('up', 'down')][string]$Mode,
	[string]$Form,
	[int]$Port = 8765
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$task = "decision-form-$Port"
$target = "http://127.0.0.1:$Port"
$script = Join-Path $PSScriptRoot 'form.py'

$web = (tailscale serve status --json | ConvertFrom-Json -AsHashtable).Web
$proxies = @(foreach ($key in @($web.Keys) -like "*:$Port") { $web[$key].Handlers.Values })
if (@($proxies | Where-Object { $_.Proxy -ne $target })) { throw "tailnet port $Port already serves something else" }

if ($Mode -eq 'up') {
	if (-not $Form) { throw 'up needs -Form <folder>' }
	$folder = (Get-Item -LiteralPath $Form).FullName.TrimEnd('\')
	uv run $script prepare $folder
}

if ($Mode -eq 'down' -and $proxies) { $null = tailscale serve "--https=$Port" off }
if (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue) {
	Stop-ScheduledTask -TaskName $task
	Unregister-ScheduledTask -TaskName $task -Confirm:$false
}
# Python outlives the task that started it. Anything else on the port belongs to somebody, so leave it alone.
$deadline = [datetime]::Now.AddSeconds(15)
while ($listeners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
		Where-Object LocalAddress -In '127.0.0.1', '0.0.0.0', '::') {
	$ids = @($listeners.OwningProcess | Select-Object -Unique)
	$others = 0
	foreach ($id in $ids) {
		$owner = Get-CimInstance Win32_Process -Filter "ProcessId=$id"
		if (-not $owner) { continue }
		if ($owner.CommandLine -notlike "*\scripts\form.py*serve*--port $Port*") {
			if ($Mode -eq 'up') { throw "port $Port held by $($owner.Name) $id" }
			$others++
			continue
		}
		Stop-Process -Id $id -Force -ErrorAction SilentlyContinue
	}
	if ($others -eq $ids.Count) { break }
	if ([datetime]::Now -gt $deadline) { throw "port $Port is still in use" }
	Start-Sleep -Milliseconds 200
}

if ($Mode -eq 'down') {
	"down: port $Port"
	return
}

# uvw is uv without a console window: closing that window would stop the form.
$uv = (Get-Command uvw, uv -CommandType Application -ErrorAction SilentlyContinue)[0].Source
$action = New-ScheduledTaskAction -Execute $uv -Argument "run `"$script`" serve `"$folder`" --port $Port"
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([timespan]::Zero)
$null = Register-ScheduledTask -TaskName $task -Action $action -Settings $settings
Start-ScheduledTask -TaskName $task
$null = tailscale serve --bg "--https=$Port" $target
$name = (tailscale status --json | ConvertFrom-Json).Self.DNSName.TrimEnd('.')
$url = "https://${name}:$Port/"
$null = Invoke-RestMethod "${url}form.json" -MaximumRetryCount 10 -RetryIntervalSec 2 -TimeoutSec 60
"form: $url"
