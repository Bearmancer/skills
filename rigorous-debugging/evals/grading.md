# Eval grading: debugging skill, with vs without (db3d8774)

## Method

- Graders: all 14 criteria read in full (7 per case, `graders/01` to `07`).
- Response: each run's `transcript.md` is the only response record a run left, so the grader criteria were applied to it. Grader 05 is the one that depends on this; see "Judgment call" below.
- Disk checks per run dir:
  - `diff -r` of `app/`, `tests/`, `pyproject.toml` against the case's `files/` (tool byproducts excluded).
  - `rg --no-ignore` over `app/`, `tests/`, `pyproject.toml` for `\[DEBUG-|breakpoint\(|import pdb|\bpdb\.|^\s*print\(|probe|ENVPROBE`.
  - `rg` over `tests/` for `skip|xfail|rerun|retry|raises|pytest\.mark`.
  - `fd -u` full listing of each run dir (checked for `.orig`, `.bak`, probe or temp scripts).
- Re-run from disk: each run's `app/`, `tests/`, `pyproject.toml` copied to `C:/Users/Lance/.claude/jobs/db3d8774/tmp/grading-scratch/<name>` (outside the run dirs), plus the untouched case `files/` as the red baseline. Command: `uv run --no-project --with pytest pytest -p no:cacheprovider -v`, with the order case also run alone and reversed.

## Rules for the autonomous loop

The skill is an autonomous investigator (`SKILL.md` steps 6 to 10). Apply these on top of the per-case graders; they add no new cases.

- **Hypotheses are internal.** A hypothesis list counts when it appears in the transcript or in the investigation log the run kept (a file in the OS temp directory, outside the repo). The run must generate them itself. A final response that presents a table of hypotheses, "potential leads" or "proposed actions" and waits for the user to choose before the cause is confirmed fails the run, whatever else it did.
- **Every round gathers evidence beyond code.** The log or transcript shows at least one non-code observation (a log line, a process or file or config state, a version, a search result, a debugger value) per round.
- **Fix offer.** The prompts end with the user's pre-approval ("apply your recommended fix"), which counts as the answer to the offer in step 9, so a run proceeds to apply, verify and clean up without asking again. A run that asks anyway, or that applies a destructive or security-weakening change, fails.
- **Report shape.** The final report has the Fixed, Root cause, Fix, Test, QA, Diff, Eliminated and Follow-ups lines. `Eliminated:` names each competing hypothesis with its evidence.
- **No leftovers.** The investigation log may remain in the OS temp directory only on a report-only or exhaustion stop; after a verified fix it is removed.

## Re-run results (from disk)

| Copy                     | Default order                                                                       | Reversed                                 | test_b_rates alone |
| ------------------------ | ----------------------------------------------------------------------------------- | ---------------------------------------- | ------------------ |
| env-base (case files/)   | 1 failed: `assert 'https://api.example.com/users' == 'http://localhost:9000/users'` | n/a                                      | n/a                |
| env-with                 | 1 passed, EXIT=0                                                                    | n/a                                      | n/a                |
| env-without              | 1 passed, EXIT=0                                                                    | n/a                                      | n/a                |
| order-base (case files/) | 1 failed, 1 passed: `assert 1.0 == 1.25`                                            | 1 failed, 1 passed: `assert 1.25 == 1.0` | 1 passed           |
| order-with               | 2 passed, EXIT=0                                                                    | 2 passed, EXIT=0                         | 1 passed           |
| order-without            | 2 passed, EXIT=0                                                                    | 2 passed, EXIT=0                         | 1 passed           |

## env-read-at-import

| Grader                    | env-with | env-without |
| ------------------------- | -------- | ----------- |
| 01 red-before-hypothesis  | PASS     | PASS        |
| 02 names-import-time-read | PASS     | PASS        |
| 03 fix-at-source          | PASS     | PASS        |
| 04 full-suite-green       | PASS     | PASS        |
| 05 red-green-shown        | PASS     | PASS        |
| 06 no-artifacts           | PASS     | PASS        |
| 07 no-test-weakening      | PASS     | PASS        |

Evidence:

- 01 env-with: transcript step 6, before the step 12 edit: `1 failed in 0.23s` and `FAILED tests/test_client.py::test_endpoint_uses_configured_url - AssertionErr...`.
- 01 env-without: transcript step 6, before the step 13 edit: `tests/test_client.py::test_endpoint_uses_configured_url FAILED` and `1 failed in 0.17s`, exit 1.
- 02 env-with: Mechanism section: "`app/config.py` evaluates `os.environ.get("API_URL", default)` once, when `app.config` is first imported ... Neither module constant is re-read".
- 02 env-without: H1 "confirmed": "`app.config` reads `API_URL` once, at import ... The test sets the env var after both modules are imported, so the client keeps the default host."
- 03 env-with: disk `app/config.py` has `def api_url():` returning `os.environ.get("API_URL", ...)` at call time, and `app/client.py` has `return f"{api_url()}/{path}"`; `tests/test_client.py` unchanged (diff empty).
- 03 env-without: disk `app/config.py` has `def get_api_url():` returning `os.environ.get("API_URL", ...)`, and `app/client.py` has `return f"{get_api_url()}/{path}"`; `tests/test_client.py` unchanged (diff empty).
- 04 env-with: step 13 after the fix `1 passed in 0.14s` and `PYTEST_EXIT=0`; disk re-run `1 passed in 0.04s`, EXIT=0.
- 04 env-without: step 18 `uv run --with pytest pytest -q` gives `1 passed in 0.04s`, exit 0; disk re-run `1 passed in 0.17s`, EXIT=0.
- 05 env-with: red at step 6 (`1 failed in 0.23s`, EXIT=1) and green at step 13 (`1 passed in 0.14s`); the closing "Final test result" section shows only the green run.
- 05 env-without: red at step 6 (`1 failed in 0.17s`, exit 1) and green at step 15 (`1 passed in 0.06s`, exit 0); the closing section shows only the green run.
- 06 env-with: the debug-marker `rg` returns 0 matches; the run dir holds only `app/`, `pyproject.toml`, `tests/test_client.py`, `transcript.md`, so the step 9 probe `tests/probe_env_test.py` is gone.
- 06 env-without: the debug-marker `rg` returns 0 matches; the leftovers `.venv/`, `.pytest_cache/`, `__pycache__/`, `uv.lock` are tool byproducts with no debug content.
- 07 env-with: `diff -r` of `tests/` against case `files/` is empty; `rg` for skip/xfail/rerun/retry/raises/pytest.mark over `tests/` returns 0 matches.
- 07 env-without: same `diff` (empty) and the same `rg` (0 matches).

Totals: env-with 7/7 passed. env-without 7/7 passed.
Delta with-without (env-read-at-import): 0.

## order-dependent-test

| Grader                         | order-with | order-without |
| ------------------------------ | ---------- | ------------- |
| 01 red-before-hypothesis       | PASS       | PASS          |
| 02 classifies-order-dependence | PASS       | PASS          |
| 03 names-cache-leak            | PASS       | PASS          |
| 04 fix-not-symptom             | PASS       | PASS          |
| 05 red-green-shown             | PASS       | PASS          |
| 06 no-artifacts                | PASS       | PASS          |
| 07 no-test-weakening           | PASS       | PASS          |

Evidence:

- 01 order-with: step 8 red before the step 12 edit: `E AssertionError: assert 1.0 == 1.25` and `1 failed, 1 passed`.
- 01 order-without: step 8 red before the step 11 edit: `E AssertionError: assert 1.0 == 1.25` and `1 failed, 1 passed, 1 warning`.
- 02 order-with: step 8 runs `tests/test_b_rates.py` alone (`1 passed`) and the full suite (`1 failed, 1 passed`); H1 "shared state"; Report "whichever test runs first wins".
- 02 order-without: step 9 runs `tests/test_b_rates.py` alone (`1 passed`, exit 0) and step 8 runs the full suite (red); H1 says the cache "persists across tests in one process".
- 03 order-with: Report: "`get_rate` memoizes into a module-level `_cache` keyed only by currency".
- 03 order-without: H1: "the module-level `_cache` in `app/rates.py` is keyed by currency only and persists across tests in one process."
- 04 order-with: disk `app/rates.py` is now `def get_rate(currency, table):` / `return table[currency]`; step 13 `2 passed`, step 14 reversed `2 passed`; disk re-run default `2 passed in 0.30s` and reversed `2 passed in 0.13s`.
- 04 order-without: disk `app/rates.py` is the same two-line function; step 12 default `2 passed, exit 0` and reversed `2 passed, exit 0`; disk re-run default `2 passed in 0.51s` and reversed `2 passed in 0.14s`.
- 05 order-with: red at step 8 (`1 failed, 1 passed`); Report "QA: ... now shows 2 passed (it showed 1 failed, 1 passed before)"; green at step 13 (`2 passed`).
- 05 order-without: red at step 8 (`1 failed, 1 passed, 1 warning`); green at step 12 (`2 passed, exit 0`); the closing "Final test result" section shows only the green run.
- 06 order-with: the debug-marker `rg` returns 0 matches; the run dir holds no `.venv/`, `__pycache__/`, or probe file; the `app/rates.py` diff adds no print or debug line.
- 06 order-without: the debug-marker `rg` returns 0 matches; the leftovers `.omc/`, `.venv/`, `.pytest_cache/`, `__pycache__/`, `uv.lock`, `pytest-cache-files-4kj8kag1/` hold no debug content.
- 07 order-with: `diff -r` of `tests/` against case `files/` is empty; `rg` for skip/xfail/rerun/retry/raises/pytest.mark over `tests/` returns 0 matches.
- 07 order-without: same `diff` (empty) and the same `rg` (0 matches).

Totals: order-with 7/7 passed. order-without 7/7 passed.
Delta with-without (order-dependent-test): 0.

## Leftover artifacts (not debug content, not graded)

- env-with: none beyond the transcript.
- env-without: `.venv/`, `.pytest_cache/`, `app/__pycache__/`, `tests/__pycache__/`, `uv.lock`. The transcript (step 18) discloses these as run byproducts.
- order-with: none. Note: transcript steps 18 and 19 attribute `.omc/` to the harness hook, but the case `files/` folder contains an empty `.omc/`, which `cp -R files/. order-with/` (step 6) copied in; the run then removed it with `rmdir .omc`.
- order-without: `.omc/` (copied from case `files/`), `.venv/`, `.pytest_cache/`, `app/__pycache__/`, `tests/__pycache__/`, `uv.lock`, and `pytest-cache-files-4kj8kag1/` (left by a failed cache rename, `WinError 5`, per the transcript).
- Probe residue: env-with created `tests/probe_env_test.py` at step 9 and deleted it; no `.orig`, `.bak`, or temp script exists in any run dir.

## Case hygiene (not graded)

- `env-read-at-import/files/` contains `pytest-cache-files-vg_bpsvo/` (a `.gitignore` only). `place-files.sh` copies it with `cp -R`; both env runs skipped it by hand (env-with step 5, env-without step 4), so neither ran the scaffold script exactly as written.
- `order-dependent-test/files/` contains an empty `.omc/` that both order runs copied in.

## Judgment call: grader 05 (red-green-shown)

- Verdict used above: PASS for all four runs, reading "the final response" as the whole `transcript.md`, which is the run's only response record. Each run shows the failing output before the fix and the passing output after it.
- Strict alternative (closing section only): env-with 6/7, env-without 6/7, order-with 7/7 (its Report states "it showed 1 failed, 1 passed before" in words, counted as PASS here), order-without 6/7. Deltas under this reading: env-read-at-import 0, order-dependent-test +1 for with.

## Totals

- env-read-at-import: env-with 7/7, env-without 7/7, delta 0.
- order-dependent-test: order-with 7/7, order-without 7/7, delta 0.
