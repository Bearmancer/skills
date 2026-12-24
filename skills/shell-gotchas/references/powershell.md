# PowerShell

## Parsing and strings

Parse-check a script before you rerun it; a quoting mistake then shows without running anything:

```powershell
$errors = $null
[void][System.Management.Automation.Language.Parser]::ParseFile($file, [ref]$null, [ref]$errors)
$errors
```

- **`"$var?x"` resolves empty and `"$n:abc"` too**, since `?` and `:` read as part of the name; `"$n: x"` is a parser error. Write `${var}` or `$($var)`.
- **`$env:LOCALAPPDATA\npm\pnpm.cmd` as an expression** fails with `Unexpected token '\npm...'`. Quote it, and start it with `&`.
- **A curly quote** (U+2019, U+201C, U+201D) counts as a straight one: it ends the string, or breaks it. Build it with `[char]0x2019`.
- **A backtick in `-like`** is the escape character, so a pattern with one silently matches nothing. Use `.Contains()`.
- **`-replace` with a boolean pattern** (`$s -replace $t.Contains('x')`) turns it into the text `True` and deletes every `true`. Pass a string.
- **`-f` binds tighter than `+`**, and as a bare argument it is just text. Use parentheses: `Write-Output ('{0}/{1}' -f ($n + 1), $x)`.
- **`<<<` and a bare `---` between commands** are errors. For the first use a file, for the second `Write-Output '---'`.
- **`$Host`, `$PID` and `$Error` are taken**, as parameter names too: `Cannot overwrite variable Host`.

## Values

- **Output of a program is an array of lines, or one string when it prints one line.** On an array `.Length` counts lines and `.Substring()` runs on each; on the string `[0]` is a character. Take `@(cmd)` to index lines and `(cmd) -join "`n"` for text.
- **A single pair collapses:** `@(@('k', 'v'))` is two strings. Write `@(, @('k', 'v'))`. A web form built the wrong way can post single characters and still answer 204, so read the setting back.
- **Setting a property on filtered items** (`($items | Where-Object ...).value = 'x'`) works for one match and throws for more. Loop over them.
- **`Select-Object -Unique` treats all `[pscustomobject]` as equal** and keeps the first. Use `Sort-Object <key> -Unique`.
- **PowerShell 7 parses an ISO date in JSON into a `[datetime]`,** which has no string methods. Format it with `.ToString('yyyy-MM-dd')`.
- **Data that may be missing** gives `Cannot index into a null array`. Test for `$null` first; the null is the finding.

## Errors

- **`catch` sees only terminating errors**, and most cmdlet failures are not. Add `-ErrorAction Stop` to the call inside `try`.
- **`Write-Error` is terminating under `$ErrorActionPreference = 'Stop'`**, inside a `catch` too, so the cleanup after it never runs. Report with `Write-Warning`, clean up, then `throw`.
- **`-ErrorAction SilentlyContinue` on a query** makes a failed query look like "not found". Use `Stop` in a `try`, and treat the catch as unknown.
- **`NativeCommandError` around a program's ordinary stderr** is Windows PowerShell 5.1: progress bars and usage text look like a crash. Read stdout and `$LASTEXITCODE`. With `$ErrorActionPreference = 'Stop'`, redirecting stderr (`2>&1`, `2>$null`) throws there even when the program succeeded.
- **`UnauthorizedAccess` on a script** is Windows PowerShell 5.1's default policy. Start it with `powershell -ExecutionPolicy Bypass -File x.ps1`.
- **`2>&1` puts stderr among the data**, which breaks `ConvertFrom-Json`. Leave stderr alone.

## Exit codes

- **`$LASTEXITCODE` belongs to the last program in the pipeline**, and only once it ends: `| Select-Object -First 1` stops the program early and leaves an old or wrong value. Capture first, filter after: `$out = cmd; $code = $LASTEXITCODE`.
- **`Start-Process` never sets it.** Use `-PassThru` and read `.ExitCode`.
- **A script passes on no exit code by itself.** After a failing program, `pwsh -File x.ps1` exits 0 and `pwsh -Command '...'` exits 1, whatever the code was. End both with `exit $LASTEXITCODE`.
- **Exit 1 can be an answer:** no match (`rg`, `findstr`), not an ancestor (`git merge-base --is-ancestor`). Where `$PSNativeCommandUseErrorActionPreference` is on with `Stop`, it throws; set it to `$false` around that call.

## Files

- **`[` and `]` in a path are wildcards:** `Test-Path`, `Get-Content` and `Remove-Item` miss a file that exists. Use `-LiteralPath`.
- **`Compress-Archive` with a recursive file list** puts every file at the root of the zip. Pass the top-level items.
- **`Rename-Item tv TV` on a folder** fails in Windows PowerShell 5.1 (`Source and destination path must be different`). Rename through a temporary name, or use PowerShell 7.
- **`-Filter` takes one pattern.** Make one call for each, or use `-Include` with `-Recurse`.
- **Windows PowerShell 5.1 writes UTF-16** with `>` and `Out-File`, and a BOM with `-Encoding utf8`. PowerShell 7 writes UTF-8 without one.
- **`Select-String -SimpleMatch` leaves `.Matches` empty**, so a count of them is 0. Match on `[regex]::Escape($text)`.
- **`$env:APPDATA` already ends in `Roaming`**, and `$env:LOCALAPPDATA` in `Local`.
- **A `PATH` entry must be a folder.** One that names an `.exe` is ignored without an error. A shell that is already open keeps its old `PATH`: test an install from a new process.
- **`Cannot run a document in the middle of a pipeline`:** the name resolved to a file that is not a program, like a broken shim. Look at `(Get-Command <name>).Source`.

## Windows objects

- **`Win32_Process.Name` ends in `.exe`; `Get-Process`'s `ProcessName` does not.** Anchor a pattern with `(\.exe)?$`.
- **A service path with `\"` in it**, from a Bash-style escape inside single quotes, is stored as written and the service cannot start. Write `'"C:\a b\x.exe" -arg'`.
- **`Win32_Service.PathName` is read-only to `Set-CimInstance`.** From PowerShell 7, use `sc.exe config <name> binPath= '"C:\a b\x.exe" -arg'`, with the space after `=`; from 5.1 the inner quotes [need `\"`](arguments.md#fixes).
- **`Get-Volume -FileSystemLabel`** can miss a mounted volume. **Seen once.** Compare `Get-CimInstance Win32_LogicalDisk`, whose field is `VolumeName`.
- **PowerShell from the Microsoft Store** fails where the installed one works: `Get-WindowsOptionalFeature -Online` with `Class not registered` or a hang, `Get-AppxPackage` with `Operation is not supported on this platform`. **Seen once.** `(Get-Process -Id $PID).Path` under `WindowsApps` shows it is the Store's. For features use `dism.exe /Online /English /Get-FeatureInfo /FeatureName:<name>`, which needs elevation, or run the cmdlet in Windows PowerShell 5.1.
- **`winget` fails with `InternetOpenUrl() failed. 0x80070490`** on a VPN while `curl.exe` reaches the same URL. WinINET keeps proxy flags for each VPN connection, and that entry lacks the direct flag. Under `HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings\Connections`, byte 8 of the value named after the connection is 8 and should be 9: read the value, set `$b[8] = $b[8] -bor 1`, and write it back as `Binary` while connected. A new process picks it up.
- **`winget install` exits -1978335107** (`not permitted from an administrator context`) for a portable package in user scope from an elevated shell. **Seen once.** Run it from a normal shell, or through a one-time scheduled task with `-RunLevel Limited`.
