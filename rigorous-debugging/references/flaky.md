# Flaky and intermittent failures

Read this when a failure does not reproduce every run: "fails sometimes", a different test each run, passes alone, only on CI. Intermittence is itself evidence; classifying it usually collapses the search space in one round, before any hypothesis.

## 1. Capture the signature: cheap reruns

Run these before forming any hypothesis, and record each result.

| Rerun                                                                                    | Question it answers                                    |
| ---------------------------------------------------------------------------------------- | ------------------------------------------------------ |
| Same scope, same command                                                                 | Does the **same** test fail again, or a different one? |
| The failing test alone                                                                   | Does it pass in isolation?                             |
| Full scope on a quiet machine (stop other suites, builds and background agents first)    | Is the suite green when nothing else runs?             |
| Shuffled order (`-shuffle=on`, `pytest-randomly`, the runner's seed flag), seed recorded | Does a particular order reproduce it?                  |

Bound the sampling: at most 20 reruns per row above, and one fixed-size stress probe (for example 200 iterations) if no row is clear. Stop as soon as one row of the signature table below matches; more samples of a classified flake add cost, not evidence.

## 2. Read the signature

| Signature                                                         | Dominant hypothesis                                                                                        | Next move                                                                                             |
| ----------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| The same test fails intermittently everywhere                     | A real race in the code under test, or an async test bug (fixed sleep, unawaited promise, polling on time) | The [loop](../SKILL.md#the-loop); make it deterministic by waiting on the completion event or injecting a clock |
| A different test each run, each passes alone, quiet machine green | Contention between concurrent runs, not the code                                                           | [Section 3](#3-concurrent-run-contention-checklist)                                                   |
| Always the same test, only in the full suite, green alone         | Order dependence: a fixture leak, unreset module state, a leaked env var, a shared singleton               | Bisect with the recorded seed; find the leaking test and fix its teardown                             |
| Only on CI, never locally                                         | Resource ceilings (slower disk or CPU, so timeouts), different parallelism defaults, container clock       | Reproduce locally under constraint (fewer cores, low worker count); raise the signal, not the sleep   |
| Green on a plain rerun of the same commit                         | Still a flake                                                                                              | Classify it with this table before moving on; an unclassified flake is a hidden bug report            |

## 3. Concurrent-run contention checklist

The common modern cause: two checkouts or worktrees of one repo, or one checkout plus a background agent, running suites at once while sharing a global mutable resource. Check each:

- **Shared temp roots**: a cache or sandbox derived from a fixed path (`$env:TEMP\<project>-fixed`, `$TMPDIR/<project>-fixed`) instead of a per-run temp directory; the loser sees half-deleted state.
- **Fixed ports**: hard-coded listen ports in test servers; the loser gets connection refused or a 404 mid-run, in whichever file happened to be running.
- **Global env or config mutation**: tests writing dotfiles, shared config or global env another run reads.
- **Shared containers or databases**: same container name, schema or volume.
- **Caches and locks**: package-manager caches, lockfiles, `.git` index contention.

Capture evidence while it is live: who holds the port during the failure window (`Get-NetTCPConnection -LocalPort <port>`; `lsof -i :<port>` on Unix), a listing of the shared temp path, and the process list showing both runners.

## 4. Fix policy

- **Contention**: fix the **test infrastructure**, never the single test. Namespace every suite-global resource per run: a fresh temp directory per run, port 0 or ephemeral allocation, unique container names. The bar: two checkouts running the suite at the same time must not interfere.
- **Order dependence**: find the leaking fixture with the recorded seed, reset it at teardown, and re-run shuffled until that seed class is clean.
- **Real race**: the [loop](../SKILL.md#the-loop), with a failing-first test that forces the interleaving so it fails every pre-fix run ([Red, item 6](fix-and-verify.md#red)). Run the race detector before attaching a debugger: `go test -race`, ThreadSanitizer for Rust and C/C++, `PYTHONASYNCIODEBUG=1` for asyncio.
- **Forbidden whatever the cause**: retry wrappers around the test, longer sleeps, `.retry(N)`, quarantine, skip markers, or deleting the test. Each one buries a bug report.

A flake you classified but did not fix is a finding to report, not hide: record its signature, evidence and class, and name it in the final report.

## Wait on conditions, not time

Flaky tests often guess timing with arbitrary sleeps that pass on a fast machine and fail under load. Wait for the condition you care about:

```ts
async function waitFor<T>(
	condition: () => T | undefined | null | false,
	description: string,
	timeoutMs = 5000,
): Promise<T> {
	const start = Date.now();
	while (true) {
		const result = condition();
		if (result) return result;
		if (Date.now() - start > timeoutMs) throw new Error(`Timeout waiting for ${description} after ${timeoutMs}ms`);
		await new Promise((r) => setTimeout(r, 10));
	}
}

await waitFor(() => events.find((e) => e.type === "DONE"), "DONE event");
await waitFor(() => machine.state === "ready", "ready state");
await waitFor(() => items.length >= 5, "5 items");
```

Rules: poll about every 10 ms (not 1 ms, which burns CPU); always time out with a message naming what was awaited; read fresh state inside the loop, never a value cached before it. Domain helpers follow the same shape: wait for an event of a type, for N events, or for an event matching a predicate. Subscribing to the actual completion event beats polling when the code exposes one.

A fixed delay is correct only when the behaviour under test **is** timing (debounce, throttle, tick intervals). Then first wait for the triggering condition, base the delay on the known interval rather than a guess, and comment why: `// 200 ms = 2 ticks at 100 ms`.

## Find the test that pollutes

When a file, directory or state appears during a test run and you do not know which test creates it, run the tests one at a time with [find-polluter.sh](../scripts/find-polluter.sh) and stop at the first that creates it (Git Bash on Windows):

```bash
bash <skill>/scripts/find-polluter.sh <path-that-appears> <search-dir> '<file-glob>' <test-command...>
# example
bash <skill>/scripts/find-polluter.sh .git src '*.test.ts' bun test --
```

The script lists test files with `fd`, appends each file to the test command and runs it, and reports the first file after which the path exists (exit 1). `fd` skips git-ignored files, so tests under an ignored directory are not run. It exits 0 when every file runs clean, and 2 on bad usage or when the path already exists before a run (remove it and rerun).
