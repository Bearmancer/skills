# Git Bash

## Paths

- **A `/` at the start of an argument, or after its `=`, is rewritten as a Windows path** on its way to a Windows program: `schtasks /query` fails with `'C:/Program Files/Git/query'`, and `cmd /c` opens a prompt instead. Double the slash (`schtasks //query //tn X`), or turn it off for the call with `MSYS2_ARG_CONV_EXCL='*'`. For `gh api`, leave the first slash out.
- **Only arguments are rewritten.** `/c/Users/me` inside a script reaches Python or Bun as it stands and does not exist. Write `C:/Users/me` there.
- **`"C:\dir\"` never closes**, since `\"` is an escaped quote: `unexpected EOF while looking for matching '"'`. Drop the last slash, or use forward slashes.

## Quoting

- **`$` inside double quotes is Bash's.** `pwsh -c "1..2 | ForEach-Object { $_ }"` sends Bash's own `$_`, the last word of the command before it. Use single quotes, or a `.ps1` file.
- **`.cmd` shims** parse their arguments again: [arguments.md](arguments.md).

## Which program runs

- **Git's tools come first on `PATH`, for child processes too.** A `.bat` started from Git Bash gets GNU `find` and `sort`, so `find /c /v ""` walks the whole of `C:`. In the `.bat`, write `%SystemRoot%\System32\find.exe`.
- **From PowerShell, bare `bash` can be WSL's** `C:\Windows\System32\bash.exe`. Call `C:\Program Files\Git\bin\bash.exe`.
- **`pgrep`, `pkill` and `/usr/bin/time` are missing.** List with `tasklist //FI "IMAGENAME eq node.exe"`; time with the `time` keyword, or with `date +%s%N` before and after.

## Output

- **Many Windows programs print `\r\n`**, `jq` and Python among them. In `$(...)` each line but the last keeps its `\r`, so a comparison or a path built from it fails. Strip it with `tr -d '\r'`; `jq` has `-b`.
- **`pwsh ... > file` adds one `\r\n`** to text whose lines end in `\n`. `Invoke-Formatter` then stops with `Cannot determine line endings`. Write the file inside PowerShell, with `Set-Content -NoNewline`.
- **`schtasks /query /xml` says UTF-16 in its header and prints single bytes.** Export with `Export-ScheduledTask`, and import with `Register-ScheduledTask -Xml`.
