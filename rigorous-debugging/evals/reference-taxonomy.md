# Taxonomy of the debugging skill's references

Scope: SKILL.md (181 lines) and the 22 files under `references\`, 23 files in total. The skill root is `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\`. Every size is a `wc -l` line count. "SKILL.md line N" means the line number in SKILL.md. Routing quotes come from SKILL.md, or from the named file for file-to-file routes.

## Groups

1. Loop and evidence: build the red-capable loop and record what it shows.
2. Localising and explaining: find where a failure happens, or explain a cause without fixing it.
3. Fixing, verifying and escalating: take a confirmed cause to a proven fix, or escalate when stuck.
4. Special failure kinds: failures with their own shape (build errors, flakes, no real runtime, agent runs).
5. Per-runtime: one file per language or binary kind, read once the runtime is known.
6. Per-tool: one file per debugging tool.

## 1. Loop and evidence

### feedback-loops.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\feedback-loops.md`
- Purpose: The menu of 11 ways to build a red-capable pass/fail loop, how to tighten it, and the cases for non-deterministic bugs and for when no loop is possible.
- Routed: SKILL.md line 63, "Full menu and tightening tactics: `references/feedback-loops.md`."
- Size: 45 lines

### setup-and-evidence.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\setup-and-evidence.md`
- Purpose: Environment map before attaching, the session record in LEDGER.md with its artifacts-to-revert list, output budgets, the evidence capture format and strength ladder, state freshness, debugger failure signatures, and parallel investigation rules.
- Routed: SKILL.md line 53, "Details: `references/setup-and-evidence.md`."; SKILL.md line 104, "Full rules: `references/setup-and-evidence.md`."
- Size: 95 lines

## 2. Localising and explaining

### localise.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\localise.md`
- Purpose: Narrow where a failure happens: the layer, component boundaries, git bisect, backward trace to the origin, working versus broken, and triage trees for test and runtime errors.
- Routed: SKILL.md line 88, "Techniques and triage trees for test, build and runtime errors: `references/localise.md`."
- Size: 100 lines

### trace-mode.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\trace-mode.md`
- Purpose: Explain why something happened without fixing it: observation kept apart from hypotheses, three default lanes, cross-check lenses, a rebuttal round, and a fixed report shape.
- Routed: SKILL.md line 22, row "The user asks _why_ something happened and wants an explanation, not a fix" leads to "`references/trace-mode.md`, then stop at the report".
- Size: 61 lines

## 3. Fixing, verifying and escalating

### fix-and-verify.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\fix-and-verify.md`
- Purpose: From a confirmed cause to a proven fix: the toggle proof, the owner test red then green, the roughly 30-line over-fix check, defence in depth, the observability line, the regression run, QA per product type, and the silent-failure scan.
- Routed: SKILL.md line 136, "Details and the over-fixing checklist: `references/fix-and-verify.md`."
- Size: 82 lines

### stuck.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\stuck.md`
- Purpose: The failed-round counter, the reframe with three orthogonal framings (obvious-but-missed, system boundary, violated invariant), when to question the architecture, and the format for escalating to the user.
- Routed: SKILL.md line 115, "How to run the reframe ... and the escalation format: `references/stuck.md`."
- Size: 82 lines

## 4. Special failure kinds

### build-errors.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\build-errors.md`
- Purpose: Fast lane for build, compile and type errors: detect the build system, fix one error at a time, and treat a cache reset as a probe, not a fix.
- Routed: SKILL.md line 23, row "Build, compile, type or lint errors" leads to "`references/build-errors.md` (fast lane; the build command is the loop)".
- Size: 69 lines

### flaky.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\flaky.md`
- Purpose: Classify intermittent failures by their rerun signature, check concurrent-run contention, forbid retry wrappers, wait on conditions rather than time, and find the test that pollutes a run.
- Routed: SKILL.md line 24, row "Fails sometimes, a different test each run, passes alone, CI-only" leads to "`references/flaky.md` before forming hypotheses"; SKILL.md line 179, rationalisation row "It's flaky, ignore it", "see `references/flaky.md`".
- Size: 87 lines

### partial-evidence.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\partial-evidence.md`
- Purpose: When the real operation cannot run here (paid API, hardware, isolated network), combine partial runtime signals by tier, state the defensible conclusion, and clean up the capture setup.
- Routed: SKILL.md line 26, row "The real operation cannot run here (paid API, missing hardware, blocked network)" leads to "`references/partial-evidence.md`"; SKILL.md line 72, "when the real operation is unreachable, follow `references/partial-evidence.md`."
- Size: 49 lines

### agent-self-debug.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\agent-self-debug.md`
- Purpose: When an agent run loops, burns tokens, drifts or repeats a failing tool call: a failure-capture template, a pattern-to-cause table, contained recovery, and a report shape.
- Routed: SKILL.md line 25, row "An agent run loops, burns tokens, drifts or keeps failing the same tool call" leads to "`references/agent-self-debug.md`".
- Size: 70 lines

## 5. Per-runtime

All six are routed by SKILL.md line 35: "The moment the runtime is known, read its reference before attaching anything: `references/runtimes/{python,node,rust,go,native-binary,bundled-binary}.md`." The `native-binary` and `bundled-binary` files also have a second route on line 27.

### runtimes/python.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\runtimes\python.md`
- Purpose: CPython, pytest, asyncio, Django and FastAPI: four ways to attach, pdb commands, `pytest -s`, py-spy for hangs, and a silent-failure table.
- Routed: SKILL.md line 35, brace member `python`.
- Size: 75 lines

### runtimes/node.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\runtimes\node.md`
- Purpose: Node, tsx, ts-node, Bun and Deno: launch flags, the tsx source-map failure under `node inspect`, scripted CDP attach, `exec()` queries, and a silent-failure table.
- Routed: SKILL.md line 35, brace member `node`.
- Size: 112 lines

### runtimes/rust.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\runtimes\rust.md`
- Purpose: cargo and tokio: `dbg!` and `RUST_LOG` first, rust-gdb and rust-lldb, nightly sanitizers, rr on Linux x86-64 only, tokio-console, and a silent-failure table.
- Routed: SKILL.md line 35, brace member `rust`.
- Size: 76 lines

### runtimes/go.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\runtimes\go.md`
- Purpose: Delve instead of gdb, goroutine states and what they mean, the race detector, pprof, GODEBUG, and a silent-failure table.
- Routed: SKILL.md line 35, brace member `go`.
- Size: 93 lines

### runtimes/native-binary.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\runtimes\native-binary.md`
- Purpose: Stripped or closed native binaries: first rule out a bundle, then triage, dynamic tracing, static analysis in Ghidra, runtime debugging with pwndbg and Frida, scripted repro with pwntools, fixing a binary you cannot recompile, and network capture.
- Routed: SKILL.md line 27, row "A binary without trustworthy source" leads to "`references/runtimes/native-binary.md`, or `bundled-binary.md` when the size and strings say bundled app"; also SKILL.md line 35, brace member `native-binary`.
- Size: 113 lines

### runtimes/bundled-binary.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\runtimes\bundled-binary.md`
- Purpose: Bun, Node SEA, Deno, pkg, nexe, Electron, Tauri and PyInstaller binaries: identify the bundler, extract the source, read it, and verify at runtime.
- Routed: SKILL.md line 27, the same row, as "or `bundled-binary.md` when the size and strings say bundled app" (written without the `references/runtimes/` prefix); also SKILL.md line 35, brace member `bundled-binary`.
- Size: 74 lines

## 6. Per-tool

SKILL.md line 35 reads "Tools with their own reference: `references/tools/{dap,browser,ghidra,frida,pwndbg,pwntools}.md`." That sentence has no trigger condition. Only `dap.md` and `browser.md` also have a situational route of their own.

### tools/dap.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\tools\dap.md`
- Purpose: Drive any DAP debugger through `scripts/dap.mjs` instead of a REPL: the command list, a STOP/ERR output contract, and an adapter table per runtime.
- Routed: SKILL.md line 100, "use `references/tools/dap.md` when the debugger speaks DAP"; SKILL.md line 35, brace member `dap`.
- Size: 77 lines

### tools/browser.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\tools\browser.md`
- Purpose: Browser UI reproduction with a Playwright trace script on a throwaway profile, reading the network before the action, and the rule that the user's own signed-in browser is used only through the browse or chrome-browser tools.
- Routed: SKILL.md line 142, "a web UI in a real browser (`references/tools/browser.md`)"; SKILL.md line 35, brace member `browser`. Also reached from `feedback-loops.md` item 4 and from the QA table in `fix-and-verify.md`.
- Size: 68 lines

### tools/ghidra.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\tools\ghidra.md`
- Purpose: Ghidra decompiler workflow for closed binaries: find functions by symbol, string and reference, rename and retype, patterns by bug type, and headless mode.
- Routed: SKILL.md line 35, catalogue sentence "Tools with their own reference: `references/tools/{dap,browser,ghidra,frida,pwndbg,pwntools}.md`." It has no trigger condition. In practice reached from `runtimes/native-binary.md` section 3.
- Size: 64 lines

### tools/frida.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\tools\frida.md`
- Purpose: Hook live native functions with frida-trace and the Interceptor API to see real arguments and return values.
- Routed: SKILL.md line 35, catalogue sentence "Tools with their own reference: `references/tools/{dap,browser,ghidra,frida,pwndbg,pwntools}.md`." It has no trigger condition. In practice reached from `runtimes/native-binary.md` section 4.
- Size: 63 lines

### tools/pwndbg.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\tools\pwndbg.md`
- Purpose: gdb with pwndbg's views (context, telescope, heap, checksec) for native crashes and heap state. Linux and WSL only.
- Routed: SKILL.md line 35, catalogue sentence "Tools with their own reference: `references/tools/{dap,browser,ghidra,frida,pwndbg,pwntools}.md`." It has no trigger condition. In practice reached from `runtimes/native-binary.md` section 4.
- Size: 56 lines

### tools/pwntools.md

- Path: `C:\Users\Lance\Dev\skills\.claude\worktrees\debugging\debugging\references\tools\pwntools.md`
- Purpose: Scripted interaction with a binary or service: a red test for a crash, a fuzz loop, and gdb integration.
- Routed: SKILL.md line 35, catalogue sentence "Tools with their own reference: `references/tools/{dap,browser,ghidra,frida,pwndbg,pwntools}.md`." It has no trigger condition. In practice reached from `runtimes/native-binary.md` section 5 and from `feedback-loops.md` item 11.
- Size: 73 lines

## Files not routed from SKILL.md

- Every reference file is named in SKILL.md, either directly or through the line 35 brace lists. `bundled-binary.md` appears on line 27 without the `references/` prefix, so a search for `references/` alone misses it.
- Four files are catalogued but have no trigger: `tools/ghidra.md`, `tools/frida.md`, `tools/pwndbg.md` and `tools/pwntools.md`. Each is named only in the line 35 sentence. A debugger reaches them through `runtimes/native-binary.md`, which names all four in its intro and in sections 3 to 5.

## Overlaps: the same topic in two or more places

- Silent failures: SKILL.md step 11, `fix-and-verify.md` ("Silent-failure scan"), `localise.md` ("Silent failures are the usual hiding place"), and a silent-failure table or section in `python.md`, `node.md`, `go.md`, `rust.md`, `native-binary.md` and `bundled-binary.md`.
- Escalation ladder: the SKILL.md step 8 table and the `stuck.md` counter table give the same rows.
- Toggle proof: SKILL.md step 9 item 3, the `fix-and-verify.md` toggle table, and `setup-and-evidence.md` (the strength ladder calls it the strongest).
- Owner test, red, green and the 30-line check: SKILL.md step 10 items 1 to 4 and `fix-and-verify.md` "Red" and "Green" sections.
- QA per product: SKILL.md step 11 and the `fix-and-verify.md` QA table.
- Gate and no-loop rule: SKILL.md step 3 and `feedback-loops.md` ("The gate, restated"; "When no loop is possible").
- Evidence strength ladder: SKILL.md step 7 and `setup-and-evidence.md`. `partial-evidence.md` has its own tiered ladder, which is deliberate.
- Subagent and tracer lanes: `setup-and-evidence.md` (Parallel investigation), `stuck.md` (How to run it), `trace-mode.md` (Default lanes). The same permission rule appears in all three.
- Rebuttal round: `trace-mode.md` ("Rebuttal and convergence") and `stuck.md` ("Rebuttal before closing").
- Bisect: SKILL.md step 5, `localise.md` ("Bisect history") and `feedback-loops.md` item 8.
- Backward trace, working versus broken, component boundaries: SKILL.md step 5 and `localise.md`, which expands each one. `stuck.md` framing B (system boundary) also covers the boundary idea.
- Debug-line tagging and cleanup greps: SKILL.md steps 2 and 12 (step 12 is the master list), `localise.md`, and the cleanup blocks in `python.md`, `node.md`, `go.md` and `rust.md`.
- Environment mapping: `setup-and-evidence.md` ("Map the environment") and the "Environment" blocks in `python.md`, `node.md`, `go.md` and `rust.md`, which repeat the same version and manifest checks.
- Race detector: `flaky.md` (real race) and `go.md` ("Race detector first"). The sanitizer material in `rust.md` and `native-binary.md` is related.
- Condition waits instead of sleeps: `flaky.md` ("Wait on conditions, not time"), `browser.md` ("Wait for state, not time") and the `go.md` row for `time.Sleep` in a test.
- Output budget: `setup-and-evidence.md` ("Output budget"), SKILL.md step 2 ("Bound every inspection"), and `frida.md` ("Output budget").
- Bundle detection: the `strings -n 12 | rg -i 'bun|...'` command appears in both `native-binary.md` ("First: is it really a native binary?") and `bundled-binary.md` step 1.
- The `strings -n` trap: `native-binary.md` (section 1) and `bundled-binary.md` (Gotchas item 1).
- Proxy interception: `partial-evidence.md` (tier 2) and `native-binary.md` ("Network capture").
- Find the polluter: `flaky.md` ("Find the test that pollutes") and `localise.md` (the line that points to `scripts/find-polluter.sh`).
- Attach recipes: debugpy in `python.md` and `tools/dap.md`; dlv in `go.md` and `tools/dap.md`; lldb-dap and codelldb in `rust.md` and `tools/dap.md`; Node in `node.md` and `tools/dap.md`. `node.md` gives the scripted CDP attach and points to `tools/dap.md` for the js-debug adapter (`node.md` line 62). `tools/dap.md` lists js-debug and points back to `node.md` for CDP (`tools/dap.md` line 8).
- Pwntools repro: `native-binary.md` section 5, `tools/pwntools.md` ("A red test for a crash"), the `fix-and-verify.md` QA row, and `feedback-loops.md` item 11.
- Review versus reframe: `partial-evidence.md` ("Verification review") and `stuck.md` ("Verification review is a different tool") point at each other on purpose. This is disambiguation, not duplication.

## Gaps

- Windows host: the environment is Windows, and several command blocks assume Unix tools. `command -v` in this Git Bash shows `strings`, `readelf`, `nm`, `objdump`, `lsof`, `gdb` and `ltrace` missing, while `ldd`, `tmux`, `strace`, `rg`, `dd`, `printf` and `sudo` are present. `bundled-binary.md` (step 1) and `native-binary.md` (section 1) start their triage with `strings`, so that step fails on this host and the file gives no Windows substitute. `setup-and-evidence.md` has one paragraph of Windows equivalents, `native-binary.md` gives a one-line Windows triage (dumpbin, sigcheck), `pwndbg.md` is Linux and WSL only, `rust.md` says rr is not on Windows, and `pwntools.md` is Linux first.
- No runtime file for the JVM (Java, Kotlin), .NET or Ruby. `build-errors.md` covers `pom.xml` and Gradle, and `tools/dap.md` lists netcoredbg (.NET) and rdbg (Ruby). The adapter table also lists lldb-dap for Swift and Zig, but there is no Swift or Zig runtime file.
- No database reference. `localise.md` ("Which layer") names Database and gives no technique for it.
- Named without a tool file: WinDbg and lldb (`native-binary.md`), mitmproxy (`partial-evidence.md` and `native-binary.md`), strace, ltrace and Process Monitor (`native-binary.md`), py-spy and memray (`python.md`), and tokio-console (`rust.md`). Each has commands inline but no reference of its own.
- No remote or container guidance. Attaching to a process in a container or on a remote host appears as a single phrase in `python.md` ("IDE, remote host, container"), with no recipe.
- Routing: `tools/ghidra.md`, `tools/frida.md`, `tools/pwndbg.md` and `tools/pwntools.md` have no situational route in SKILL.md (see above).
- Checked and nothing missing: the five scripts the files cite (`scripts/find-polluter.sh`, `scripts/hitl-loop.template.sh`, `scripts/dap.mjs`, `scripts/dap.test.ts`, `scripts/fixture-adapter.mjs`) and `LICENSES.md` all exist in the skill root, found with Glob.
