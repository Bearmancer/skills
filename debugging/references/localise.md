# Localise

Find where the failure happens before deciding why. Each technique below narrows the search space; use the one the evidence points to.

## Which layer

```
UI / frontend      -> console, DOM, network tab
API / backend      -> server logs, request and response
Database           -> queries, schema, data integrity
Build tooling      -> config, dependencies, environment (see build-errors.md)
External service   -> connectivity, API changes, rate limits
The test itself    -> is the assertion right? (a false negative)
```

## Instrument component boundaries

When the system has several components (CI to build to signing; API to service to database), add diagnostics at **each boundary** and run once:

- log what data enters the component and what leaves it;
- verify env and config propagate across the boundary (print `SET` or `UNSET`, never the value of a secret);
- check state at each layer.

The run shows which boundary turns good data bad. Then investigate only that component. Tag every line `[DEBUG-<4hex>]` and record it for cleanup.

## Bisect history

```bash
git bisect start
git bisect bad                     # current commit is broken
git bisect good <known-good-sha>
git bisect run <loop-command>      # exit 0 = good, 1-124 = bad, 125 = skip
git bisect reset
```

The loop command from step 3 is the oracle. A flaky loop poisons bisection; raise the reproduction rate first.

## Trace backward to the origin

Bugs often show deep in the call stack (a file created in the wrong directory, a database opened at the wrong path). The instinct to fix where the error appears treats a symptom.

1. **Observe the symptom**: `git init failed in packages/core`.
2. **Find the immediate cause**: the line that does it, `execFile('git', ['init'], { cwd: projectDir })`.
3. **Ask what called it, with which value**: `projectDir = ''`, and an empty `cwd` resolves to `process.cwd()`, the source tree.
4. **Keep going up** each caller until you reach the origin: a test read `context.tempDir` before `beforeEach` set it.
5. **Fix at the source** (make the early read throw), then harden the layers below (see `fix-and-verify.md`).

When you cannot trace by reading, capture the stack at the point of the dangerous operation, **before** it runs:

```ts
console.error("[DEBUG-a4f2] git init", { directory, cwd: process.cwd(), stack: new Error().stack });
```

In tests, write to stderr (`console.error`, `print(..., file=sys.stderr)`): loggers are often silenced. Run and filter with `rg '\[DEBUG-a4f2\]'`, then read the stacks for the test file and line that trigger it.

If an artifact appears during a test run and you do not know which test makes it, bisect the tests with `scripts/find-polluter.sh` (see `flaky.md`).

## Compare working with broken

- Find similar code in the same codebase that works.
- If you are implementing a known pattern, read the reference implementation **completely**; skimming a pattern guarantees a partial copy.
- List every difference between working and broken, however small. Do not assume any of them cannot matter.
- List what the broken code depends on: other components, settings, environment, and the assumptions it makes.

## Triage trees

### A test fails after a change

```
Did the change touch code the test covers?
  yes -> is the test or the code wrong? Outdated test: update it. Bug: fix the code.
Did the change touch unrelated code?
  yes -> a side effect: check shared state, imports, globals, fixtures.
Was the test already intermittent?
  yes -> flaky.md
```

Run it alone, then with verbose output, then serially (`--runInBand`, `-p no:xdist`, `-count=1`) to rule out pollution.

### A runtime error

```
"Cannot read property 'x' of undefined" / AttributeError on None
  -> something is null that should not be: trace where the value comes from, backward.
Network error / CORS
  -> URLs, headers, server CORS config; read the actual request and response.
Render error / blank screen
  -> error boundary, console, component tree.
Wrong behaviour, no error
  -> instrument the boundaries above and verify the data at each step;
     suspect a swallowed error (an observability gap).
```

### Build failure

See `build-errors.md`.

## Silent failures are the usual hiding place

When the symptom is "nothing happened" or "it returned empty", look first for an error that was raised and discarded: HTTP 2xx with an empty or default body; `ok: true` with an error token in a sub-field; exit 0 with a traceback on stderr; a recovered panic; an unawaited promise or task; `catch {}` or `except: pass`; a write that succeeded but reads back stale. Make the error loud temporarily (tagged and recorded), and restore at cleanup. Each runtime reference lists its own silent-failure patterns.
