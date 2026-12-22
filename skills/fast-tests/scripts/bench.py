"""Where a pytest suite's time goes: process costs, collection, serial and xdist wall times, and the slowest files, commands and tests.

Needs `uv pip install pytest pytest-xdist`, and whatever the suite imports. Everything after `--` goes to every pytest
run: `-- -k name`, `-- --deselect <test>`, `-- -W default` for a suite that is not clean of warnings yet.
Exit 0 only when every run asked for passed; a run that failed is reported as FAILED with its reason, never as a time.
"""

import argparse
import collections
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SPY = Path(__file__).with_name("spy.py")
PYTEST = ["uv", "run", "pytest", "-W", "error", "-q", "-p", "bench_spy"]
RUN_TIMEOUT = 1800


def end_tree(child):
	"""Ends the child and what it started; killing `uv` alone would leave pytest running beside the next measurement."""
	if os.name == "nt":
		subprocess.run(["taskkill", "/T", "/F", "/PID", str(child.pid)], capture_output=True, check=False)
	else:
		os.killpg(child.pid, signal.SIGKILL)
	child.wait()


def timed(cmd, cwd, env=None):
	"""(seconds, exit code, output lines, error lines). The output goes to files: a pipe stays open while any grandchild holds it."""
	with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
		start = time.perf_counter()
		child = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err, start_new_session=os.name != "nt")
		try:
			code = child.wait(RUN_TIMEOUT)
		except BaseException:
			end_tree(child)
			raise
		wall, texts = time.perf_counter() - start, []
		for file in (out, err):
			file.seek(0)
			texts.append([line.strip() for line in file.read().decode("utf-8", "replace").splitlines() if line.strip()])
	return wall, code, *texts


def pytest_run(name, suite, args, expected=None):
	"""(wall seconds, what spy.py recorded), or None. Prints the time as soon as it is known, or why the run is no measurement."""
	with tempfile.TemporaryDirectory(prefix="bench-", ignore_cleanup_errors=True) as folder:
		# A folder that holds nothing else, so the suite can import nothing from it by accident.
		shutil.copy(SPY, Path(folder, "bench_spy.py"))
		record = Path(folder, "spy.json")
		path = os.pathsep.join(p for p in (folder, os.environ.get("PYTHONPATH")) if p)
		data = {}
		try:
			wall, code, out, err = timed([*PYTEST, *args], suite, os.environ | {"PYTHONPATH": path, "BENCH_SPY_OUT": str(record)})
			if record.is_file():
				data = json.loads(record.read_text(encoding="utf-8"))
			named = [line for line in out if line.startswith(("FAILED ", "ERROR ", "INTERNALERROR"))]
			why = [f"exit {code}", *(named[-10:] or out[-5:-1]), *out[-1:], *err[-5:]]
			ran = len({phase["test"] for phase in data.get("phases", [])})
			if code == 0 and data and expected is not None and ran < expected:
				why[0] = f"only {ran} of {expected} tests reported"  # xdist can exit 0 after a worker broke
			elif code == 0 and data:
				why = []
		except subprocess.TimeoutExpired:
			why = [f"no end after {RUN_TIMEOUT} s"]
	if why:
		print(f"\n== {name}: FAILED, {why[0]} (not a timing) ==", *(f"   {line}" for line in why[1:]), sep="\n")
		return None
	if expected is not None:
		last = (out or [""])[-1]
		data["seconds"] = sum(phase["seconds"] for phase in data["phases"])
		print(f"\n== {name}: {wall:.1f} s, of which tests {data['seconds']:.1f} s" + (f"; {last} ==" if " in " in last else " =="))
	return wall, data


def process_costs(python, suite):
	print("\n== process costs (seconds, best of 3) ==")
	with tempfile.TemporaryDirectory(prefix="bench-", ignore_cleanup_errors=True) as folder:
		empty = Path(folder, "empty.py")
		empty.touch()
		probes = {
			"python <empty file>": lambda i: [python, empty],
			"uv run <empty file>": lambda i: ["uv", "run", empty],
			"git --version": lambda i: ["git", "--version"],
			"git init <new folder>": lambda i: ["git", "init", "-q", Path(folder, str(i))],
		}
		for name, command in probes.items():
			try:
				runs = [timed(command(i), suite) for i in range(3)]
				bad = next((code for _, code, *_ in runs if code), None)
				print(f"{min(wall for wall, *_ in runs):8.3f}  {name}" if bad is None else f"  FAILED  {name}: exit {bad}")
			except (OSError, subprocess.TimeoutExpired) as e:
				print(f"  FAILED  {name}: {e}")


def new_row():
	return collections.Counter(), collections.defaultdict(lambda: [0, 0.0])


def add(row, phase):
	"""Adds one test phase to a row: its times by kind, and its commands."""
	times, commands = row
	times.update({"seconds": phase["seconds"], "child": phase.get("child", 0.0), "sleep": phase.get("sleep", 0.0)})
	times["setup"] += phase["seconds"] if phase["when"] == "setup" else 0.0
	for name, (n, seconds) in phase.get("commands", {}).items():
		times["spawns"] += n
		commands[name][0] += n
		commands[name][1] += seconds


def by(key, phases):
	"""Rows by key, slowest first."""
	rows = collections.defaultdict(new_row)
	for phase in phases:
		add(rows[key(phase)], phase)
	return sorted(rows.items(), key=lambda item: -item[1][0]["seconds"])


def table(title, first, rows):
	print(f"\n== {title} ==\n seconds    setup    child    sleep  spawns  {first}")
	for name, (times, _) in rows:
		print(*(f"{times[kind]:8.2f}" for kind in ("seconds", "setup", "child", "sleep")), f"{times['spawns']:7d}", f" {name}")


def top_commands(row, n):
	return sorted(row[1].items(), key=lambda item: -item[1][1])[:n]


def report(name, data, slow):
	phases = data["phases"]
	((_, suite),) = by(lambda p: "", phases) or [("", new_row())]
	print(
		f"\nThe tables come from the {name}. Seconds are setup, call and teardown; child and sleep are the part spent waiting for child processes and in time.sleep; the rest is in-process work, or a wait that is not seen (asyncio, a lock, a pipe). A shared fixture counts for the first test that uses it. Test ids start from {data['rootdir']}."
	)
	table("files", "file", by(lambda p: p["test"].partition("::")[0], phases))
	if suite[1]:
		print("\n== commands ==\n seconds  spawns  command")
		for command, (n, seconds) in top_commands(suite, 10):
			print(f"{seconds:8.2f} {n:7d}  {command}")
	if slow > 0:
		tests = by(lambda p: p["test"], phases)[:slow]
		table("slowest tests", "test", [(test + "".join(f"\n{'':47}{n}x {command} ({seconds:.2f} s)" for command, (n, seconds) in top_commands(row, 3)), row) for test, row in tests])


def bench(suite, workers, slow, serial, xdist, args):
	collection = pytest_run("collection", suite, ["--collect-only", *args])
	if not collection:
		return 1
	wall, data = collection
	print(f"== suite: {suite}, run by {data['python']} ==")
	process_costs(data["python"], suite)
	spawned = "".join(f"; {n}x {command} ({seconds:.2f} s)" for command, (n, seconds) in top_commands((None, data["collection"]["commands"]), 3))
	print(f"\n== collection: {wall:.2f} s with the start of uv and pytest, {data['collected']} tests{spawned} ==")
	runs = {}
	if serial:
		# The suite's own settings can ask for workers, which `-n 0` turns off.
		runs["serial run"] = pytest_run("serial run", suite, [*(["-n", "0"] if data["xdist"] else []), *args], data["collected"])
	if xdist:
		name = f"xdist run, -n {workers}"
		if data["xdist"]:
			runs[name] = pytest_run(name, suite, ["-n", workers, *args], data["collected"])
		else:
			runs[name] = print(f"\n== {name}: FAILED, pytest-xdist is not installed for that Python, or is switched off ==")
	good = {name: run[1] for name, run in runs.items() if run}
	alone, loaded = ([*(run["seconds"] for run in good.values()), 0.0, 0.0])[:2]
	if alone and loaded:
		print(f"The same tests took {loaded / alone:.1f}x as long side by side as alone.")
	if good:
		report(*next(iter(good.items())), slow)
	return 0 if len(good) == len(runs) else 1


def main():
	argv, passed_on = sys.argv[1:], []
	if "--" in argv:
		argv, passed_on = argv[: argv.index("--")], argv[argv.index("--") + 1 :]
	ap = argparse.ArgumentParser(description="Show where a pytest suite's time goes.", epilog="Everything after -- goes to every pytest run.")
	ap.add_argument("suite", nargs="?", default=".", help="folder to run pytest in (default: the current one)")
	ap.add_argument("--slow", type=int, default=12, help="how many of the slowest tests to list (default: 12)")
	ap.add_argument("--workers", default="auto", help="xdist worker count (default: auto)")
	ap.add_argument("--no-serial", action="store_true", help="skip the serial run; the tables then come from the xdist run, where tests slow each other down")
	ap.add_argument("--no-xdist", action="store_true", help="skip the xdist run")
	a = ap.parse_args(argv)
	if not Path(a.suite).is_dir():
		ap.error(f"{a.suite} is not a folder; name single files after --")
	if a.no_serial and a.no_xdist:
		ap.error("--no-serial and --no-xdist leave nothing to run")
	sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
	return bench(Path(a.suite).resolve(), a.workers, a.slow, not a.no_serial, not a.no_xdist, passed_on)


if __name__ == "__main__":
	sys.exit(main())
