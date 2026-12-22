K="$GITHUB_WORKSPACE/.probe/k.ps1"; cd "$RUNNER_TEMP"; pwsh -NoProfile -File "$K"
echo "--- timeout child"; timeout 3 python par.py 15; echo "rc $?"; pwsh -NoProfile -File "$K"
echo "--- bun child"; echo 'const p=Bun.spawn(["python","par.py","15"],{timeout:3000});await p.exited;console.log(p.signalCode)' > t.ts; bun t.ts; pwsh -NoProfile -File "$K"
