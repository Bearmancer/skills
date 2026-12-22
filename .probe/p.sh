# throwaway, git-bash
cd "$RUNNER_TEMP"; set +e
p() { echo "--- $*"; }
p "whoami env"; uname -a; bash --version | head -1; echo "MSYSTEM=$MSYSTEM"
printf 'import sys\nprint(len(sys.argv)-1, sys.argv[1:])\n' > argv.py
printf '@echo off\r\necho RAW [%%*]\r\n' > raw.cmd
p "schtasks mangled"; schtasks /query /tn 'nope' ; p "double"; schtasks //query //tn nope; p "EXCL"; MSYS2_ARG_CONV_EXCL='*' schtasks /query /tn nope; p "MSYS_NO_PATHCONV"; MSYS_NO_PATHCONV=1 schtasks /query /tn nope
p "args"; python argv.py /c/Users /query //query --x=/foo '/c' 'a;/b' "a/b" "repos/x"
p "arg leading slash gh"; python argv.py /search/issues
p "schtasks xml"; schtasks //create //tn zzp //tr notepad //sc once //st 23:59 //f; schtasks //query //tn zzp //xml > t.xml; head -c 80 t.xml | od -An -tx1; python -c "
b=open('t.xml','rb').read(); print(len(b))
for e in ('utf-16','utf-16-le','cp1252'):
  try: b.decode(e); print(e,'ok')
  except Exception as x: print(e,x)
print(b[:60])"
schtasks //delete //tn zzp //f
p "trailing backslash"; bash -c 'ls "C:\Windows\"' ; bash -c 'ls -d "C:\Windows"'
p "dollar underscore"; echo marker; pwsh -NoProfile -c "1..2 | ForEach-Object { $_ }"; pwsh -NoProfile -c '1..2 | ForEach-Object { $_ }'
p "pgrep"; type pgrep pkill; type -a time; ls /usr/bin/time; tasklist //FI "IMAGENAME eq explorer.exe" | head -5; ps -W | head -3
p "find shadow"; type -a find sort | head; printf 'a\r\nb\r\n' > two.txt
printf '@echo off\r\nwhere find\r\nwhere sort\r\nfind /c /v "" two.txt\r\n' > f.bat; timeout 20 ./f.bat 2>&1 | head -20; echo "rc ${PIPESTATUS[0]}"
p "py_compile dir"; mkdir -p d; python -m py_compile d 2>&1 | tail -2
p "unicode"; python -c "print('\u2192')" | cat; PYTHONUTF8=1 python -c "print('\u2192')" | cat; python --version
p "json backslash"; echo '{"p":"C:\Users\Lance"}' | jq . ; echo '{"p":"C:\\Users\\Lance"}' | jq -c .
p "echo in cooked"; cat <<'X'
C:\\Users
X
p "jq tool"; jq --version; echo '{"a":[1,2,]}' | jq -c . ; printf '\xef\xbb\xbf{"a":1}' | jq -c .; printf '\xff\xfe{\0}\0' | jq -c .
p "py json bom"; printf '\xef\xbb\xbf{"a":1}' > bom.json; python -c "import json;print(json.load(open('bom.json',encoding='utf-8')))" 2>&1 | tail -1; python -c "import json;print(json.load(open('bom.json',encoding='utf-8-sig')))"; python -c "import json;print(json.loads(open('bom.json','rb').read()))" 2>&1 | tail -1; node -e "JSON.parse(require('fs').readFileSync('bom.json','utf8'))" 2>&1 | grep Error; pwsh -NoProfile -c 'Get-Content -Raw bom.json | ConvertFrom-Json'
p "jq crlf"; echo '{"a":"x"}' | jq -r .a | od -An -c
p "hardcoded msys path"; python -c "import os,sys;print(os.path.exists('/c/Users'), os.path.exists('C:/Users'), os.path.exists(sys.argv[1]), sys.argv[1])" /c/Users
bun -e "console.log(require('fs').existsSync('/c/Users'), require('fs').existsSync('C:/Users'))"; bun -e "console.log('C:\Users\new')" 
p "pwsh stdout to file"; printf 'a\nb\nc' > lf.txt; pwsh -NoProfile -c 'Get-Content -Raw lf.txt' > out.txt; od -An -c out.txt
p "ls-files"; cd "$GITHUB_WORKSPACE/skills/language" && git ls-files | wc -l && git ls-files :/ | wc -l; cd "$RUNNER_TEMP"
p "cmd c"; cmd /c echo hi < /dev/null | head -3; cmd //c echo hi
p "date ns"; date +%s%N; p "rg fd"; type rg fd jaq yq
p "bash single-quote arg from pwsh"; pwsh -NoProfile -File "$GITHUB_WORKSPACE/.probe/b.ps1"
p "gh leading slash in git bash"; gh api /repos/Bearmancer/skills --jq .name; gh api repos/Bearmancer/skills --jq .name
p "background &"; gh api repos/Bearmancer/skills/commits?sha=master&per_page=1 | head -c 100; wait
