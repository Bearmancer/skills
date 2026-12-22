---
name: fast-tests
description: "Speed up a slow pytest suite: a run over 10 s, one test over 5 s, or tests that fail only when run in parallel. Measures where the time goes before cutting. Not for jest or go."
---

# Fast tests

The usual cause is **spawns**: child processes (`git`, `uv run`, `taskkill`, a Python start), slow to start on Windows, where in-process work is about free. Speed comes from less setup; every test keeps what it proves.

## Steps

1. **Bench.**

   ```
   uv pip install pytest pytest-xdist      # once, with whatever the suite imports
   uv run "<skill dir>/scripts/bench.py" "<folder pytest runs in>"
   ```

   `<skill dir>` is the folder that holds this file; `--help` lists the options. Done when it exits 0: a run marked FAILED was not measured, so clear its reason first. Warnings count as errors here.

2. **Cut** the top cause, as [below](#cuts). One cause at a time, so that the next bench shows what it bought.
3. **Prove** each rewritten test: break the product, see it go red, revert. A cut that leaves it green took the test away.
4. **Bench again** with the same options, and go back to step 2 until the slowest test is under 5 s in the serial table or the suite meets its target. Tests collected must not drop. Undo a cut that bought less than two benches of the same code differ by.
5. **Report** the wall times before and after, and every cut as a change in how that test exercises the product.

A suite that got slow between two known commits is a regression: find the commit with the `rigorous-debugging` skill first.

## Cuts

Read the row that dominates, in the suite's `commands` table and then in the slowest tests.

**`setup` or `spawns`** (suspect a test with more than about 10), best payoff first:

- **Template once, copy per test.** Build the seeded repo and its bare remote in a session fixture (`tmp_path_factory`), copy the folder per test, and repoint the remotes in one call.
- **Run scripts through `sys.executable`**, not `uv run`. One test per entry point keeps the real launcher.
- **Switch off external probes** (`gh`, `dotnet`, the network) with an environment variable. One test keeps the real path.
- **Compute once.** Cache by what the answer depends on (a tool's version by `PATH`) and share it. Keep any refresh that a later check reads: without it the check sees stale state.

**`child` high with few spawns, or `sleep`:** a failure is being simulated by waiting.

- **Fail the cheap way.** "No git" is a `PATH` without git, an instant `OSError`. A zero timeout still starts each program, then kills it. One test with one hung fake keeps the real timeout.
- **Wait on the condition**, or pass in the clock, in place of a fixed sleep.

**None of these:** in-process work. Profile the test: `uv run python -m cProfile -s cumulative -m pytest -p no:cacheprovider "<test id>"`.

**`collection`:** spawns or heavy imports at module level. Move them into a fixture or into the test that needs them.

Fixtures and loaders that several files need live in `conftest.py`, once.

## In parallel

`uv run pytest -q -n auto` is the biggest single gain once the suite is safe for it, and a wall time still over target after that is total work to cut, not workers to add: past the core count they buy little. Judge a test by its serial time, since tests slow each other down side by side.

A test that fails only in parallel shares something, or meets a storm of spawns that outlasts its timeout. Fix that cause; a retry hides it. A safe test:

- writes under its own `tmp_path`, and takes port 0, never a fixed path or port;
- expects a session fixture once per worker, not once per run;
- puts back `sys.modules` and `sys.path` after loading another suite, whose `conftest.py` replaces this one's;
- removes in teardown what it put on the host: scheduled tasks, services, temp folders.

`uv run pytest` leaves the suite's folder off `sys.path`. Tests that import a module beside them need `pythonpath = .` in `pytest.ini`.

## Tests that prove nothing

Flag these when you meet them, since fast and green is worthless there: an assert that cannot fail (`or True`), `raises(Exception)` with no type or message, and a count of tests that changes between runs of the same code.
