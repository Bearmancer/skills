## Process and shell blocks

- git-bash has no `pgrep`/`pkill`: list with `tasklist //FI "IMAGENAME eq <exe>.exe"`.
- Guard-blocked, with the form to use instead:
  - inline `powershell`/`pwsh -c`: write a `.ps1` file and run `pwsh -File`;
  - `cmd //c` (any `cmd`): run the command directly, or as a `.bat` file;
  - `grep`/`egrep` (including `grep -v`), never recommended: `rg` where shell `rg` runs, else the Grep tool;
  - `Get-ChildItem`: `fd -u <pattern> <path>`. Paths from media or user data can contain brackets or `!` and need `-LiteralPath` semantics: quote the literal path.
- Guard-safe forms (use these first): `tasklist //FI`; Python: write a `.py` file then `uv run <file.py>` (no `uv run --quiet`, no `uv run python <file>`, no `-c`, no PEP 723); JSON body: write it to a file then `curl -d @file` (inline `-d` JSON gets mangled). One blocked word kills the whole pipeline before it starts, so split stages into separate calls.
- `read` refuses binary/NUL files: fall back to a bounded PowerShell line-range dump; verify the end line.
- Python printing a non-ASCII character (an arrow, a dash) to a piped stdout fails with `UnicodeEncodeError: 'charmap' codec can't encode character`, because a pipe on Windows uses cp1252. Set `PYTHONUTF8=1` for the run, or pass `-X utf8` to the interpreter.
