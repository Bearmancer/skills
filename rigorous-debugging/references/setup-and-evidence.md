# Setup and evidence

How to map the ground before attaching, how to record the session so it can be undone, and how to treat what you observe.

## Map the environment

Read the manifest to identify the runtime, then open its reference in `runtimes/`:

| Runtime       | Manifest                                                            |
| ------------- | ------------------------------------------------------------------- |
| Python        | `pyproject.toml`, `uv.lock`, `requirements*.txt`, `.python-version` |
| Node, Bun     | `package.json` (`scripts`, `engines`, `"type": "module"`), lockfile |
| Rust          | `Cargo.toml`, `rust-toolchain*`                                     |
| Go            | `go.mod`                                                            |
| Native, mixed | `Makefile`, `CMakeLists.txt`, the binary itself (`file <path>`)     |

Then answer each question. Any "not sure" means you are not ready to attach.

| Question                                                              | Why it matters                                                                                         |
| --------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| What actually launches the process?                                   | Wrappers (`uv run`, `tsx`, `cargo run`, supervisors) change how debugger flags propagate.              |
| Is a debug port in use, or another instance running?                  | Attach to it or stop it deliberately; never compete silently.                                          |
| Are symbols, source maps and debug info present and correct?          | Release builds, stripped binaries and broken source maps put breakpoints on the wrong lines, silently. |
| Does the path need env vars, config files or tokens to reach the bug? | A missing variable often takes an early-return path that looks like the bug.                           |
| Is there an existing failing test or known repro?                     | Amplify it rather than inventing one.                                                                  |
| Will a watcher or hot reloader restart the process mid-session?       | Restarts drop inspector connections and invalidate breakpoints; turn them off first.                   |
| Is the code you are reading the code that runs?                       | A stale build, cached wheel, wrong symlink or `dist/` ahead of `src/` makes every reading wrong.       |

On Windows, the Unix commands in the runtime references have equivalents: `Get-NetTCPConnection -LocalPort <port> -State Listen` for `lsof -i :<port>`, `Get-Process` and `Stop-Process -Id <pid>` for `pgrep`/`pkill` (name the parent process before stopping anything), and a background shell or a separate terminal for `tmux` sessions.

## Record the session

Use the `ledger` skill for any session beyond a one-round fix: one `##` section in the repo's `LEDGER.md`. It must hold:

- **Environment snapshot**: runtime and version, entry command, ports, git HEAD and whether the tree was clean, which references you read.
- **Hypotheses** with status, distinguishing evidence and the two-word fix.
- **Failed-round counter**, which drives the escalation ladder in `stuck.md`.
- **Artifacts to revert**: every temporary edit, process, port, scratch file, env override, proxy setting and debugger project, each with its revert command.
- **Findings**, verbatim, with timestamps and sources.
- **Final fix**: file paths and the test path.

**Record, then modify.** Before running anything that creates a file, opens a port, changes source or alters system state, write the artifact and its revert command into the list. Then run it. One list means one walk at cleanup, and a session interrupted midway can be reverted or resumed without guessing.

## Hypothesis table

Write the table before the first edit and before the first probe; a list written after probing is a story about what you already saw. One row per hypothesis, three to five rows, ranked:

| # | Hypothesis (axis) | Prediction: changing Y makes the bug go away | Distinguishing evidence (value, file:line, log, breakpoint) | Fix in two words | Result |
| - | ----------------- | -------------------------------------------- | ----------------------------------------------------------- | ---------------- | ------ |

Spread the rows across axes: user-code logic, library behaviour, environment and config, async and timing, shared state, an observability gap (the error is raised but swallowed), build-versus-runtime (the code you read is not the code that runs), and binary level. Two rows with identical distinguishing evidence are one; find a real alternative. Fill **Result** as probes land; the user often re-ranks the table instantly, so show it.

## Output budget

Bound every inspection before running it. Set a frame count, element count or byte range (`bt 10`, `memory read 0x1000 -c 32`, `frame variable --children-count 10 user`, `head -c 4000`); ask for the value that separates hypotheses, not the whole object; page further only when the bounded result says it is needed. Treat any command whose output size you cannot predict as needing a limit. This is not etiquette: a flooded context buries the decisive observation.

## Evidence

### Capture format

```
<ISO timestamp> - <what you looked at>
Source: <file:line | log | command | breakpoint address>
Value: `<verbatim>`
Interpretation: <one line>
Confirms / refutes: H<n>
```

Verbatim only. If you are about to paraphrase, go back and copy the raw value.

### Strength ladder (strongest first)

1. A controlled reproduction, direct experiment, or an artifact that uniquely discriminates between explanations (a toggle proof is the strongest of these).
2. A primary artifact with tight provenance: timestamped logs, trace events, metrics, benchmark output, config snapshots, git history, file:line behaviour.
3. Several independent sources converging on the same explanation.
4. A single code-path or behavioural inference that fits but does not discriminate.
5. Circumstantial clues: naming, timing proximity, stack order, resemblance to past bugs.
6. Intuition, analogy, speculation.

When a stronger tier contradicts a weaker one, down-rank or discard the weaker support. Partial runtime evidence has its own ladder in `partial-evidence.md`.

### Disconfirmation

For each serious hypothesis ask: what should I see if it were true, and do I see it? What would be hard to explain if it were true? Prefer probes that separate the top two hypotheses over probes that pile up more of the same support. A hypothesis that survives only because nobody looked for evidence against it keeps low confidence. Newest evidence wins: drop any hypothesis contradicted by the latest output, even one still ranked first.

Down-rank a hypothesis, and say why, when it is contradicted by stronger evidence, lacks the observation it predicted, needs extra unverified assumptions, explains fewer facts than the leader, or makes no prediction its rivals do not.

### State freshness

A debug session's state is a snapshot with a lifetime. Before any action that mutates the debuggee (continue, step, side-effecting evaluation, setting or clearing breakpoints, termination), re-observe the current thread state and stop reason. Turns can be minutes apart while the debuggee runs at full speed; if the state moved, re-plan from the new state instead of replaying the old plan.

### Debugger failure signatures

| Signature                                       | Likely cause                                                                 | Next move                                                                      |
| ----------------------------------------------- | ---------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| Adapter or debugger failed to start             | Wrong binary or missing install                                              | Verify the tool exists, then relaunch; do not retry blindly.                   |
| Breakpoint accepted but never bound or verified | Source path mismatch, optimised-out code, missing symbols                    | Check the build has symbols and the debugger's resolved path matches the file. |
| Attach refused                                  | Permissions, ptrace scope, SIP, wrong PID                                    | Fix the environment or the target identity; a retry will not change it.        |
| No stop within the expected window              | The process is running, the breakpoint is unreachable, or the wait was short | Pause and inspect threads rather than waiting longer.                          |
| Session terminated unexpectedly                 | The debuggee crashed or exited                                               | Capture exit and crash evidence before restarting.                             |

## Cleanup

Walk the ledger's **Artifacts to revert** list, then sweep for what it may have missed: `rg '\[DEBUG-'` finds nothing; no `debugger;`, `breakpoint()`, `dbg!`, stray prints, commented-out trial fixes or unrelated formatting drift; debug ports, processes, env overrides, proxies, scratch files, virtualenvs and caches the session created are gone. Each runtime reference ends with its own cleanup command.

Close the ledger section with the final fix and test paths.

Proof that the diff holds only the fix: `git status` and `git diff --stat`. Outside git, copy the tree **before the first edit** to a directory outside the project (a copy inside it gets collected by test runners and breaks them), then `diff -r` against it at the end and delete the copy.

## Parallel investigation

With three or more hypotheses and any of them taking more than about ten minutes single-threaded, investigation can fan out: one hypothesis per worker, each owning one evidence source (live runtime state; logs and timelines; reproduction minimising; cross-linking the others' findings into a causal chain). Workers report verbatim values with file:line references, never edit source and never run git; the lead keeps the ledger and approves every instrumentation edit. Spawn workers only where the user or project allows subagents, and pin a model per worker per the user's usage rules; otherwise investigate the hypotheses in sequence. The same structure, used for a stuck session, is in `stuck.md`.
