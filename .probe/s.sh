cd "$RUNNER_TEMP/s7"; k() { pwsh -NoProfile -c '@(Get-CimInstance Win32_Process -Filter "Name=''python.exe''" | ? CommandLine -match "#kid").Count'; }
echo "--- timeout child"; timeout 3 python par.py; echo "rc $?"; k; sleep 24
echo "--- bun child"; echo 'const p=Bun.spawn(["python","par.py"],{timeout:3000});await p.exited;console.log(p.signalCode)' > t.ts; bun t.ts; k
