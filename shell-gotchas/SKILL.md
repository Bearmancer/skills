---
name: shell-gotchas
description: "Fix failing, hanging or misquoting shell commands on Windows (PowerShell, pwsh, git-bash, Bun.$)."
---

Known shell foot-guns, verified in this environment. Check this list before debugging a shell error from scratch.

## Shell working patterns

- **A gotcha is not permission.** These entries record failure modes, not authorisation. Before a command that stops another process, deletes or reconfigures a service, uninstalls a global package, or writes machine or User environment state, name the exact target and effect and get the owner's yes in that turn; probe read-only first.
- **Measure the input before diagnosing the command.** When a command fails or produces near-nothing on a file, measure the file first with shell tools (byte size, record/packet/frame counts, one full read) before theorizing about flags, codecs, or permissions. A hollow input fails every correct command the same way.
- **Stop your own background job by PID file.** A launcher started from the shell writes its PID plus its start time to a file; the stop path reads only that file, refuses the current shell's own `$PID`, and re-checks PID + start time + full command line immediately before `Stop-Process` (a stale PID may have been reused). Fallback only when no PID file exists: PID + start time + full command line, all three rechecked immediately before signalling. Name or command-line pattern matching is never the stop method — it matches the shell running the kill, and unrelated processes that share the substring.
- **Judge a finished command by its artifact.** When a tool's exit code and its output disagree (a screenshot written with a non-zero exit, a file produced with an error line), check the artifact's presence, size, and timestamp before rerunning; rerunning a succeeded step is how duplicates happen.
- **Long commands: run in the background.** The shell tool captures output and reports the exit, so no foreground polling. Only need it not to hang: explicit timeout (`Start-Process -PassThru` + `WaitForExit(ms)`, see PowerShell section) or a stoppable spawn (`Bun.spawn`), never an un-timed foreground wait. Process listing is for proving a stop, not for status.
- **Find the hardlink owners before deleting a uv venv.** Admin-owned files refuse deletion; never force through a denial — elevation is a human step.
- **After an interrupted shell, stop the parent, then its children.** An interrupted run left a Python script and its `ffmpeg` child running. Stop the parent first, then the children, and read the process list before relaunching.
- **Check `git status` in every worktree before a bulk revert.** `git checkout -- .` run across five worktrees without a per-worktree dirty check destroyed uncommitted work. List edit targets with `git ls-files` and never recurse into `.slim\worktrees`.
- **`Test-Path` a repo or worktree before `git -C <path>`.** A path assumed from an earlier turn may be gone (a merge removed the lane; a repo vanished between turns). Re-derive lanes after a restart and report an unexplained deletion as an incident.
- **Partition drive-wide scans and make them resumable.** A full-drive scan outran the 600 s tool timeout and kept running in the background.
- **Estimate a job's runtime from a full run, not a short probe;** a probe underestimates it.
- **Re-read live state before a global task.** Another lane may have resumed work after the brief was written; a global task would overwrite that lane's output.
- **Run heavy I/O jobs in the order the plan sets;** concurrent launches load the drive.

## PowerShell

- Parse-check before re-running a failed multi-line probe: parse the file first with `[System.Management.Automation.Language.Parser]::ParseFile($file, [ref]$tokens, [ref]$errors)` (or the repo's own parse script when one exists) and fix every parse error before execution. A probe that failed on quoting (`"$label:"`, here-string mangling, stripped inner quotes) goes red at parse time, not after another live run. Scope: parse-check catches syntax errors only; runtime argument stripping and interpolation failures (several entries below) need the probe run itself, in a file, with `$LASTEXITCODE` read.

- A native exe needing a literal empty-string argument: pass `''` explicitly and verify with a probe that echoes argv; an omitted empty argument is silently dropped by several native parsers.
- `$Host` is a read-only auto var (`Cannot overwrite variable Host`). Name the param or var `$ApiHost`.
- Double-quoted string: var followed by `?` or a scope-prefix char (letter/`_`, e.g. `:`) breaks interpolation, resolves silently empty. `"$var?query=..."` → empty; `"#$n: $_"` → `$n:_` parsed as drive var, empty. Fix: brace `${var}` or subexpression `$($var)` — `"${var}?query=..."`, `"$($r.Status)?x=1"`, `"#${n}: $r"`, `"#$($n): $r"`.
- `Compress-Archive -Path $files.FullName` with `$files` a flat array from `Get-ChildItem -Recurse -File` flattens dirs — all files land at zip root. Pass top-level `Get-ChildItem $dir` items instead to preserve subtree.
- `Get-Volume -FileSystemLabel "X"` can return nothing on a mounted volume (WMI cache stale). Use `Get-CimInstance Win32_LogicalDisk | Where-Object VolumeName -eq "X"`.
- NTFS case-only rename (`tv`→`TV`) can no-op in one `Rename-Item` call. Two-step via temp name:
  ```powershell
  Rename-Item -Path $path -NewName "$leaf.__tmp__"
  Rename-Item -Path "$path.__tmp__" -NewName $newCasedName
  ```
- Mutating fields piped through `Where-Object` doesn't persist — pipeline output is a copy. `($items | Where-Object {...}).value = "x"` hits the copy, fails silent. Use `foreach ($i in $items) { if (<cond>) { $i.value = "x" } }`.
- Building a string with literal double quotes (e.g. `-File "path with spaces"` as one flag value): double-quoted PS strings need escapes (`` `" `` or `""`). Wrap the outer string single-quoted instead — literal, no escaping needed: `'--params=-NoProfile -File "C:\path with spaces\script.ps1"'`. Use double-quote+escape only when the value needs interpolation.
- Give `-replace` a string pattern: a bool (`$T.Contains(x)`) coerces to `"True"` and deletes every `true` in memory.
- Native command output assigned to a variable is an ARRAY of lines, not a string: `$b = gh pr view --json body --jq .body` then `$b.Substring(0,300)` throws `Index and length must refer to a location within the string` because `$b` is `Object[]` and `.Length` is the line count. Join first (``$b = ($b -join "`n")``) or write to a file and process that.
- Wrap pipeline output in `@(...)` before indexing or `.TrimEnd()`; call `.ToString('yyyy-MM-dd')` on parsed dates — PowerShell arrays and DateTime reject string methods.
- Read `$LASTEXITCODE` after native CLIs — parse/count failures surface there, not stdout.
- A probe on data that may be missing fails with `Cannot index into a null array` or `Cannot find an overload for "Tokenize"`: test for `$null` before indexing or calling a method, and treat the null as the finding.
- `<<<` is not PowerShell (`Missing file specification after redirection operator`). Write the commit message to a temp file and use `git commit -F <file> -- <paths>`.
- A curly apostrophe (U+2019) inside a quoted PowerShell literal ends the string (`Unexpected token ... string is missing the terminator`). Build it with `[char]0x2019` and parse-check before running.
- Check a rebuilt commit line by line. Never match backtick text with `-like` or `-clike`: the backtick is the escape character, so the match silently fails. Use `.StartsWith()` instead.
- A single nested pair array is flattened by PowerShell, so a POST sent its fields as single characters, returned 204 and left the setting unchanged. Use the unary comma `@( ,@('k','v') )` and re-GET to confirm.
- A pipe hides the native exit code: run `$out = cmd; $code = $LASTEXITCODE`, filter `$out` after, and assert the output text as well as the code.
- Exit code 1 can be an answer (`git merge-base --is-ancestor` on a squash-merged branch). With `$PSNativeCommandUseErrorActionPreference` true under `Stop`, it throws `NativeCommandExitException` even with `2>$null`: set it `$false` around the probe, restore after, branch on `$LASTEXITCODE`.
- Parenthesize `-f` arguments that are expressions (`'{0}/{1}' -f ($a.Count + 1), ($b -join ',')`), and the whole `-f` expression when it is a parameter value. `-Filter` takes one string; use `fd` or one call per pattern.
- Don't `2>&1` into `ConvertFrom-Json`: gh's `hint:` text breaks the JSON (`Unexpected character 'h'`). Use `--jq`, or `2>$null`.
- `try { ... } catch { ... }` catches nothing unless the cmdlet throws a _terminating_ error — most cmdlet failures (missing path, etc.) are non-terminating: the error prints, the catch block never runs, execution continues. Fix: `-ErrorAction Stop` on the guarded call (`try { Get-Item $p -ErrorAction Stop } catch { ... }`).
- The reverse: under `$ErrorActionPreference = 'Stop'`, `Write-Error` is terminating. Inside a `catch` it ends the block on that line, so the cleanup, log line and `throw` after it never run (a wizard's fatal handler logged nothing and uninstalled nothing). Report with `Write-Warning` or a log function, then `throw`.
- `-ErrorAction SilentlyContinue` on a query (`Get-AppxPackage`, `Get-WindowsOptionalFeature`) returns nothing when the query itself fails, which reads as "not installed". Use `-ErrorAction Stop` in `try`/`catch` and treat the catch as unknown, never as absent.
- `Select-Object -Unique` does not compare `[pscustomobject]` properties: three distinct objects (`A=1`, `A=2`, `A=3`) came back as one, so a cleanup removed one dead PATH entry of many. Deduplicate by key: `Sort-Object Scope, Entry -Unique` kept all three. Plain strings are fine.
- `Start-Process -Wait` leaves `$LASTEXITCODE` at its previous value (stayed 7 after a child exited 3) and has no timeout. Use `-PassThru` and read `.ExitCode`, or `[System.Diagnostics.Process]` with `WaitForExit(ms)` for a deadline.
- `Win32_Process.Name` includes `.exe` (`pwsh.exe`, `WindowsTerminal.exe`); `Get-Process` `.ProcessName` does not. A name regex anchored without `.exe` (`^(Code|claude)$`) never matches CIM results.
- Store (MSIX) pwsh can fail `Get-WindowsOptionalFeature -Online` (`Class not registered`, or a hang) where Windows PowerShell 5.1 answers. Use `dism.exe /Online /English /Get-FeatureInfo /FeatureName:<x>` (needs elevation; exit 740 otherwise), and check `(Get-Process -Id $PID).Path` for which pwsh is running; `$PSVersionTable` does not say.
- The same Store pwsh cannot load the Appx module: `Get-AppxPackage` fails with `Operation is not supported on this platform. (0x80131539)`, because .NET 5+ dropped built-in WinRT. `Import-Module Appx -UseWindowsPowerShell` works only by running a hidden Windows PowerShell 5.1 process.
- Windows PowerShell 5.1 `ConvertTo-Json` writes an enum as its number (`DayOfWeek.Monday` → `1`), so a feature `State` read back through JSON never equals `'Disabled'`. Make it a string first: `@{ n = 'State'; e = { "$($_.State)" } }`.
- `pwsh -Command 'cmd /c exit 3010'` exits 1, not 3010: a failing native command at the end of `-Command` becomes exit 1. End the command with `; exit $LASTEXITCODE` to pass the real code through.
- A `ShouldProcess` function with `ConfirmImpact = 'High'` prompts under the default `$ConfirmPreference` (`High`) and throws `MethodInvocationException` under `-NonInteractive`. Setting `$ConfirmPreference = 'None'` silences it by auto-confirming every call, including the destructive ones. Ask with an explicit yes/no prompt and use `ConfirmImpact = 'Medium'`.
- `Read-Host` takes whatever is already in the console input buffer: an Enter pressed during an earlier unattended step satisfied a later "press ENTER when done" prompt in the same second. Drain first: `while ([Console]::KeyAvailable) { [void][Console]::ReadKey($true) }`. With input redirected, `Read-Host` returns at once; check `[Console]::IsInputRedirected`.
- With QuickEdit on, a click in the console (easy after a GUI installer steals focus) starts a selection and freezes output and input until Space or Esc, so Enter seems to need Space first. Clear `ENABLE_QUICK_EDIT_MODE` (0x40) through `SetConsoleMode` for the script's lifetime and restore the old mode in `finally`. `.agents/skills/ps-wizard/template.ps1` has the code.
- A PATH entry must be a directory: `...\Bitwarden\bws.exe` added to User PATH was ignored; `...\Bitwarden` works. Shells already open keep their old `$env:Path`; check a new install from a new process.
- `bun remove -g <pkg>` recreated the package's `~/.config`, `~/.local/share`, `~/.local/state` and `~/.cache` folders deleted seconds before. Run package-manager uninstalls first, then delete leftovers, then rescan.
- A bash-style escape inside a PowerShell single-quoted string keeps `\"` literal: `New-Service -BinaryPathName '\"C:\app\x.exe\" -service'` bakes backslash-quotes into the service PathName and SCM start fails with `The system cannot find the file specified` (System log event 7000). Space-free paths need no quoting at all; for paths with spaces use the literal-double-quote pattern above.
- `Win32_Service.PathName` is read-only to `Set-CimInstance` (`Could not modify readonly property 'PathName'`) — change a binPath with `sc.exe config <svc> binPath= ...` or by recreating the service. Recreation is safe immediately: `sc.exe delete` releases the name at once (a delete/recreate probe with no wait succeeded), so no sleep-for-SCM-release wait is needed.
- `$env:APPDATA` already ends with `\AppData\Roaming` (`$env:LOCALAPPDATA` with `\AppData\Local`) — appending `Roaming` builds a phantom path and `Start-Process` reports `The system cannot find the file specified` for a real executable. Compose from the variable directly: `"$env:APPDATA\Emby-Server\system\EmbyServer.exe"`.

- A bare `---` between commands is parsed as the unary `-` operator (`The '--' operator works only on variables or on properties`). A separator between statements must be quoted: `Write-Output '---'`.
- A path bare in an expression after a variable expansion — `$env:LOCALAPPDATA\npm\pnpm.cmd` — is a ParserError (`Unexpected token '\npm\pnpm.cmd'`). Quote it or build it with `Join-Path $env:LOCALAPPDATA 'npm\pnpm.cmd'`.
- [This shell tool only] Native stderr arrives wrapped: the shell tool's PowerShell layer turns any bytes a native command writes to stderr into a `NativeCommandError` block that re-echoes the full command line — progress bars (gh clone), rg flag errors, gh usage text all produce a wall that looks like a crash. Harmless: the command still ran; read stdout and `$LASTEXITCODE`.
- [This shell tool only] Any inline interpreter program handed to PowerShell gets parsed by PowerShell itself and dies before the interpreter starts. `python -c "..."` containing `??`, parentheses or f-strings → `Unexpected token '??' in expression or statement` / `An expression was expected after '('`, with the error pointing at `line:1 char:N` of the shell command, not at Python. Same trap for `node -e "..."` and for `gh --jq '{a: .x, b: .y}'` expressions containing spaces: gh then reports `accepts at most 1 arg(s), received 2`. Fix: write the program to a `.py`/`.mjs` file with the file tools and run the file; or pipe raw `--json` output to `ConvertFrom-Json` and handle it in PowerShell.
- [This shell tool only] A PowerShell here-string (`Add-Content -Value @" ... "@`) passed through the shell tool is rejected before execution: `Portable shell scanner cannot analyze command: invalid-structure`. Fix: append or write file content with the file tools (edit/Write), never a here-string.

## Bash tool (git-bash on Windows)

- Bash tool cwd doesn't persist a `cd` across calls — each call may reset to the tool's default dir. Use `git -C <dir> <cmd>` or an absolute path per-command, not `cd dir && cmd`.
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
- No foreground `sleep N && cat <output>` polling: run the command in the background and use its exit notification.
- Long or unknown-duration shell work carries an explicit timeout or runs in the background; an un-timed hang blocks everything queued behind it.
- Repeated state checks (PR/issue checks, file watches) are one background watcher that prints only on change, never per-turn re-polls.
- One guard-blocked word kills the whole pipeline before it starts, so `git rm ... ; uv run tests | grep FAIL` ran nothing, not just the `grep`: "grep is blocked." Check the rejected word in the error, then re-run the earlier stages in their own call.

## Process and shell blocks

- git-bash has no `pgrep`/`pkill`: list with `tasklist //FI "IMAGENAME eq <exe>.exe"`.
- Inline `powershell`/`pwsh -c` is guard-blocked: write a `.ps1` file and run `pwsh -File`.
- `cmd //c` (any `cmd`) is guard-blocked: run the command directly, or as a `.bat` file.
- Guard-blocked, so never recommend `grep` (including `grep -v`). Use `rg` or the Grep tool.
- Guard-safe forms: `curl -d @file`, `uv run file.py`, `tasklist //FI`; no inline powershell or cmd //c.
- Guard-compatible cheat-sheet (use these first): search `rg` not `grep`/`egrep`; list `fd -u <pattern> <path>` not `Get-ChildItem`; Python: write a `.py` file then `uv run <file.py>` (no `uv run --quiet`, no `uv run python <file>`, no `-c`, no PEP 723); JSON body: write it to a file then `curl -d @file` (inline `-d` JSON gets mangled); FlareSolverr only with `LOG_LEVEL=warn` or `error`. One blocked word kills the whole pipeline before it starts, so split stages into separate calls.
- Paths from media or user data can contain brackets or `!` and need `-LiteralPath` semantics; `Get-ChildItem` is guard-blocked, so enumerate with `fd -u` and quote the literal path.
- `read` refuses binary/NUL files: fall back to a bounded PowerShell line-range dump; verify the end line.
- Python printing a non-ASCII character (an arrow, a dash) to a piped stdout fails with `UnicodeEncodeError: 'charmap' codec can't encode character`, because a pipe on Windows uses cp1252. Set `PYTHONUTF8=1` for the run, or pass `-X utf8` to the interpreter.

## Bun eval kernel (Bun.$)

- `Bun.$` runs in the tool's default cwd (the home dir), not your working directory — every mutating command (`bun install`, `bun run`, `git commit`) carries its own `cd <target> &&` or a `-C` flag. A misdirected `bun install` writes packages into `~/node_modules`, where removal hits `EPERM`.
- Interpolating an array as one `${arr}` template slot sends a SINGLE argument — the shell never word-splits it, so `git -C ${wd} ${args}` fails with a cryptic exit 128. Spread each element (`${args[0]} ${args[1]}`) or loop them explicitly.
- Any `npx` invocation in a non-interactive shell needs `-y`; without it, it prompts to install and hangs.
- `gh pr view --json mergeable` reads `UNKNOWN` right after every push while GitHub recomputes — bound the recheck (e.g. 4 × 20 s poll inside one cell, breaking early on non-UNKNOWN) instead of ad-hoc retries, and fold the whole wait into the monitor from the Bash section; likewise cap exploratory directory walks (`readdir` slice, `depth`, `head`): one fixups tree walk dumped hundreds of unasked-for lines into the cell output.

- A Windows path with backslashes passed through a `Bun.$` template loses them: `git clone <url> C:\Users\me\x` cloned into a relative folder named `Usersmex` under the cwd. Pass forward-slash paths (`C:/Users/me/x`) and read the destination back.
- A top-level `const crypto = require("crypto")` in one cell followed by `delete globalThis.crypto` removes the real global; a later `Bun.WebView` then fails with `crypto is not defined`. Restore it with `globalThis.crypto = require("node:crypto").webcrypto` or restart the kernel.
- A recursive `Select-String` over a large runtime directory can outrun the cell budget and restart the kernel. Use `rg -l --max-filesize 6M` through `Bun.spawn` with a `timeout`.
- `String.replace(from, to)` reads `$` patterns in `to`: a replacement that mentions `Bun.$` followed by a backtick inserted the text before the match and duplicated half a file. Pass a function, `replace(from, () => to)`, and check `git diff --stat` before committing an edit made from a cell.

- A script passed `/c/Users/...` as an argument gets it converted by git-bash, but the same string hardcoded or computed inside Bun code reaches `fs` as `\c\Users\...` and fails with ENOENT. Use literal `C:\Users\...` (or `C:/Users/...`) inside scripts, and never `bun -e` with backslash paths: the backslashes are eaten.
- A resumable scraper that writes only the rows of the current run over its output file destroys the earlier rows (a retry pass replaced a 1,477-row file with 96). Merge into the existing file and keep only ok rows.

## JSON tools

- JSON that may carry a BOM or UTF-16 (e.g. from `Out-File`): read with an explicit encoding, or strip the BOM before parsing; parsers reject a BOM-prefixed document.
- `az --query` with a quoted JMESPath filter (`value[0].timeseries[0].data[?total,total]`) failed with `invalid jmespath_type value` six times. Parse the returned JSON in a script, or use `Get-AzCost`.
- `jq` and `jaq` are both installed. Do not assume `yq`/`dasel` work (a broken `yq.exe` shim exists).
- `jq`, `jaq` and `ConvertFrom-Json` all reject trailing commas. Tolerant path: pwsh + dotnet `[System.Text.Json]` with `AllowTrailingCommas`+`JsonCommentHandling.Skip`, mutate via `JsonNode` — no regex surgery.
- `jaq` can't sit mid-PowerShell-pipeline: `... | jaq .id` throws `InvalidOperation: Cannot run a document in the middle of a pipeline` — native stdin executables only work at pipeline end or standalone. For anything nontrivial write the JSON to a file and run `jaq -f filter.txt file.json`.
- Inline filter expressions with double quotes never reach `--jq`, `jaq`, or `rg` intact: [This shell tool only] This shell strips inner `"` from quoted args. `--jq '.name+"|"+.status'` arrives as `.name+|+.status` (`failed to parse jq expression: unexpected token "|"`), `jaq 'test("a|b")'` arrives as `test(a|b)` (`undefined filter`), `rg 'https?://[^) " ]+'` gets `regex parse error: unclosed character class`. Rules: keep inline filters space-free AND quote-free (bare paths: `--jq .items[].url`; joins via `@tsv`: `--jq '.items[]|[.name,.state]|@tsv'`); any filter containing literals goes in a file — `jaq -f filter.txt file.json`; for text search use the Grep tool.
- Readback of a posted body is file work, not variable work: A saved `gh pr view --json body` response is ONE line, so a line count such as `rg -c 'a|b|c' f.json` prints `1` however many markers matched — `-c` counts lines, not occurrences. Count per marker: `(Select-String -Path f.json -Pattern ([regex]::Escape('<marker>')) -AllMatches).Matches.Count`, one marker per command (`-SimpleMatch` leaves `.Matches` empty, so the count reads 0).
- Hand-building JSON in a single-quoted bash `echo` with a Windows path (`C:\Users\...`): backslashes pass through literally → invalid escapes (`\U`, `\L`, ...). Fix: forward slashes, or double every backslash (`C:\\Users...`) — JSON parsers accept both.
- Same bug hits heredocs, doubling math worse: the Bash tool's `command` param is JSON-decoded by the harness before bash sees it (one backslash-halving layer already spent), then a quoted heredoc (`<<'EOF'`) passes bytes through literally. What you write as `C:\\Users` (2 backslashes) can land as `C:\Users` (1) in the file. Fix: forward slashes always — sidesteps counting escaping layers.
- A tool that reads a shell command from its own JSON config value tokenizes it in a third dialect; nested escaped quotes split wrongly. Put the logic in a script file and keep the config's command value quote-free (`pwsh -NoProfile -File "C:\path\script.ps1" "{{file_path}}"`).
- `ConvertTo-Json` defaults to `-Depth 2` and destroys deeper data with only a warning — level 3+ renders as `"System.Collections.Hashtable"` (`WARNING: Resulting JSON is truncated as serialization has exceeded the set depth of 2`). Fix: always pass an explicit depth (`... | ConvertTo-Json -Depth 5`). The reverse direction is safe: `ConvertFrom-Json` preserves full depth.

## gh CLI

- `gh` in a non-interactive shell can hang on an auth prompt: set `GH_PROMPT_DISABLE=1` (gh's own env switch) so it fails fast instead.

- `gh api` sub-issue endpoint (`/issues/{n}/sub_issues`) needs the integer database ID, not the GraphQL node ID. `gh issue view N --json id` returns the node ID (`I_kwDO...`) → REST rejects with HTTP 422 "not of type integer". Get the int: `gh api repos/{owner}/{repo}/issues/{n} --jq .id`. Use `-F "sub_issue_id=$id"` (not `-f`) so it's sent as a number.
- `gh api` GET endpoints (contents, commits) reject `-f ref=dev` — the flag is for POST/query-free requests here and returns a bare 404. Pass the parameter inline: `gh api repos/<o>/<r>/contents/CHANGELOG.md?ref=dev`, and quote the WHOLE endpoint when it contains `&` (`"repos/.../commits?sha=dev&path=<file>&per_page=3"`), because an unquoted `&` in a `Bun.$` template backgrounds the command and fails with `Background commands "&" are not supported yet`. NOTE [this shell tool only]: in the shell tool's PowerShell layer `&` splits native args EVEN INSIDE single quotes — `gh api 'search/issues?q=a&sort=b'` → `accepts 1 arg(s), received 4`; passing query params as repeated `-f key=value` also fails when the endpoint needs quoting anyway — for multi-param GETs quote the whole endpoint AND avoid `-f`.
- `gh api` relative endpoints work only because gh special-cases most paths; `search/...` is not one of them. `gh api search/issues -f q=...` returns a bare `{"message":"Not Found"}` HTTP 404 for every parameter shape probed — the fix is the leading slash: `gh api '/search/issues?q=author:X'`. Do not blame quoting when a `search/` 404s; add the slash and it returns 200.
- `gh --json` field vocabularies differ per command and punish guessing: `gh search issues` has `url`, not `htmlUrl`; `gh issue view` has `closedByPullRequestsReferences`, not `closedBy`; `gh pr view` has `state`/`closed`, not `isOpen`. An invalid name exits 1 and prints the full available-field list — read that list and pick from it; never retry with a synonym.

- `gh pr view/merge` appends ~8 lines of `gh event listen` hints (preview-feature announcement) to stdout — not an error, not part of the asked output, and no env/config switch suppresses it (`gh help environment` and `gh config list` have no hint key). Filter when parsing (`| Select-String -NotMatch 'event listen|^hint'`) or ignore.
- `gh search issues` and `gh search prs` reject `--state all`: `invalid argument "all" for "--state" flag: valid values are {open|closed}` (hit while following a skill that prescribed `--state all`). Omit `--state` instead — the default already searches all states, and `gh search issues --include-prs` returns issues and PRs of every state (open, closed, merged) in one call; `--state` only narrows.

## .NET CLI

- A file-based .NET app defaults to AOT-style settings, so `System.Text.Json` reflection fails with `JsonSerializerIsReflectionDisabled`. Set `JsonSerializerIsReflectionEnabledByDefault=true` in the harness.
- A fresh worktree or clone restore fails NU1102 naming `TUnit.Engine >= X` with nearest one below, although the nupkg exists on nuget.org: the local NuGet HTTP cache holds a stale flat index. Run `dotnet restore --no-cache` once in that worktree; never pin the floating `*` versions in Directory.Packages.props.

## Reference

- Quoting matrix (`ref/quoting-matrix.md`): scope limit — it measures a payload held in a VARIABLE passed as one argument to a helper; it does not model this shell tool's parsing of the typed command line (PowerShell and JSON-tools entries above). Add matrix rows for new payload×runtime pairs; record inline-parsing failures in the sections above, not here.
