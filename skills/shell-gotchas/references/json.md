# JSON

- **A BOM or UTF-16**, usually from Windows PowerShell 5.1's `>` or `Out-File`. Python's `json.load` and `JSON.parse` reject a BOM, and `jq` takes one but not UTF-16. In Python open the file with `encoding='utf-8-sig'`; for the rest, save it again as UTF-8 without a BOM.
- **Trailing commas and comments.** PowerShell 7's `ConvertFrom-Json` accepts both; `jq` and Windows PowerShell 5.1 do not. Writing the result back drops the comments, so edit a commented config as text.
- **`ConvertTo-Json` stops at depth 2** and writes `System.Collections.Hashtable` below it, with a warning only in PowerShell 7. Always pass `-Depth`.
- **`ConvertTo-Json` writes an enum as its number** (`Monday` is `1`), so a state read back never equals its name. Make it a string first: `"$($_.State)"`.
- **A one-item array piped to `ConvertTo-Json`** loses its brackets. Pass it as an argument: `ConvertTo-Json @($x)`.
- **Backslashes.** `C:\Users` inside JSON is an invalid escape, and each layer that a command crosses can halve a doubled one. Write forward slashes.
- **Counting in a saved API response.** It is one line, so a line count (`rg -c`) says 1 whatever it holds. Take the field out first (`--jq .body`), or count matches with `rg --count-matches -F`.
- **Quotes in an inline filter** get lost on some routes: [arguments.md](arguments.md). `--jq '.items[] | [.name, .state] | @tsv'` joins without any.
