## Bash tool (git-bash on Windows)

- Bash tool cwd may reset between calls: use `git -C <dir> <cmd>` or an absolute path per command, not `cd dir && cmd`.
- Bash `>` redirect of a command's stdout (git-bash) can add line-ending artifacts: `Invoke-Formatter` threw `Cannot determine line endings as the text probably contain mixed line endings` only on bash-redirected round-trips, never chained inside one `pwsh` session (`$text | Invoke-Formatter`). Reproduce in-process before blaming the tool.
- Shell `rg` (and `grep`) is denied by the Bash/PowerShell command guard: search with the Grep tool. Where shell `rg` still runs (Code Mode `Bun.spawn`, OpenCode), `rg -c` on zero matches prints nothing and exits 1: that means no match, not a crash.
- Literal strings and paths are regexes to the Grep tool and `rg`: escape metacharacters, or use `rg -F` where shell `rg` runs. Unescaped path metacharacters cause regex parse errors.
- `git ls-files` scopes to the current directory: run from `Dev\stt` it returned an empty tracked-guard list. Run it from the repo root or pass explicit `--git-dir`/`--work-tree`.
- `fd -x` runs once per result: never chain an untested `-x pwsh -File <missing.ps1>` onto a listing command (the pwsh usage banner printed once per match).
- `fd -u <pattern> <directory>`: swapped arguments search the wrong tree. Read exit status and match count; empty output alone does not prove absence.
- Double-quoted Windows path ending `\` (`ls "C:\dir\"`): trailing `\"` escapes the quote → `unexpected EOF while looking for matching '"'`. Drop trailing slash or use forward slashes.
- A PowerShell command passed in bash double quotes (`pwsh -c "1..2 | ForEach-Object { $_ }"`) loses its pipeline variable: bash expands it first to the last argument of the previous command, so pwsh runs that word as a command (`The term 'marker' is not recognized`). Inline `pwsh -c` is guard-blocked: put the code in a `.ps1` file and run `pwsh -File`.
- `py_compile` on a directory fails with `[Errno 13] Permission denied`: pass expanded files and compile per file.
- Compile-check a Python script before running it (`SyntaxError: closing bracket does not match opener`). Nested regex quoting in an f-string broke one; compute the list outside the f-string.
- `/usr/bin/time` is absent and `time` is only the bash keyword. Take wall time from `date +%s%N` deltas: `a=$(date +%s%N); <cmd>; b=$(date +%s%N); echo $(( (b-a)/1000000 )) ms`.
- A `.bat` that counts lines with `for /f %%n in ('find /c /v ""') do ...` hangs when started from git-bash: GNU `find` comes before `find.exe` on the inherited PATH and walks `/c` instead of counting. Count with a `usebackq` loop over the file: `for /f "usebackq delims=" %%l in ("%~1") do set /a c+=1`.
- Slash-prefixed flags of Windows-native CLIs get path-mangled by MSYS: `schtasks /query /tn X` becomes `Invalid argument/option - 'C:/Program Files/Git/query'`. Double the slashes (`schtasks //query //tn X //fo CSV`) or export `MSYS2_ARG_CONV_EXCL='*'` for the call.
- `schtasks /query /tn X /xml` prints UTF-16 whose captured stdout is byte-misaligned (`decode("utf-16")` in python dies mid-stream). Export and transform with `Export-ScheduledTask` inside a `.ps1` run via `pwsh -File` (script files allowed, inline pwsh not), saving with `[System.Text.Encoding]::Unicode` for `schtasks /create /xml`.
- Repeated state checks (PR/issue checks, file watches) are one background watcher that prints only on change, never per-turn re-polls.
- One guard-blocked word kills the whole pipeline before it starts: `git rm ... ; uv run tests | grep FAIL` ran nothing, not just the `grep` ("grep is blocked."). Read the rejected word in the error, then re-run the earlier stages in their own call.
