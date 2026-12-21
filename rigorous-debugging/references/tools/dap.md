# DAP client: drive the debugger's protocol, not its text

Debuggers already speak the Debug Adapter Protocol (DAP), structured JSON over stdio or TCP. Driving DAP beats screen-scraping a `gdb` or `pdb` prompt for the reason an API beats OCR: structured stops, variables and errors. When the debugger has a DAP adapter, use [dap.mjs](../../scripts/dap.mjs) (no dependencies; runs under Bun, or Node 22.18 or 24.2 and later, the floor its `import.meta.main` entry check needs) instead of parsing a REPL.

| Situation                                                                             | Use                                                                                     |
| ------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| Source-level debugging of Python, Go, Node, C/C++/Rust with breakpoints and variables | `dap.mjs`                                                                               |
| Browser-served JavaScript or anything already in Chrome                               | scripted CDP ([../runtimes/node.md](../runtimes/node.md))                               |
| A stripped binary with no symbols                                                     | Ghidra plus Frida ([ghidra.md](ghidra.md), [frida.md](frida.md))                        |
| A debugger with no DAP mode                                                           | pwndbg, under the output budget in [../setup-and-evidence.md](../setup-and-evidence.md) |

## Driving it

`dap.mjs` is a REPL: a debug session lives long, so run it as a background process, write one command per line to its stdin, and watch its stdout. Every execution-control answer prints one line starting `STOP:`, so a watcher on that prefix wakes you at a breakpoint hit instead of polling.

```
bun <skill>/scripts/dap.mjs
```

| Command                                                  | Effect                                                                                            |
| -------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| `launch <adapter> <program> [args...]`                   | Spawn a stdio adapter (an executable, or a `.mjs` adapter) and launch the program                 |
| `attach <host:port>`                                     | Connect to a listening adapter over TCP and attach                                                |
| `break <file>:<line>` / `rmbreak <file>:<line>`          | Set or remove a source breakpoint                                                                 |
| `continue`, `step`, `next`, `stepin`, `stepout`, `pause` | Execution control; each prints a `STOP:` line at the next stop                                    |
| `stack [limit]`                                          | TSV backtrace, bounded                                                                            |
| `scopes`                                                 | Scopes of the top frame and their variable references                                             |
| `vars <ref>`                                             | Variables under a reference from `scopes` (references are per session; always run `scopes` first) |
| `eval <expr>`                                            | Evaluate in the top frame                                                                         |
| `threads`, `sessions`                                    | Thread list, session state                                                                        |
| `terminate`, `quit`                                      | End the debuggee, exit the REPL                                                                   |

## Output contract

- Tables are TSV with a header row and a size cap; overflow prints `TRUNCATED: rows dropped=N bytes dropped=M`, never a silent cut.
- After each continue or step: `STOP: stopped reason=<why> threadId=<id> <frame> at <file>:<line>:<col>`; on exit, `EXIT: terminated`.
- Errors are one classified line: `ERR: invalid-args | no-session | adapter-failed | unverified-breakpoint | timeout | terminated | adapter-error`. The token names the recovery; see the failure-signature table in [../setup-and-evidence.md](../setup-and-evidence.md).
- Each request has a timeout (`DAP_TIMEOUT_MS` overrides it) and the session survives the timeout.
- `DAP_DEBUG=1` logs raw protocol traffic and dropped malformed frames to stderr.

Adapter quirks it already handles: debugpy needs `console: "internalConsole"` and withholds `initialized` for unknown adapter IDs, and flushes it lazily, so the client launches before awaiting it; lldb-dap reports launch `success` unreliably and `threadId: 0` on the entry stop, so the client trusts events over the response flag.

## Adapters

| Runtime                  | Adapter    | Install                                               | Launch                      |
| ------------------------ | ---------- | ----------------------------------------------------- | --------------------------- |
| Python                   | debugpy    | `uv pip install debugpy`                              | `debugpy-adapter`           |
| Go                       | dlv        | `go install github.com/go-delve/delve/cmd/dlv@latest` | `dlv dap`                   |
| C, C++, Swift, Rust, Zig | lldb-dap   | ships with LLVM and Xcode command-line tools          | `lldb-dap`                  |
| C, C++, Rust             | codelldb   | VS Code extension binary                              | stdio                       |
| JavaScript, TypeScript   | js-debug   | `@vscode/js-debug`                                    | stdio                       |
| .NET                     | netcoredbg | GitHub releases                                       | stdio                       |
| Ruby                     | rdbg       | `gem install debug`                                   | stdio                       |

`debugpy-adapter` sits in the scripts folder of the interpreter that `uv python find` prints; give its full path when that folder is not on PATH.

A missing adapter is the fix to offer (installing it changes the machine, so [probe safety](../../SKILL.md#probe-safety) makes it a fix-offer option or the unblocker); a scraped REPL is no substitute.

## Example (Python)

```
launch /path/to/debugpy-adapter myscript.py
break myscript.py:12
continue
STOP: stopped reason=breakpoint threadId=1 compute at myscript.py:12:1
stack
scopes
vars 6
eval total
continue
terminate
quit
```

`terminate` and `quit` are part of the session.

## Tests

[dap.test.ts](../../scripts/dap.test.ts) drives the client against [fixture-adapter.mjs](../../scripts/fixture-adapter.mjs), a deterministic fake adapter: `bun test <skill>/scripts/dap.test.ts`.
