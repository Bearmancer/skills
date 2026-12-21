# Native binaries without trustworthy source

Stripped production builds, closed third-party libraries, vendored binaries whose docs are wrong, firmware, CTF targets. The workflow order matters; doing it out of order wastes days. Tool details: [ghidra.md](../tools/ghidra.md), [pwndbg.md](../tools/pwndbg.md), [frida.md](../tools/frida.md), [pwntools.md](../tools/pwntools.md).

## First: is it really a native binary?

Many "binaries" are a runtime with a high-level bundle inside (Bun, Node SEA, Deno compile, pkg, nexe, Electron, Tauri, PyInstaller). Decompiling their runtime wastes hours while the app source sits recoverable.

```powershell
(Get-Item .\target.exe).Length / 1MB   # 50 MB or more for a "simple CLI": suspect a bundle
```

On Linux or macOS, `file ./target` and `du -h ./target`.

Then run the [bundler fingerprint](bundled-binary.md#1-identify-the-bundler). Any hit: continue there. Native (ELF, Mach-O or PE, small, no hits): continue.

## The workflow

```
1 triage           what kind of binary is this?          minutes
2 dynamic tracing  what does it call?                    minutes
3 static analysis  what does it do? (Ghidra)             tens of minutes to hours
4 dynamic debug    confirm hypotheses at runtime          per hypothesis
5 scripted repro   lock the bug as a red script           -
6 fix or report
```

Triage output tells you where to look in Ghidra; do not skip to step 3.

## 1. Triage

Linux and ELF:

```bash
file ./target                     # format, bits, dynamic or static, stripped or not
readelf -h ./target               # ELF header, entry point
readelf -d ./target; ldd ./target # needed and resolved libraries
nm -D ./target; objdump -T ./target   # dynamic symbols (imports)
nm ./target | head                # empty: stripped
checksec --file=./target          # NX, PIE, RELRO, canary, FORTIFY
strings -n 8 ./target | rg -i 'http|/api/|error|debug|version' | head -50
```

Windows PE: `dumpbin /headers /imports /dependents` (Visual Studio tools) or `objdump -x`; `sigcheck` for signature and version; Sysinternals `strings -n 8 .\target.exe | rg -i 'http|/api/|error|debug|version' | Select-Object -First 50` for strings.

**`strings -n N` silently drops anything shorter than N** between non-printable bytes. With `-n 8`, a template `<X>\n${x}\n</X>` comes out as `<X>\n</X>`, and a reader concludes the template is empty. Use `strings` for fingerprinting only; for any extraction whose correctness matters, read bytes. Write this to a scratch file outside the project (on the revert list) and run `uv run python <scratch>/byte_search.py <binary> <needle>`:

```python
import sys

data, needle = open(sys.argv[1], "rb").read(), sys.argv[2].encode()
offsets, i = [], data.find(needle)
while i >= 0:
	offsets.append(i)
	i = data.find(needle, i + 1)
print(len(offsets), offsets[:20])
if offsets:
	print(repr(data[max(0, offsets[0] - 100) : offsets[0] + 200]))
```

If the binary can be rebuilt from C or C++ source, reproduce the crash under sanitizers before reading machine code (MSVC: `/fsanitize=address`; Linux and macOS below):

```bash
CFLAGS='-g -O1 -fsanitize=address,undefined' CXXFLAGS='-g -O1 -fsanitize=address,undefined' make clean all && ./target
```

The report names the invalid access and the allocation or free stack, often ending the hunt.

Record a triage summary in the investigation log: type, architecture, libraries, security flags, interesting strings, first hypothesis surface.

## 2. Dynamic tracing

Linux:

```bash
strace -f -o trace.out ./target args        # -e trace=network | file to filter
ltrace -f -o ltrace.out ./target            # library calls
```

Windows: Process Monitor (filter on the process) for file, registry and network activity; Process Explorer for handles and DLLs; ProcDump (`procdump -e -ma <pid>`) for a crash dump; WinDbg (`windbg -z dump.dmp`, then `!analyze -v`, `k`) to read it.

macOS: with System Integrity Protection on, `dtruss`/`dtrace` produce **zero events** for system and notarised binaries; that is SIP, not a bug. Use metadata (`otool -h`, `otool -l`, `otool -L`, `nm -u` imports, `nm -gU` exports, `codesign -dv --entitlements :- ./target`), `lldb` (not gdb, which needs code-signing and is unreliable on arm64), and the app's own logging (`log stream --predicate 'process == "target"' --level debug`). `DYLD_INSERT_LIBRARIES` is stripped for restricted or platform binaries and rejected under hardened runtime with library validation; check `otool -l ./target | rg -A2 __RESTRICT` and the `codesign -d` flags before blaming the shim.

| Observation                                   | Hypothesis                               |
| --------------------------------------------- | ---------------------------------------- |
| Opens an unexpected config path               | Reads config you did not know about      |
| `connect()` to an outside address             | Depends on or phones an external service |
| `getenv("X")` returns NULL                    | Expected env var not set                 |
| Repeated `poll`/`epoll_wait` with no progress | Stuck on I/O; look downstream            |
| A SIGSEGV caught by its own handler           | Crash recovery hiding the real bug       |
| `dlopen("libfoo.so.42")`                      | Plugin loading; check the plugin path    |

## 3. Static analysis

Open Ghidra once triage and tracing narrow it to "something in function X". Stay in the Decompiler view; drop to the Listing only when it gives up. See [ghidra.md](../tools/ghidra.md).

## 4. Dynamic debugging

Confirm static hypotheses at runtime with pwndbg ([pwndbg.md](../tools/pwndbg.md)): break at the flagged address, inspect `context`, `telescope` pointers, step instructions. Watchpoints catch the **write that corrupts** a value rather than the later crash: `watch *(<type> *)<addr>` (gdb) or `watchpoint set expression -- <addr>` (lldb); hardware slots are few, so remove broad ones. Hook live functions without source with Frida ([frida.md](../tools/frida.md)).

## 5. Scripted reproduction

Lock the bug with a pwntools script that sends the trigger and asserts the fixed behaviour (or the absence of the crash); it is the binary's red test. See [pwntools.md](../tools/pwntools.md).

## 6. Fixing a binary you cannot recompile

1. **Fix the source** and rebuild, if you have it: the normal fix path.
2. **Binary patch** for a byte or a branch: record the offset and the original bytes first, then write the new bytes at that offset with a scratch script (open the file `r+b`, `seek`, `write`).
3. **Shim** the buggy function with `LD_PRELOAD` (Linux) or `DYLD_INSERT_LIBRARIES` (macOS).
4. **Report upstream** with the triage summary, the pwntools repro, the decompiled function, the root-cause hypothesis and a patch sketch.

## Network capture, when the bug is on the wire

Run the target through mitmproxy with a per-process proxy and CA only, as [local interception](../partial-evidence.md#tiers-strongest-first) describes (`HTTPS_PROXY=http://127.0.0.1:8888`). A target that ignores env proxies is a reason to fall back to the other evidence tiers there.

## Silent failures

Ignored libc return codes (`read`, `write`, `malloc`); a signal handler that swallows SIGSEGV; `setjmp`/`longjmp` skipping cleanup; `errno` or `GetLastError` never read; asserts compiled out of release builds; reads through a dangling pointer that look valid until they do not.

## Cleanup

Record and then remove: debugger sessions, core and crash dumps, `trace.out`/`ltrace.out`, strings dumps (they can hold secrets), scratch Ghidra projects, shim libraries, binary patches (restore the original bytes), the mitmproxy process and its per-process CA file.
