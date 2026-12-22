# Performance

Read this when the symptom is "slow": code that got slower, a resource that grows, or a test suite whose speed is the complaint. Speeding up a pytest suite belongs to the `fast-tests` skill; here, only bisect its regressions. The [loop](../SKILL.md#the-loop) still applies; the red-capable command is a measurement, the hypotheses are candidate bottlenecks, and the toggle proof is a measured before and after.

## Measure before optimising

1. **Name the metric and the target**: wall time of this command, peak memory, requests per second. "Faster" is not a target.
2. **Measure the unmodified code, repeated.** Take at least five runs, discard the first (cold caches), and record the spread. A change smaller than the spread is noise. Wall time: `(Measure-Command { <command> }).TotalMilliseconds`, checking `$LASTEXITCODE` after each run so a fast failure is not read as a speed-up, or `hyperfine` when installed.
3. **Find the limiter with a profiler or a bisect, not a guess**: `py-spy`, `cProfile`, `node --cpu-prof`, `pprof`, `wpr` or PerfView on Windows, `perf` on Linux, per-test durations. Name the one place most of the time goes. Percentages from the profile, verbatim, go in the log.
4. **Check the observer.** Profilers, debug logging and `-v` flags change timing; confirm the slowness without them.
5. **Change one thing**, re-measure with the same method, and keep it only if the improvement exceeds the spread. Record before and after. Revert experiments that did not pay.
6. **Never trade correctness for speed.** The behaviour tests must still pass, and a cache needs an invalidation story.

A performance regression between known commits is a bisect: automate "build, measure, compare to a threshold" and hand it to `git bisect run` ([localise.md](localise.md)).
