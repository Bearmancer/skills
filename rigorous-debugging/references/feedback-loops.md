# Feedback loops

A loop is a command that goes red on this bug and green once it is fixed. Everything later in the skill consumes it: bisection, hypothesis tests, the regression test, the final QA. Build the right one and the bug is mostly fixed.

## Ways to build one, in rough order

1. **Failing test** at whatever seam reaches the bug: unit, integration or end-to-end. Prefer amplifying an existing failing test over inventing a new one.
2. **HTTP script** (`curl.exe`, `Invoke-RestMethod`, `httpie`) against a running dev server, asserting status, headers and body.
3. **CLI invocation** with a fixture input, diffing stdout against a known-good snapshot.
4. **Automated browser session** (Playwright, or the host's browser tools) that drives the UI and asserts on DOM, console or network; see [tools/browser.md](tools/browser.md).
5. **Replay a captured trace**: save a real request, payload or event log to disk and replay it through the code path in isolation.
6. **Throwaway harness**: a minimal subset of the system (one service, mocked dependencies) that reaches the bug path with one call.
7. **Property or fuzz loop**: for "sometimes wrong output", run a thousand random inputs and look for the failure mode.
8. **Bisection harness**: when the bug appeared between two known states (commit, dataset, version), automate "boot at state X, check" and hand it to `git bisect run`.
9. **Differential loop**: the same input through the old and new version, or two configs, with the outputs diffed.
10. **Human-in-the-loop script**: last resort, when a person must click. Copy [hitl-loop.template.sh](../scripts/hitl-loop.template.sh), edit the steps, and run it (Git Bash on Windows) so the human follows prompts and the captured answers come back as `KEY=VALUE` lines. Keep signing in as a `step`; capture observations, never credentials.
11. **Binary targets**: a pwntools script that sends the trigger input and asserts on the output or exit signal; see [tools/pwntools.md](tools/pwntools.md).

## Tighten it

Treat the loop as a product. Once you have one:

- **Faster**: cache setup, skip unrelated initialisation, narrow the test scope.
- **Sharper**: assert the specific symptom (the wrong value, the exact message), not "did not crash".
- **More deterministic**: pin time, seed random number generators, isolate the filesystem with a per-run temp directory, freeze or record the network.

A 30-second flaky loop is barely better than none; a 2-second deterministic one is a debugging superpower.

## Non-deterministic bugs

The goal is a **higher reproduction rate**, not a clean repro. Loop the trigger a hundred times, run in parallel, add load, narrow timing windows, inject delays at the suspected race. A 50% failure rate is debuggable; 1% is not, so keep raising it. Then read [flaky.md](flaky.md) to classify the intermittence before forming hypotheses.

## When no loop is possible

Work through the menu above before concluding there is none, and try the reversible ways of making one: a captured artifact the system already holds (logs, a core or crash dump, a saved request, a state file), a recording proxy, temporary tagged instrumentation that you record and revert. When the real operation itself cannot run here (paid API, hardware, network isolation), [partial-evidence.md](partial-evidence.md) describes how to combine partial runtime signals into a defensible conclusion.

If nothing works, that is exhaustion: give the [not-fixed report](../SKILL.md#10-execute-unattended-verify-clean-up-report) with each loop approach tried and why it failed as its `Eliminated:` lines, and the single cheapest [unblocker](research-loop.md#unblocker), usually one of:

- access to the environment that reproduces it;
- a redacted captured artifact: HAR file, log dump, core dump, or a screen recording with timestamps;
- permission to add temporary instrumentation in that environment.
