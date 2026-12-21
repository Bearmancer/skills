# Ghidra: read compiled code as C

Ghidra (github.com/NationalSecurityAgency/ghidra) decompiles machine code into readable C. For a binary without source, its decompiler is the starting point, not `strings`, hex or `objdump -d`. Use it for closed third-party libraries, vendored binaries that contradict their docs, malware analysis, CTF targets and firmware.

## Install

Download a release and run `ghidraRun` (`ghidraRun.bat` on Windows). It needs the JDK its release notes name (`java -version`). Installing it changes the machine, so it is an option in the fix offer under [probe safety](../../SKILL.md#6-research-loop-hypothesise-probe-derive-repeat).

## First-time workflow

1. Start Ghidra; File, New Project, Non-Shared, named `debug-<binary>`. Record the project path for cleanup.
2. File, Import File; accept the detected format.
3. Double-click the imported binary and accept analysis with default options (seconds to tens of minutes).
4. Work in the CodeBrowser: the **Listing** (disassembly) and the **Decompiler** (reconstructed C, the real value).

## Find the right function fast

- **Symbol Tree**: `Functions` (stripped binaries show `FUN_00401234`), `Imports` (does it call `system`, `strcpy`, `curl_easy_perform`?), `Exports`.
- **Search, For Strings**, then right-click a string, References, Show References: jumps to the code that uses the error message you saw at runtime.
- **Search, Memory** for magic bytes, signatures and constants.
- **References, Find References to** on a function or address walks the call graph backwards.

## Make the decompiler readable

On the three to five functions that matter:

1. Rename variables (`L`); the name propagates.
2. Set types (`Ctrl+L`); parse known headers via File, Parse C Source, then assign struct types to pointers so field accesses resolve.
3. Edit the function signature (`F`); return and argument types propagate to callers.

## Patterns by bug type

- **Overflow**: `memcpy`, `strcpy`, `sprintf` with non-constant sizes; size arithmetic without bounds checks; user input inside a length calculation.
- **Missing auth check**: from the handler entry, does the code return early when a flag is unset? An absent check is the bug.
- **Hard-coded URLs, keys, paths**: string search for `http`, `/etc/`, `bearer`, `api_key`.
- **Plugin loading**: imports `dlopen`, `dlsym`, `LoadLibrary`, `GetProcAddress`; the strings near them name the plugins.

## Headless

```powershell
& "$env:GHIDRA_INSTALL_DIR\support\analyzeHeadless.bat" <project-dir> <project-name> -import <binary> -postScript <script>
```

For repeated analysis: dump function signatures, find `system()` calls with constant arguments, rename functions by their string references.

## Notes inside the project

Bookmarks and end-of-line comments act as an in-project journal; if the project is kept, they become documentation.

## Gotchas

- Large binaries need more heap: raise `MAXMEM` or the `-Xmx` value in `support/launch.properties`.
- Save often; autosave is not instant.
- Complex functions hit the decompiler timeout (`WARNING` comments); raise it under Edit, Tool Options, Decompiler.
- Signedness is often wrong; retype when integer behaviour matters.
- Unusual architectures may need processor-module tweaks.

## Not the right tool when

You have the source (read it); the bug is in your own fresh build (rebuild with `-g` and use pwndbg); you only need linked libraries (`ldd`, `otool -L`, `readelf -d`) or strings.

## Cleanup

Delete the scratch project if it was disposable, and stop any `analyzeHeadless` processes. If the project is kept, say so in the report.
