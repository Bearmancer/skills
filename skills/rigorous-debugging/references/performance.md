# Performance and slow suites

Read this when the symptom is "slow": code that got slower, a resource that grows, or a test suite whose speed is the complaint. The [loop](../SKILL.md#the-loop) still applies; the red-capable command is a measurement, the hypotheses are candidate bottlenecks, and the toggle proof is a measured before and after.

## Measure before optimising

1. **Name the metric and the target**: wall time of this command, peak memory, requests per second. "Faster" is not a target.
2. **Measure the unmodified code, repeated.** Take at least five runs, discard the first (cold caches), and record the spread. A change smaller than the spread is noise. Wall time: `(Measure-Command { <command> }).TotalMilliseconds`, checking `$LASTEXITCODE` after each run so a fast failure is not read as a speed-up, or `hyperfine` when installed.
3. **Find the limiter with a profiler or a bisect, not a guess**: `py-spy`, `cProfile`, `node --cpu-prof`, `pprof`, `wpr` or PerfView on Windows, `perf` on Linux, per-test durations. Name the one place most of the time goes. Percentages from the profile, verbatim, go in the log.
4. **Check the observer.** Profilers, debug logging and `-v` flags change timing; confirm the slowness without them.
5. **Change one thing**, re-measure with the same method, and keep it only if the improvement exceeds the spread. Record before and after. Revert experiments that did not pay.
6. **Never trade correctness for speed.** The behaviour tests must still pass, and a cache needs an invalidation story.

A performance regression between known commits is a bisect: automate "build, measure, compare to a threshold" and hand it to `git bisect run` ([localise.md](localise.md)).

## Slow or flaky test suites

Bench first; measuring beats guessing.

1. **Measure the pieces**: process start and import cost, collection time, serial wall time, parallel wall time, per-file and per-test durations (`pytest --durations=20`, `--collect-only -q`, the runner's equivalent). Stop cutting when the slowest test is under about 5 seconds solo or the suite meets its target.
2. **Count process spawns.** Each spawn costs roughly 0.1 to 0.25 s on Windows (`git`, `taskkill`, `uv run`, a Python start); in-process work is almost free. Suspect any test with more than about 10 spawns.
3. **Cut the top cause, then re-measure.** Typical cuts, by payoff:
   - **Template once, copy per test.** Build the seeded repo or fixture once per session (`tmp_path_factory`), copy it per test, and repoint remotes in one call.
   - **Fail the cheap way.** Simulate "tool missing" with a PATH that lacks it. A zero timeout makes every call start, time out and clean up; keep the real timeout in one test.
   - **Switch off external probes** (`gh`, network, `dotnet`) with an environment variable in unit tests; keep one test on the real path.
   - **Run scripts through the current interpreter** instead of launching a package runner per test; keep one real-launcher test per entry point.
   - **Compute once**, cache by key, and share results across checks, but keep any refresh a later check depends on.
   - **One helper, one home** in `conftest.py`; duplicated loaders and fixtures drift.

   Each cut changes how a test exercises the product; list every one in the report as a method change.
4. **Parallelise second**: `pytest-xdist` (`-n auto`) is the first lever. Worker count beyond the core count is no lever. Under load a test runs 2 to 3 times slower than solo: judge a test by its solo time and the suite by total work.
5. **Write parallel-safe tests**: per-test temp directory, no fixed paths or ports, restore `sys.modules` and `sys.path` after any fixture that edits them, build session fixtures once per worker. A failure that appears only under load is a spawn storm or a shared resource ([flaky.md](flaky.md)): cut the spawns; retries only hide it.

Anti-patterns to flag: per-test repo or process setup instead of a template; timeout or sleep used to simulate a failure; unmocked external tools in unit tests; asserts that cannot fail (`or True`, a broad `raises(Exception)`); test counts that differ between runs.

**Guardrail.** Every rewritten test must still fail when the product breaks: mutate the product, expect red, revert. Speed comes from less setup, never from deleting, skipping or weakening a test. A test that touches the host (scheduled tasks, services, temp directories) isolates and cleans up in teardown.
