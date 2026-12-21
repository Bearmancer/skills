# Node.js, tsx, ts-node, Bun, Deno

Launch recipes, the inspector protocol, the `node inspect` CLI, and the tsx source-map failure that costs people days.

## Environment

```powershell
node --version
rg -n '\x22(scripts|engines|type)\x22' package.json
Get-ChildItem node_modules/.bin/tsx*, node_modules/.bin/ts-node*, node_modules/.bin/vitest* -ErrorAction SilentlyContinue
Get-Command bun, deno -ErrorAction SilentlyContinue
rg -n '\x22(sourceMap|inlineSources)\x22' tsconfig.json
```

Check debug ports 9229 and 9230 are free, or deliberately attach to whoever holds them.

## The tsx plus `node inspect` silent failure

tsx transpiles each `.ts` file on the fly with an inline source map. V8 registers the module under its `.ts` path, so it shows in `scripts`, but **the `node inspect` CLI does not resolve source-mapped line numbers reliably**: `sb('session.ts', 285)` shows as pending and **never fires**, and `breakpoints` happily lists it. Workarounds:

| Workaround                           | When                              | Cost                               |
| ------------------------------------ | --------------------------------- | ---------------------------------- |
| A `debugger;` statement in source    | You can edit; the CLI is required | A source edit to record and revert |
| Chrome DevTools (`chrome://inspect`) | A GUI is acceptable               | Not a CLI                          |
| Debug the built `dist/` JavaScript   | Source maps work end to end       | A rebuild per change               |

`debugger;` is the most reliable.

## Launch

```powershell
node --inspect-brk=9229 dist/index.js          # break on the first line
node --inspect=9229 dist/index.js              # attach without blocking; pair with debugger;
node --inspect-wait=9229 dist/index.js         # wait for a debugger, then run
node --enable-source-maps --inspect dist/index.js

node --inspect-brk=9229 --import tsx index.ts  # tsx through the loader (not tsx watch: it reloads the inspector per change)
node --inspect-brk -r ts-node/register src/index.ts

bun --inspect-brk src/index.ts                 # Bun speaks WebKit Inspector, not V8: use debug.bun.sh, not chrome://inspect
bun test --inspect-brk

deno run --inspect-brk --allow-all src/main.ts # native V8; the smoothest TypeScript debugging
vitest --inspect-brk --no-file-parallelism     # one worker, or breakpoints never fire
```

## Scripted attach over CDP

The inspector serves discovery endpoints: `/json` lists targets and `/json/version` gives the WebSocket debugger URL. Drive it with the Chrome DevTools Protocol instead of scraping CLI text:

```powershell
Invoke-RestMethod http://127.0.0.1:9229/json/version
```

```js
const CDP = require("chrome-remote-interface");
const { webSocketDebuggerUrl } = await fetch("http://127.0.0.1:9229/json/version").then((r) => r.json());
const client = await CDP({ target: webSocketDebuggerUrl });
await client.Runtime.enable();
await client.Debugger.pause();
```

With Playwright already in play, `await context.newCDPSession(page)` gives the same. None of this applies to Bun's WebKit protocol. For source-level stepping through a DAP adapter (`js-debug`), see [dap.md](../tools/dap.md).

## `node inspect` CLI

`node inspect 127.0.0.1:9229` attaches. At `debug>`: `c` continue, `n` next, `s` step in, `o` out, `pause`, `bt`, `scripts`, `sb(N)` / `sb('file', N)` (unreliable under tsx), `cb(...)`, `breakpoints`, `watch('expr')`, `exec('expr')`, `repl`, `restart`, `kill`.

`exec('expr')` evaluates any expression in the paused frame and is the strongest tool here. Queries that settle common hypotheses in one line:

```js
exec("process.env.RELEVANT_VAR");
exec("Object.keys(process.env).filter(k => k.startsWith(\"ANTHROPIC\"))");
exec("this.config");
exec("JSON.stringify(state.usage)"); // undefined or all-zero usage: the call failed
exec("state.messages.at(-1)?.stopReason"); // "error" packed into a success message
exec("this.client.baseURL"); // hard-coded versus env-configured
exec("res.statusCode");
exec("res.headersSent");
exec("process.version");
exec("process.cwd()");
exec("process.argv");
```

## Silent failures

| Signal                                   | Meaning                                             |
| ---------------------------------------- | --------------------------------------------------- |
| HTTP 200 with `content: ""`              | An error was swallowed                              |
| An LLM call answered in under a second   | Too fast for a real call; something short-circuited |
| `usage.totalTokens === 0`                | The SDK returned a stub without calling             |
| `stopReason: "error"` with empty content | An error packed into a "success"                    |
| Unhandled rejection with no log          | A missing `await`, or `.catch(() => {})`            |
| `try { await x() } catch {}`             | Eaten, no log                                       |
| `void somePromise()`                     | Explicit opt-out of error propagation               |
| A callback that never fires              | The error happened before it was scheduled          |
| `res.json(...)` called twice             | The second call is silent on some Express versions  |

Make one loud with a tagged `console.error('[DEBUG-a4f2]', ...)`, recorded and reverted at cleanup.

## Memory leaks

When memory grows across requests or test runs, compare heap snapshots instead of reading code:

1. Warm the process up, then write a snapshot: `node --inspect` and DevTools Memory, or from code `require("node:v8").writeHeapSnapshot()` (it returns the file name). Snapshots hold every string in the heap, secrets included: record each file and delete it at cleanup.
2. Run the suspect operation N times (N large enough to dwarf noise, for example 1000), force a collection (`node --expose-gc`, then `global.gc()`), and write a second snapshot.
3. Load both in DevTools, pick **Comparison**, sort by size delta. Objects whose count grew by about N are the leak; their **Retainers** path names what holds them (a listener never removed, a module-level cache or `Map`, a closure kept by a timer).

As a red test, assert on growth, not on an absolute number: record `process.memoryUsage().heapUsed` after `global.gc()`, run the operation N times, collect again, and fail when the growth per iteration exceeds a bound. `node --heapsnapshot-near-heap-limit=2` writes snapshots automatically before an out-of-memory crash.

## Long-running processes

Run the inspected process and the debugger client in two separate terminals or background shells (on Unix, two tmux sessions; capture a pane non-blockingly with `tmux capture-pane -p -t <session> -S -50`). Record both and stop both at cleanup.

When CLI debugging keeps fighting source maps, many simultaneous watches or murky async stepping, it is fair to suggest switching to the DevTools GUI in one sentence, as an option, not a demand.

## Cleanup

```powershell
git diff | rg 'debugger;|console\.(log|error)\(.*DEBUG|\[DEBUG-'   # revert every hit
```

Stop inspector-attached processes you started (find them by port 9229 or 6499 for Bun) and confirm the ports are free.
