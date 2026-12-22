$k = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object CommandLine -match '#kid'); "kids $($k.Count)"; $k |
	ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
