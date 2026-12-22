# Quotes and arguments between programs

## See what arrives

Write `argv.py`, then put `uv run argv.py` where the program's name was, with the same arguments, in the same shell:

```python
import sys

print(sys.argv[1:])
```

`(Get-Command <name>).Source` shows what a name runs. For one that ends in `.cmd` or `.bat`, put a one-line `argv.cmd` in the program's place, so that the probe crosses the same layer: `@uv run "%~dp0argv.py" %*`.

## What each route loses

| From                   | To                 | What arrives                                                                                                                             |
| ---------------------- | ------------------ | ---------------------------------------------------------------------------------------------------------------------------------------- |
| PowerShell 7           | an `.exe`          | Everything, `''` included. A `$null` variable passes no argument.                                                                        |
| Windows PowerShell 5.1 | an `.exe`          | Inner `"` stripped (`.name+"\|"` arrives as `.name+\|`), and `''` dropped.                                                               |
| Git Bash               | an `.exe`          | Quotes intact, but an argument that starts with `/` is [rewritten](git-bash.md#paths) as a path.                                         |
| Any of them            | a `.cmd` or `.bat` | `cmd` parses the line again: `&`, `\|` and `^` act wherever they stand outside double quotes, and inner `"` are lost or end the quoting. |
| PowerShell             | Git's `bash.exe`   | In an argument without a space, `'` opens a quote that swallows what follows, and `*` expands.                                           |

## Fixes

- **A `.cmd` shim, no inner quotes** (`az`, `npm.cmd`): PowerShell and Git Bash add double quotes only around an argument with a space. Give it one, or in PowerShell wrap it yourself.

  ```powershell
  az version --query '"keys(@)[?@==''azure-cli'']"'
  az version --query "keys(@)[?@ == 'azure-cli']"
  ```

- **A `.cmd` shim, with inner quotes:** go round it. Pass the value in a file, call the `.exe` that the shim starts, or take the raw output and filter it in PowerShell.
- **Windows PowerShell 5.1:** write an inner quote as `\"` and an empty argument as `'""'`, or run the command in PowerShell 7, where that `\"` would arrive with its backslash.
- **An option value that holds quotes** (`-File "C:\a b\x.ps1"` as one argument): single-quote the whole of it.
- **`Start-Process -ArgumentList`** joins its items with spaces and quotes none of them. Put the quotes inside: `-ArgumentList 'x.py', '"a b"'`.
- **A command inside a JSON config** (a hook, a task runner) is split by that tool's own rules. Keep it free of nested quotes: `pwsh -NoProfile -File "C:/path/script.ps1"`.
