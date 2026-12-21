# Frida: hook a live process

Frida (frida.re) injects a JavaScript engine into a running process to intercept calls, read arguments, patch return values and trace execution without touching the binary on disk. Ghidra shows what a function does; Frida shows what it does right now, with real inputs. Find the function and its offset in Ghidra, then hook it with Frida. Prefer Frida when you need runtime values or when control flow is too obfuscated for static analysis.

## Install

Installing writes user-level state, so it is an option in the fix offer under [probe safety](../../SKILL.md#6-research-loop-hypothesise-probe-derive-repeat).

```powershell
uv tool install frida-tools
frida --version
```

Attaching to another user's process needs elevation; SIP-protected macOS system binaries are off-limits; on Linux, attaching to a process that is not your child may be refused by `kernel.yama.ptrace_scope`. Spawn the target as a child of Frida instead of attaching. Lowering `ptrace_scope` or using root is machine-wide state: [probe safety](../../SKILL.md#6-research-loop-hypothesise-probe-derive-repeat) makes it a fix-offer option or the unblocker.

## Find the target

```powershell
frida-ps | rg -i target
```

## frida-trace: zero-code start

```powershell
frida-trace -p <pid> -i "recv*"                          # exported functions by glob
frida-trace -f ./target -i "open"                        # spawn and trace from the start
frida-trace -p <pid> -m "-[NSURLSession dataTaskWithRequest:*]"   # Objective-C
```

It writes handler stubs under `__handlers__/`, one per function, each with `onEnter(log, args, state)` and `onLeave(log, retval, state)`; edit a stub and it hot-reloads. The fastest route from "what does this function receive?" to an answer.

## The agent API

```js
const openPtr = Module.getExportByName(null, "open");
const funcPtr = Module.getBaseAddress("target").add(0x1a3c); // stripped: offset from Ghidra

Interceptor.attach(openPtr, {
	onEnter(args) {
		send({ event: "open", path: args[0].readUtf8String(), flags: args[1].toInt32() });
	},
	onLeave(retval) {
		send({ event: "open_ret", fd: retval.toInt32() });
	},
});
```

Read memory with `readUtf8String()`, `readCString()`, `readByteArray(len)`. `Interceptor.replace(ptr, new NativeCallback(() => 0, "int", []))` stubs a function; it changes behaviour, so record it and why.

A Python host script (`frida.attach(pid)`, `session.create_script(source)`, `script.on("message", handler)`, `script.load()`) receives `send()` messages and prints structured output; run it with `uv run --with frida`.

## Output budget

Hooking a hot function (`malloc`, `read`) floods the context. Aggregate in the agent and report summaries (a count every thousand calls), filter on argument values or caller module, or batch and send on a timer.

## Gotchas

- `-p <pid>` attaches to a running process; `-f ./target` spawns it paused so early initialisation is caught (resume with `%resume` or `device.resume(pid)`).
- Stripped binaries have no export names for internal functions; compute the address from the module base plus the Ghidra offset.
- A crashing target kills the agent; script a respawn loop if crashes are expected.
- `onEnter` and `onLeave` run on many threads; keep shared state to simple counters.

## Cleanup

Kill processes you spawned, delete `__handlers__/` and session scripts, and confirm no `Interceptor.replace` remains in a long-running target; a forgotten replacement causes confusing behaviour later.
