# Windows shell essentials

Read this when a shell command fails, hangs or quotes wrong on Windows, or before you write one that will. A shell failure is a bug like any other: capture the exact error, form a hypothesis, test it. These are the causes seen most.

## Working patterns

- **Measure the input before diagnosing the command.** When a command fails or produces near-nothing on a file, check the file (byte size, record or line count, one full read) before theorising about flags, codecs or permissions: a hollow input fails every correct command the same way.
- **Judge a finished command by its artifact.** When the exit code and the output disagree (a file written with a non-zero exit, an error line beside a good result), check the artifact's presence, size and timestamp before rerunning; rerunning a succeeded step is how duplicates happen.
- **Long commands: background, with a timeout.** Never poll in the foreground (`Start-Sleep N; Get-Content out`). Give anything of unknown duration an explicit deadline (`Start-Process -PassThru` then `WaitForExit(ms)`) so one hang does not block everything queued behind it.
- **Stop only what this session started, by its recorded PID.** Write the PID and start time to a file at launch; before stopping, re-check PID, start time and command line, because a stale PID may have been reused. Never stop by name or by a command-line pattern: it matches the shell running the stop and unrelated processes. After an interrupted run, stop the parent first, then its children, and read the process list before relaunching.
- **Check `git status` in every worktree before a bulk revert**, and `Test-Path` a repo or worktree before `git -C <path>`: a path from an earlier turn may be gone.
- **Probe read-only first.** Naming a gotcha is not permission to delete, reconfigure or stop anything; those are options for the fix offer.

## Quoting and parsing

- **Inline programs get parsed by the shell first.** `python -c "..."`, `node -e "..."` and long `pwsh -c "..."` strings containing `??`, parentheses, `$`, f-strings or nested quotes die in the shell's parser, with an error pointing at the shell command, not the interpreter. Write the program to a `.py`, `.mjs` or `.ps1` file and run the file.
- **PowerShell interpolation**: `"$var?x"` and `"$n: text"` parse the `?` or `:` as part of the variable name and resolve empty. Use `${var}` or `$($var)`.
- **PowerShell native output is an array of lines**, not a string: join it (`$b -join "`n"`) before calling string methods. A pipe hides the native exit code: capture `$out = cmd; $code = $LASTEXITCODE` first.
- **PowerShell `try`/`catch` catches only terminating errors.** Add `-ErrorAction Stop` to the guarded call. `-ErrorAction SilentlyContinue` on a query turns a failed query into "not found"; treat that as unknown, not absent.
- **Parse-check a multi-line script before re-running it**: `[System.Management.Automation.Language.Parser]::ParseFile(...)`.
- **A native exe that needs an empty string argument** drops it silently unless you pass `''` explicitly; verify with a probe that echoes argv.
- **Git Bash path mangling**: slash-prefixed flags of Windows tools are rewritten as paths (`schtasks /query` becomes a bad path). Double the slash (`//query`) or set `MSYS2_ARG_CONV_EXCL='*'` for the call. A double-quoted path ending in `\` escapes its closing quote; drop the trailing slash.
- **Git Bash inherits a different PATH order**: GNU `find` and `sort` shadow `find.exe` and `sort.exe` inside a `.bat` started from Git Bash.
- **The shell tool's working directory may reset between calls**: use absolute paths or `git -C <dir>` instead of `cd dir && cmd`.
- **Python on a pipe writes cp1252**: a non-ASCII character raises `UnicodeEncodeError`. Set `PYTHONUTF8=1` or run `python -X utf8`.
- **`Start-Process -Wait` leaves `$LASTEXITCODE` stale and has no timeout**: use `-PassThru` and read `.ExitCode`.
- **JSON with a BOM or UTF-16** fails parsers with an unexpected character at position 0: read it with the right encoding.

## Hangs

- A command that waits for input hangs forever with stdin attached to nothing: `gh` and package managers prompt for login or confirmation. Run them non-interactively (a flag, an env var) or with stdin closed.
- A console in QuickEdit mode freezes on a click until a key is pressed; this looks like a hang in an interactive wizard.
- A process left by an earlier interrupted run can hold the port or file your retry needs: check listeners (`Get-NetTCPConnection -LocalPort <port> -State Listen`) and the process list before relaunching.
