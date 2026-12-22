# JSON

- **A BOM or UTF-16**, usually [from Windows PowerShell 5.1](powershell.md#files). `JSON.parse` and a Python file opened as UTF-8 reject a BOM; `jq` takes it, but not UTF-16. In Python open the file as `utf-8-sig`, or as `utf-16`. For the rest, read it and save it again in PowerShell 7.
- **Trailing commas and comments.** PowerShell 7's `ConvertFrom-Json` accepts both; `jq` and Windows PowerShell 5.1 do not. Writing the result back drops the comments, so edit a commented config as text.
- **`ConvertTo-Json` stops at depth 2** and writes `System.Collections.Hashtable` below it, with a warning only in PowerShell 7. Always pass `-Depth`.
- **`ConvertTo-Json` writes an enum as its number** (`Monday` is `1`), so a state read back never equals its name. Make it a string first: `"$($_.State)"`.
- **A one-item array piped to `ConvertTo-Json`** loses its brackets. Pass it as an argument: `ConvertTo-Json @($x)`.
- **Backslashes.** `C:\Users` inside JSON is an invalid escape, and each layer that a command crosses can halve a doubled one. Write forward slashes.
- **Counting in a saved API response.** It is one line, so a line count (`rg -c`) says 1 whatever it holds. Take the field out first (`--jq .body`), or count matches with `rg --count-matches -F`.
- **Quotes in an inline filter** get lost on some routes: [arguments.md](arguments.md). `--jq '.items[] | [.name, .state] | @tsv'` joins without any.
