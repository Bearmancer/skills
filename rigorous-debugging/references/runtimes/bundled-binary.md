# Bundled-app binaries

Bun SEA, Node SEA, Deno compile, pkg, nexe, Electron, Tauri, PyInstaller: a runtime glued to a high-level bundle that is plaintext or decodable inside the binary. Triage and tracing match [native-binary.md](native-binary.md); static analysis does not. Recover the source and read it; do not decompile the runtime.

## Workflow

```
1 identify the bundler      2 locate the bundle      3 extract to disk
4 read the source (rg, Read; not Ghidra)              5 verify at runtime        6 fix or report
```

Step 3 is the unlock: once the source is on disk, it is a normal codebase.

## 1. Identify the bundler

```powershell
strings -n 12 .\target.exe | rg -i 'bun|node_modules|webpack|esbuild|deno|pkg/lib|electron|pyinstaller|nexe|NODE_SEA_FUSE|NODE_SEA_BLOB|tauri|ESZIP_V2|denort' | Select-Object -First 20
```

| Marker                                                              | Bundler                     | Source format                                                                                 |
| ------------------------------------------------------------------- | --------------------------- | --------------------------------------------------------------------------------------------- |
| `// @bun`, `@oven/bun-`, `bun-lockfile-format-v`                    | Bun (`bun build --compile`) | Plaintext JS, one large bundle                                                                |
| `NODE_SEA_BLOB`, `NODE_SEA_FUSE_fce680ab2cc467b6e072b8b5df1996b2:1` | Node SEA                    | Plaintext JS, unless built with `useCodeCache` (V8 cache) or `useSnapshot` (startup snapshot) |
| `pkg/prelude`, `pkg/lib/bootstrap.js`, `PAYLOAD_POSITION`           | pkg                         | Plaintext or V8 cached data                                                                   |
| `ESZIP_V2`, `denort`                                                | Deno compile                | eszip archive: readable after parsing with the `eszip` crate or `@deno/eszip`                 |
| `app.asar`, `Electron`                                              | Electron                    | `app.asar` archive, usually beside the binary; plaintext JS once extracted                    |
| `_MEIPASS`, `pyz`, `PyInstaller`                                    | PyInstaller                 | Compressed `.pyc`: `pyinstxtractor` then a decompiler                                         |
| `nexe`, `:::nexe::`                                                 | nexe                        | Plaintext JS appended to node                                                                 |
| `tauri::`, `wry`, `tao`                                             | Tauri                       | Two worlds: the JS front end here; the Rust core needs [native-binary.md](native-binary.md)                     |

When several match, the outer shell (Tauri, Electron) is first and the inner JS follows the second's format. A Node SEA fuse ending `:0` is an un-injected copy of node.

## 2 and 3. Locate and extract

- **Bun, nexe**: the JS is embedded as text. Find the start of `"use strict"` or the `// @bun` banner with the byte search in [native-binary.md](native-binary.md#1-triage), then carve bytes from that offset with a small script (read the file as bytes, slice from the earliest marker to the first long run of NUL bytes, write it out). The end is a heuristic: check that the tail of the output looks like JavaScript before trusting it.
- **Node SEA**: locate `NODE_SEA_BLOB` (a PE resource, a Mach-O section in the `NODE_SEA` segment, or an ELF note) and carve it; `strings` shows source only for SEAs built without code cache or snapshot. `node --build-sea` and `--experimental-sea-config` build blobs; they do not inspect one.
- **pkg**: carve at the offset in the `PAYLOAD_POSITION:<n>` marker.
- **Deno**: carve at the `ESZIP_V2` offset and walk it with the eszip parser; `deno info` works only on source files.
- **Electron**: `bunx @electron/asar extract app.asar ./extracted/`. For an asar embedded in the executable, use a Pickle-aware extractor that validates the JSON header (`{"files":`) before claiming a match; four-byte pattern matches are false positives.
- **PyInstaller**: `uv run python pyinstxtractor.py ./target`, then decompile the `.pyc` files (`decompyle3` for 3.7 to 3.8, `pycdc` for newer bytecode); fall back to `pyi-archive_viewer`. Do not run the binary and snoop its temp extraction directory: it executes untrusted code and catches only a time window.

## 4. Read the source

```powershell
rg -n '^function |^const \w+ = (function|\(.*\) =>)' extracted-bundle.js | Select-Object -First 10
rg -n 'api_key|baseURL|model' extracted-bundle.js
rg -aoP 'var \w+=\x22[^\x22]+\x22' extracted-bundle.js | Select-Object -First 50    # resolve minified constants
```

Minified bundles need a parser that respects template literals (track `${...}` depth, nested backticks and quoted strings) and that tracks a function's parameter list before its body, or destructured parameters `f({a, b})` are miscounted as the body.

## 5. Verify at runtime

- **Bun-compiled**: `./target --inspect` (default port 6499; open the printed URL in debug.bun.sh) or `$env:BUN_INSPECT='localhost:9229/dbg'` before running it. `$env:BUN_CONFIG_VERBOSE_FETCH='curl'` prints every `fetch` and `node:http` request as a curl command with headers and body: the best Bun-specific runtime evidence. Record both variables and remove them at cleanup.
- **Node SEA, pkg, nexe**: real Node, so `--inspect` usually works.
- **Electron**: `--inspect=9229 --remote-debugging-port=9223`; the renderer appears in `chrome://inspect`.
- No real call possible: [../partial-evidence.md](../partial-evidence.md).

## Gotchas

1. `strings` output loses short text ([strings -n gotcha](native-binary.md#1-triage)); extract from bytes.
2. A cached old binary is not the latest version: installers skip downloads when a cached copy exists. Compare `--version` with the vendor's version manifest before trusting what you read.
3. Case-insensitive filesystems (NTFS, APFS) treat `cVR.txt` and `CVR.txt` as one file; prefix or hash-suffix extracted names.
4. Bun's runtime adds tens of megabytes of unrelated package names; filter them out when fingerprinting.
5. Source maps are rarely shipped; treat the bundle as obfuscated and resolve constants by their assignments.
6. Extracted proprietary source is the vendor's property: never commit it or paste it publicly, and delete it at cleanup.

## Silent failures

Dead code left by tree-shaking (verify it runs before reasoning from it); `process.env.X` baked in at build time so runtime env has no effect; `import.meta.url` returning a virtual path inside the binary; worker sub-bundles carrying their own dependency copies; look-alike minified names in one module.

## Cleanup

Delete extracted bundles and asar or PyInstaller extraction directories, strings dumps and helper parsing scripts, after checking the investigation log's list.
