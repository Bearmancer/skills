# Taxonomy of the debugging skill's references

Scope: `SKILL.md` and the 25 files under `references/`. Paths are relative to the skill folder. Routing quotes name the step or file that routes to each reference. The skill is an autonomous investigator: it generates its own hypotheses, researches in a loop, then offers the fix (`SKILL.md` steps 6 to 10). No reference tells the agent to stop and ask the user before the cause is found.

## Groups

1. Loop and evidence: build the red-capable loop, run the research loop, record what it shows.
2. Localising and explaining: find where a failure happens, or explain a cause without fixing it.
3. Fixing and verifying: take a confirmed cause to a proven fix, the offer and the QA.
4. Special failure kinds: build errors, flakes, performance and slow suites, no real runtime, agent runs, Windows shell failures.
5. Per-runtime: one file per language or binary kind, read once the runtime is known.
6. Per-tool: one file per debugging tool.

## 1. Loop and evidence

### feedback-loops.md

- Purpose: The menu of 11 ways to build a red-capable pass/fail loop, how to tighten it, the non-deterministic case, and what to do when no loop is possible (try reversible ways of making one, then report the cheapest unblocker).
- Routed: `SKILL.md` step 3.

### research-loop.md

- Purpose: Step 6 in full: the working record of hypotheses (internal, never a deliverable), the round procedure that requires evidence beyond code, deriving new hypotheses from new evidence, the three-framing reframe, the failed-round and failed-fix counters, the rebuttal before closing, and the two exits (confirmed and exclusive, or exhausted with the cheapest unblocker).
- Routed: `SKILL.md` step 6; `build-errors.md` section 4; `partial-evidence.md`.
- Replaces: the old hypothesis table in `setup-and-evidence.md` and the whole of `stuck.md`.

### hypothesis-sources.md

- Purpose: Where hypotheses come from, by bug class (HTTP 5xx services, services that will not start, CI-only failures, regressions, flakes, wrong output, hangs, network and auth, agent harnesses), how to search the web for an error without leaking private data, and the stale-reading checks.
- Routed: `SKILL.md` Route first table and step 6.

### setup-and-evidence.md

- Purpose: Environment map before attaching, the investigation log kept in the OS temp directory, output budgets, the evidence capture format and strength ladder, disconfirmation, state freshness, debugger failure signatures, cleanup, and parallel investigation rules.
- Routed: `SKILL.md` steps 1, 2 and 10.

## 2. Localising and explaining

### localise.md

- Purpose: Narrow where a failure happens: the layer, component boundaries, git bisect, backward trace to the origin, working versus broken, and triage trees for test and runtime errors.
- Routed: `SKILL.md` step 5.

### trace-mode.md

- Purpose: Explain why something happened without fixing it: observation kept apart from hypotheses, three default lanes, cross-check lenses, a rebuttal round, and a fixed report shape.
- Routed: `SKILL.md` Route first row "The user asks _why_ something happened".

## 3. Fixing and verifying

### fix-and-verify.md

- Purpose: From a confirmed cause to a verified fix: the toggle proof, the owner test red then green, the roughly 30-line over-fix check, defence in depth, the observability line, proving the fix on a copy before offering it, the offer format with its scenario-and-counterfactual options, the regression run, QA per product type, and the silent-failure scan.
- Routed: `SKILL.md` steps 7 to 10.

## 4. Special failure kinds

### build-errors.md

- Purpose: Fast lane for build, compile and type errors: detect the build system, fix one error at a time, treat a cache reset as a probe, and route the cases that change the fix offer.
- Routed: `SKILL.md` Route first row "Build, compile, type or lint errors".

### flaky.md

- Purpose: Classify intermittent failures by their rerun signature, check concurrent-run contention, forbid retry wrappers, wait on conditions rather than time, and find the test that pollutes a run.
- Routed: `SKILL.md` Route first row "Fails sometimes"; the rationalisation row "It's flaky, ignore it".

### performance.md

- Purpose: Measure before optimising a slow program or regression, and measure the bottleneck of a slow or flaky test suite (spawn counts, template-once fixtures, parallel-safe tests, the guardrail that a faster test must still fail when the product breaks).
- Routed: `SKILL.md` Route first row "Slow code, a perf regression, or a slow or flaky test suite".

### windows-shell.md

- Purpose: Windows shell failures, hangs and quoting traps: working patterns (measure the input, judge by artifact, background with a timeout, stop only your own PID), quoting and parsing traps, and hangs.
- Routed: `SKILL.md` Route first row "A shell command that hangs, misquotes or behaves oddly on Windows".

### partial-evidence.md

- Purpose: When the real operation cannot run here (paid API, hardware, isolated network), combine partial runtime signals by tier, state the defensible conclusion, and clean up the capture setup.
- Routed: `SKILL.md` Route first row "The real operation cannot run here".

### agent-self-debug.md

- Purpose: When an agent run loops, burns tokens, drifts or repeats a failing tool call: a failure-capture template, a pattern-to-cause table, contained recovery, and a report shape.
- Routed: `SKILL.md` Route first row "An agent run loops".

## 5. Per-runtime

Read when the runtime is known, before attaching a debugger or profiler (`SKILL.md`, after the Route first table). `native-binary.md` and `bundled-binary.md` also have a Route first row.

- `runtimes/python.md`: CPython, pytest, asyncio, Django and FastAPI; ways to attach, pdb commands, py-spy, silent-failure table.
- `runtimes/node.md`: Node, tsx, ts-node, Bun and Deno; launch flags, source-map failures, scripted CDP attach, silent-failure table.
- `runtimes/rust.md`: cargo and tokio; `dbg!` and `RUST_LOG`, rust-gdb and rust-lldb, sanitizers, rr, tokio-console.
- `runtimes/go.md`: Delve, goroutine states, the race detector, pprof, GODEBUG.
- `runtimes/native-binary.md`: stripped or closed native binaries; triage, dynamic tracing, Ghidra, pwndbg, Frida, pwntools, network capture.
- `runtimes/bundled-binary.md`: Bun, Node SEA, Deno, pkg, nexe, Electron, Tauri and PyInstaller binaries; identify the bundler, extract, read, verify.

## 6. Per-tool

- `tools/dap.md`: drive any DAP debugger through `scripts/dap.mjs`; routed from `SKILL.md` step 6 round procedure item 3.
- `tools/browser.md`: browser UI reproduction with a Playwright trace script on a throwaway profile; reached from `feedback-loops.md` item 4 and the QA table in `fix-and-verify.md`.
- `tools/ghidra.md`, `tools/frida.md`, `tools/pwndbg.md`, `tools/pwntools.md`: reached from `runtimes/native-binary.md` sections 3 to 5; `pwntools.md` also from `feedback-loops.md` item 11.

## Overlaps: the same topic in two or more places

- Silent failures: `fix-and-verify.md` ("Silent-failure scan"), `localise.md`, and a table or section in each `runtimes/` file.
- Toggle proof: `SKILL.md` step 7, the `fix-and-verify.md` toggle table, and the strength ladder in `setup-and-evidence.md`.
- Owner test, red, green and the 30-line check: `SKILL.md` step 8 and `fix-and-verify.md` "Red" and "Green".
- QA per product: `SKILL.md` step 10 and the `fix-and-verify.md` QA table.
- Gate and no-loop rule: `SKILL.md` step 3 and `feedback-loops.md`.
- Evidence strength ladder: `setup-and-evidence.md`. `partial-evidence.md` has its own tiered ladder, which is deliberate.
- Subagent lanes: `setup-and-evidence.md` (Parallel investigation), `research-loop.md` (reframe), `trace-mode.md` (Default lanes). The same permission rule appears in all three.
- Rebuttal round: `trace-mode.md` and `research-loop.md`.
- Bisect: `SKILL.md` step 5, `localise.md` and `feedback-loops.md` item 8.
- Fix offer and exhaustion report: `SKILL.md` steps 6, 9 and 10 give the rule; `fix-and-verify.md` and `research-loop.md` give the format.

## Self-containment

No file names another skill. Material that earlier versions delegated is folded in: the investigation log (`setup-and-evidence.md`), measure-before-optimise and slow-suite measurement (`performance.md`), and Windows shell essentials (`windows-shell.md`). `LICENSES.md` credits sources of ideas and is the one place upstream project names appear.

## Eval grading files

`evals/autonomous-rules.md` holds the normative grading rules for the autonomous loop (internal hypotheses, evidence beyond code each round, the pre-approved fix offer, report shape, no leftovers). `evals/grading.md` is the historical result write-up of one earlier run and links to it.
