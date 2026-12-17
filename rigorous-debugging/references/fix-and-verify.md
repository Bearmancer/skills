# Fix and verify

From a confirmed cause to a fix that is proven, minimal and hardened, checked against the scenario the user actually ran.

## Toggle proof, before any fix

Examples of the toggle that `SKILL.md` step 7 requires. Run it on a copy or a reversible path, with the undo written to the investigation log first:

| Suspected cause                                | Toggle                                                      |
| ---------------------------------------------- | ----------------------------------------------------------- |
| An env var overrides a library default wrongly | Unset it: the bug goes away. Set it again: the bug returns. |
| An async task is not awaited                   | Add `await`: gone. Remove it: back.                         |
| A third-party SDK uses a hard-coded URL        | Monkey-patch the SDK to the env URL: gone. Unpatch: back.   |
| A race on shared state                         | Add a lock: gone under load. Remove it: back under load.    |

Without a toggle you have a correlation, a strong hypothesis, not a mechanism. Run one more round. Record in the log: the mechanism paragraph, the evidence, the toggle sentence ("with X the repro gives good; reverting X gives bad"), and the fix scope.

If the cause truly is external (a third-party outage, a platform limit), write down what was checked, then add handling for it plus monitoring that will show the next occurrence.

## Red

1. **Owner test first.** Find the test that already owns this contract at the strongest boundary and run it on the pre-fix code. Failing for this bug: it is the red proof. Passing but on the path: extend it with the failing case (a table row, a fixture case) instead of adding a parallel test. No owner: write a new test.
2. **Correct seam.** The test must exercise the real bug pattern as it occurs at the call site. A seam that is too shallow (one caller when the bug needs several, a unit test that cannot recreate the chain) gives false confidence. If no correct seam exists, report that as a finding: the architecture prevents locking this bug down. Do not invent a seam through internals to make a test pass.
3. **Name and message.** The test name reads like a bug report (`refinement_turn_returns_empty_content_when_provider_returns_401`, not `test_bug_fix`), and its failure output alone shows what is broken.
4. **Minimal infrastructure.** Do not start the whole server if a unit test at the right seam captures the mechanism.
5. **Watch it fail**, and keep the verbatim output. If the red was forced by mutating code or a fixture, `diff` against the pre-edit copy (`setup-and-evidence.md`, "Cleanup") to prove the mutation landed.
6. **Deterministic red.** The red proof must fail on every pre-fix run (three of three). An owner test that fails only sometimes is not the proof. For a race, write a test that forces the interleaving: inject the delay at the suspected window (monkeypatch the slow call to sleep, hold a lock or event between the two steps) so the pre-fix code fails every time; the injected delay lives only in the test and is fault injection, not a fix.

A test written after the fix may pass with the fix reverted; then it locks something else. The proof is two outputs: red without the fix, green with it.

## Green

The smallest change that fully removes the mechanism, at the source.

Signs of over-fixing:

- "just in case" null checks or try/except around other code;
- refactoring neighbouring functions "while I'm here";
- new configuration options the bug did not need;
- new abstractions "to make this cleaner";
- renamed variables, reformatted files, optimisations.

A diff above roughly 30 lines that is not a deliberate refactor means either more than the bug is being fixed, or the cause was deeper than confirmed: return to confirmation. Note rough surrounding code as a follow-up instead of touching it. Refactor only after green, and only what the fix itself made untidy.

**Never make the symptom disappear by swallowing the error**: no empty `catch`, no `except: pass`, no logging a warning and returning a default. A fallback is a product decision, not a debugging fix; if one seems right, it is a labelled option in the fix offer, never the default.

## Harden: defence in depth

When invalid data caused the bug, one check at one place can be bypassed by another code path, a refactor or a mock. Validate at each layer the data crosses:

1. **Entry point**: reject clearly invalid input at the API boundary (empty, missing, wrong type).
2. **Business logic**: check the data makes sense for this operation.
3. **Environment guard**: refuse dangerous operations in the wrong context (for example, refuse `git init` outside the temp directory while tests run).
4. **Debug context**: record enough (inputs, cwd, stack) to diagnose the next occurrence, through the project's logger.

Map every checkpoint the data passes, add the check, then test each layer by bypassing the one before it. Different layers catch different paths; all four together make the bug structurally impossible, not merely fixed.

## Close the observability gap

If diagnosis cost extra rounds because state was invisible (no line said which branch ran, what the value was, whether a fallback engaged), that invisibility is a defect next to the bug. Ship one permanent log line at that decision point with the fix: level chosen for its reader, data in structured fields, through the project's designated logger. If the project deliberately does not log, skip it. The test: a line whose ongoing reader you can name belongs to the fix; a line that only served this session is an artifact and is removed at cleanup.

## Prove the fix before offering it

The red and green above happen before the user is asked, on a copy or another reversible path, so the offer is a verified result and not a proposal:

- **Source or test change**: work in a scratch copy of the tree outside the project (or a throwaway branch or worktree), show the owner test red on the pre-fix code and green with the change, and keep the diff.
- **A live service's config, data or install**: prepare the exact change and its undo, apply it to a copy of the config or a throwaway instance this session started, and prove what you can read-only (the parser accepts it, the port is free, the migration dry-runs). Say which part is unproven and why.
- **A fix that is destructive or weakens security** (delete a database, disable authentication, kill a process the session did not start): do not run it, even on the real system as a "test". Describe it as a labelled option and prove the non-destructive alternatives instead.

## Offer the fix

Once the cause is determined and the fix is prepared, offer it through the user-question tool (`AskUserQuestion`; with no such tool, make it exactly one closing question as the last line of the message). One question, two to four options, each with a short scenario and the counterfactual (what happens if the user does not pick it). Always include the recommended fix, any real alternative, and report only. Mark the recommended option and say why in one clause.

Example, for a service returning HTTP 500 because its database file is locked by a stale second instance:

- **Start the service against a private copy of the data directory (recommended).** Scenario: a second copy started at boot (PID 4120) holds the lock on the live database file; restoring the page from a copy of the data, which this session proved works, needs no process to be stopped. Without it the 500 returns on every request. Non-destructive, so your earlier "apply your recommended fix" covers it.
- **Stop the stale instance (PID 4120) and restart the service.** Scenario: it removes the lock at the source, so the live data is served again. Without it the lock persists. Destructive to that one process, so it needs its own yes even if you pre-approved the recommended fix.
- **Report only.** You get the cause and the eliminated alternatives; nothing changes.

Rules for the offer:

- Ask once. An answer already in the user's request counts ("apply your recommended fix") for non-destructive options only; the user's own words are the approval, nothing else is. A destructive or security-weakening option always needs its own explicit answer, even when it is the recommended one.
- Never present the offer before the cause is confirmed and the alternatives eliminated; asking earlier is the consultant failure to avoid.
- Destructive or security-weakening options appear only as explicitly labelled options and are never executed without their own explicit answer.
- After the answer, run unattended to completion: apply, regression run, QA on the original scenario, cleanup, report. Asking again mid-way means the offer was incomplete.

## Regression run

Run the full suite for the affected package, not only the new test, and the build. A newly broken test means the mechanism you changed was load-bearing elsewhere; that failure is evidence, not noise. Return to confirmation with it.

## QA: use the system as the user does

| Product             | QA means                                                                                                                                                                                        |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| CLI tool            | Run the real command end to end in a shell; capture exit code, stdout, stderr and side effects (files written).                                                                                 |
| HTTP API            | Start the real server; hit the endpoint that reproduced the bug with real auth; read status, headers and body.                                                                                  |
| Web UI              | Drive a real browser through the exact flow (`tools/browser.md`); capture snapshot, console and network. Not curl: a browser has cookies, storage, service workers, client JS and viewport CSS. |
| Agent or LLM flow   | Re-run the prompt that failed; capture tool calls, messages and usage. Zero usage means it is still failing silently.                                                                           |
| Background job      | Trigger through the normal entry (API call, schedule, message), tail the worker logs, check the completion state; do not call the worker function directly.                                     |
| MCP server          | Invoke the tool through a real client, not only a health probe; the handshake is sometimes where the bug lives.                                                                                 |
| Native binary       | Re-run the exact crashing command and input; capture exit code, signal and any core dump; re-run the pwntools repro.                                                                            |
| Long-running daemon | Run fresh for as long as the bug took to appear; watch memory, handles and CPU throughout. Short QA misses leaks and accumulated state.                                                         |

"Fix verified" means the **original** failing scenario, re-run, now gives the correct output. If it cannot be re-run (the data state is gone), build the closest equivalent, document the difference, and tell the user when it is material.

## Silent-failure scan

Whatever the product, audit the fix and its neighbours for: HTTP 2xx with an empty or default body; `ok: true` with an error in a sub-field (`stopReason: "error"`, `status: "failed"`); zero token usage on an LLM response; exit 0 with a traceback on stderr; a recovered and ignored panic; a promise, task or goroutine failure with no handler; a swallowed catch; a success-shaped response whose semantic field says failure; a write that reads back stale; a job marked complete whose side effect never happened; a cache hit returning stale data with no refresh. Runtime-specific patterns are in each `runtimes/` file.

Do not fix what you find; it is out of scope. Record each as a follow-up (file:line, the pattern, a one-line fix sketch, the risk if left) and list them in the report.
