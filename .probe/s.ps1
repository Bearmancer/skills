Set-Location $env:RUNNER_TEMP; "### PS $($PSVersionTable.PSVersion)"
"import subprocess,sys,time`nsubprocess.Popen([sys.executable,'-c','import time;time.sleep(20)#kid'])`ntime.sleep(int(sys.argv[1]));sys.exit(5)" |
	Set-Content par.py -Encoding ascii
$p = Start-Process python -ArgumentList 'par.py', '1' -PassThru -WindowStyle Hidden -RedirectStandardOutput o.txt -RedirectStandardError e.txt; $r = $p.WaitForExit(9000); "plain $r [$($p.ExitCode)]"
$p = Start-Process python -ArgumentList 'par.py', '1' -PassThru -WindowStyle Hidden -RedirectStandardOutput o2.txt -RedirectStandardError e2.txt; $null = $p.Handle; $r = $p.WaitForExit(9000); "handle $r [$($p.ExitCode)]"
