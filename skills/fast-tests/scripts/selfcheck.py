"""The check bar of bench.py and spy.py: `uv run selfcheck.py [name part]`, after `uv pip install pytest pytest-xdist`.

Each case writes a small suite and benchmarks it as the skill does. Exit 0 only when every case passes.
"""

import concurrent.futures
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

BENCH = Path(__file__).with_name("bench.py")
ENV = os.environ | {"PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252"}
CASES = []


def case(fn):
	CASES.append((fn.__name__, fn))
	return fn


def bench(files, *argv, rc=0, env=None, start=(str(BENCH),)):
	"""What bench.py prints for a suite of these files (name: text)."""
	with tempfile.TemporaryDirectory(prefix="bench check ", ignore_cleanup_errors=True) as folder:
		for name, text in files.items():
			Path(folder, name).parent.mkdir(parents=True, exist_ok=True)
			Path(folder, name).write_text(text, encoding="utf-8")
		done = subprocess.run([sys.executable, *start, folder, *argv], capture_output=True, env=ENV | (env or {}), check=False)
	out, err = done.stdout.decode("utf-8"), done.stderr.decode("utf-8", "replace")
	assert done.returncode == rc, f"exit {done.returncode}, want {rc}\n{out[-600:]}\n{err[-600:]}"
	return out


def row(out, test):
	"""The slowest-tests row of a test: seconds, setup, child, sleep, spawns."""
	found = re.search(rf"^ *([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +(\d+)  \S*::{test}$", out, re.MULTILINE)
	assert found, f"no row for {test}\n{out[-1500:]}"
	return dict(zip(("seconds", "setup", "child", "sleep", "spawns"), map(float, found.groups()), strict=True))


def has(out, *parts):
	for part in parts:
		assert part in out, f"{part!r} not in\n{out[-1500:]}"


SERIAL = "--no-xdist"
PARALLEL = ("--no-serial", "--workers", "2")
HEAD = "import asyncio, os, subprocess, sys, threading, time\nPY = [sys.executable, '-c', 'pass']\nNAP = [sys.executable, '-c', 'import time; time.sleep(1)']\n"


@case
def every_way_to_start_a_child_is_counted_and_timed():
	out = bench(
		{
			"test_ways.py": HEAD
			+ """
def test_run(): subprocess.run(NAP)
def test_call(): subprocess.call(NAP)
def test_check_call(): subprocess.check_call(NAP)
def test_check_output(): subprocess.check_output(NAP)
def test_wait():
	child = subprocess.Popen(NAP)
	child.wait()
def test_with():
	with subprocess.Popen(NAP): pass
def test_system(): os.system(subprocess.list2cmdline(NAP) if os.name == "nt" else "sleep 1")
"""
		},
		SERIAL,
	)
	for test in ("run", "call", "check_call", "check_output", "wait", "with", "system"):
		got = row(out, f"test_{test}")
		assert got["spawns"] == 1 and 0.9 < got["child"] <= got["seconds"] + 0.02 and got["sleep"] == 0, f"{test}: {got}"


@case
def a_child_nobody_waits_for_is_counted_not_timed():
	out = bench({"test_a.py": HEAD + "def test_loop():\n\tasync def go():\n\t\tawait (await asyncio.create_subprocess_exec(*PY)).wait()\n\tasyncio.run(go())\n"}, SERIAL)
	assert row(out, "test_loop")["spawns"] == 1


@case
def children_waited_for_side_by_side_do_not_add_up():
	out = bench(
		{"test_a.py": HEAD + "def test_threads():\n\tthreads = [threading.Thread(target=subprocess.run, args=(NAP,)) for _ in range(3)]\n\tfor t in threads: t.start()\n\tfor t in threads: t.join()\n"},
		SERIAL,
	)
	got = row(out, "test_threads")
	assert got["spawns"] == 3 and got["child"] <= got["seconds"] + 0.02, got


@case
def a_program_that_is_missing_is_no_spawn():
	out = bench({"test_a.py": HEAD + "import pytest\ndef test_missing():\n\twith pytest.raises(OSError): subprocess.run(['no-such-program'])\n"}, SERIAL)
	assert row(out, "test_missing")["spawns"] == 0


@case
def sleep_is_told_from_work():
	out = bench(
		{"test_a.py": HEAD + "def test_sleep(): time.sleep(0.5)\ndef test_work():\n\tend = time.perf_counter() + 0.5\n\twhile time.perf_counter() < end: pass\ndef test_other_thread():\n\tthreading.Thread(target=time.sleep, args=(9,), daemon=True).start()\n"},
		SERIAL,
	)
	assert row(out, "test_sleep")["sleep"] >= 0.49 and row(out, "test_work")["sleep"] == 0 and row(out, "test_other_thread")["sleep"] == 0


@case
def setup_is_told_from_the_test():
	out = bench({"test_a.py": HEAD + "import pytest\n@pytest.fixture\ndef repo():\n\ttime.sleep(0.5)\n\tyield\n\ttime.sleep(0.2)\ndef test_it(repo): pass\n"}, SERIAL)
	got = row(out, "test_it")
	assert 0.49 <= got["setup"] < 0.69 <= got["seconds"], got


@case
def commands_add_up_across_folders_and_spellings():
	git = "def test_git(tmp_path):\n\tfor _ in range(2): subprocess.run(['git', '-C', str(tmp_path), '--version'], check=True)\n\tsubprocess.run('git --version', shell=True, check=True)\n\tsubprocess.run(iter(['git', '--version']), check=True)\n"
	out = bench({"test_a.py": HEAD + git + "def test_py():\n\tfor i in range(9): subprocess.run([sys.executable, '-c', str(i)])\n", "test_b.py": HEAD + git}, SERIAL)
	assert re.search(r"^ *[\d.]+ +6  git --version$", out, re.MULTILINE), out[-1500:]
	assert re.search(r"^ *[\d.]+ +9  python\S* -c$", out, re.MULTILINE), out[-1500:]


@case
def children_of_collection_are_named():
	has(bench({"test_a.py": HEAD + "subprocess.run(PY)\ndef test_a(): pass\n"}, SERIAL), "1 tests; 1x python")


@case
def the_xdist_run_is_measured_too():
	out = bench({"test_a.py": HEAD + "def test_run(): subprocess.run(PY)\ndef test_sleep(): time.sleep(0.5)\n"}, *PARALLEL)
	has(out, "The tables come from the xdist run")
	assert row(out, "test_run")["spawns"] == 1 and row(out, "test_sleep")["sleep"] >= 0.49


@case
def the_serial_run_is_serial_whatever_the_suite_sets():
	out = bench({"pytest.ini": "[pytest]\naddopts = -n 2 -q\n", "test_a.py": "import os\ndef test_a(): assert 'PYTEST_XDIST_WORKER' not in os.environ\n"}, SERIAL)
	has(out, "1 tests", "== serial run: ")


@case
def files_that_share_a_name_stay_apart():
	out = bench({f"{d}/{f}": t for d in "ab" for f, t in (("__init__.py", ""), ("test_same.py", "class TestIt:\n\tdef test_x(self): pass\n"))}, SERIAL)
	has(out, "  a/test_same.py\n", "  b/test_same.py\n", "a/test_same.py::TestIt::test_x\n")


@case
def a_failed_run_says_why_and_gives_no_time():
	out = bench({"test_a.py": "import time\ndef test_red(): assert 0, 'the reason'\ndef test_green(): pass\n"}, "--workers", "2", rc=1)
	has(out, "serial run: FAILED, exit 1", "xdist run, -n 2: FAILED", "test_a.py::test_red", "the reason")
	assert "slowest tests" not in out
	has(bench({"test_a.py": "import nothing_here\n"}, SERIAL, rc=1), "collection: FAILED", "ERROR test_a.py")
	has(bench({}, SERIAL, rc=1), "collection: FAILED, exit 5", "no tests")


@case
def a_test_that_fails_only_side_by_side_leaves_the_serial_tables():
	out = bench({"test_a.py": "import os\ndef test_shared(): assert 'PYTEST_XDIST_WORKER' not in os.environ\n"}, "--workers", "2", rc=1)
	has(out, "xdist run, -n 2: FAILED", "The tables come from the serial run", "::test_shared")


@case
def a_run_that_does_not_end_is_failed():
	slow = {"test_a.py": "import time\ndef test_a(): time.sleep(30)\n"}
	code = f"import sys; sys.path.insert(0, {str(BENCH.parent)!r}); import bench; bench.RUN_TIMEOUT = 15; sys.exit(bench.main())"
	has(bench(slow, SERIAL, rc=1, start=("-c", code)), "serial run: FAILED, no end after 15 s")


@case
def warnings_are_errors_until_the_caller_says_otherwise():
	suite = {"test_a.py": "import warnings\ndef test_a(): warnings.warn('old', DeprecationWarning)\n"}
	has(bench(suite, SERIAL, rc=1), "FAILED test_a.py::test_a - DeprecationWarning: old")
	has(bench(suite, SERIAL, "--", "-W", "default"), "::test_a")


@case
def pytest_arguments_reach_every_run():
	out = bench({"test_a.py": "def test_green(): pass\ndef test_red(): assert 0\n"}, "--workers", "2", "--", "-k", "green")
	has(out, "test_a.py::test_green")


@case
def the_suite_does_not_see_the_spy():
	seen = "import os, subprocess, sys\ndef test_a():\n\tcode = 'import os, sys; sys.exit(os.environ.get(\"PYTHONPATH\") != \"kept\" or \"BENCH_SPY_OUT\" in os.environ)'\n\tsubprocess.run([sys.executable, '-c', code], check=True)\n\tassert 'spy' not in sys.modules\n"
	bench({"test_a.py": seen}, "--workers", "2", env={"PYTHONPATH": "kept"})


@case
def a_probe_that_fails_is_no_time():
	out = bench({"test_a.py": "def test_a(): pass\n"}, SERIAL, env={"GIT_CONFIG_COUNT": "x"})
	has(out, "FAILED  git init <new folder>: exit ")


@case
def a_name_outside_the_console_code_page_prints():
	has(bench({"test_शाम.py": "def test_a(): pass\n"}, SERIAL), "test_शाम.py")


@case
def a_wrong_call_is_refused():
	for argv in (("no such folder",), (__file__,), (".", "--no-serial", "--no-xdist")):
		done = subprocess.run([sys.executable, str(BENCH), *argv], capture_output=True, text=True, env=ENV, check=False)
		assert done.returncode == 2 and "error:" in done.stderr and "Traceback" not in done.stderr, done.stderr[-600:]


def verdict(fn):
	try:
		fn()
		return ""
	except Exception as e:  # noqa: BLE001 - a case fails on any error
		return f"{type(e).__name__}: {str(e)[:2500]}"


sys.stdout.reconfigure(encoding="utf-8")
chosen = [c for c in CASES if "".join(sys.argv[1:2]) in c[0]]
with concurrent.futures.ThreadPoolExecutor(2) as pool:
	verdicts = list(pool.map(verdict, [fn for _, fn in chosen]))
failed = [f"{name}: {why}" for (name, _), why in zip(chosen, verdicts, strict=True) if why]
print(*(f"FAIL {line}" for line in failed), f"{len(chosen) - len(failed)} of {len(chosen)} passed", sep="\n")
raise SystemExit(bool(failed) or not chosen)
