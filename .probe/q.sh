cd "$RUNNER_TEMP"; p() { echo "--- $*"; }
p "jq cr"; x=$(echo '{"a":"x"}' | jq -r .a); printf '%s' "$x" | od -An -c; x=$(printf '{"a":["x","y"]}' | jq -r '.a[]'); printf '%s' "$x" | od -An -c; x=$(printf '{"a":["x","y"]}' | jq -rb '.a[]'); printf '%s' "$x" | od -An -c; x=$(gh api repos/Bearmancer/skills --jq .name,.id); printf '%s' "$x" | od -An -c | head -3
p "python cr"; python -c "print('a');print('b')" | od -An -c
p "compileall"; mkdir -p cd1; echo 'x=1' > cd1/a.py; echo 'x=(' > cd1/b.py; python -m compileall -q cd1; echo "rc $?"
p "bat find by full path"; printf 'a\r\nb\r\n' > two.txt; printf '%s\r\n' '@echo off' 'for /f %%n in ('"'"'%SystemRoot%\System32\find.exe /c /v "" ^< two.txt'"'"') do echo n=%%n' > g.bat; cat g.bat; timeout 20 ./g.bat
p "cmd shim from bash"; printf '%s\r\n' '@python "%~dp0argv2.py" %*' > v.cmd; printf 'import sys\nprint(sys.argv[1:])\n' > argv2.py; for s in 'a&b' 'a "b" c' 'a|b' '.n+"|"+.s'; do ./v.cmd "$s"; done; p "exe from bash"; python argv2.py 'a "b" c' 'a&b' '.n+"|"+.s' 'a\' 'b c\'
p "pwsh exit"; pwsh -NoProfile -c 'exit 7'; echo $?
