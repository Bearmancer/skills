"""The pytest plugin bench.py loads into each run: records where the time of every test phase went.

It writes one JSON file for bench.py. `child` is time spent starting a child process and waiting for it, `sleep` is
time.sleep on the main thread, which Python reports from 3.13 on. Only direct children count, not what they start in turn. Two waits show as in-process
work: polling or reading the pipe of a Popen, and a child started without subprocess or os.system (such as
multiprocessing's, which is counted on Windows alone).
"""

import collections
import functools
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

OUT = os.environ.pop("BENCH_SPY_OUT", None)
SPAWNS, WAITS, SLEEPS = [], [], []
STATE = {"since": time.perf_counter(), "python": sys.executable, "phases": []}
IN_CHILD_CALL = threading.local()


def leave_no_trace_in_the_environment():
	"""bench.py puts this file's folder first on PYTHONPATH; the suite's own children must not inherit it."""
	first, _, rest = os.environ.get("PYTHONPATH", "").partition(os.pathsep)
	if first and Path(first) == Path(__file__).parent:
		os.environ.pop("PYTHONPATH")
		if rest:
			os.environ["PYTHONPATH"] = rest


def label(args):
	"""The program and its next two words, paths cut to their last part, so a command adds up across temp folders."""
	if isinstance(args, (str, bytes, os.PathLike)):
		words = [w.strip('"') for w in re.findall(r'"[^"]*"|\S+', os.fsdecode(args))]
	elif isinstance(args, (list, tuple)):
		words = [os.fsdecode(w) if isinstance(w, (bytes, os.PathLike)) else str(w) for w in args]
	else:
		return type(args).__name__  # an iterator: reading it here would empty it
	words = [re.split(r"[\\/]", w)[-1] if re.search(r".[\\/][^\\/\s]+$", w) else w for w in words] or ["?"]
	program, rest = re.sub(r"\.(exe|cmd|bat)$", "", words[0], flags=re.IGNORECASE), words[1:]
	while program.lower() == "git" and rest[:1] in (["-C"], ["-c"]):
		rest = rest[2:]
	if "-c" in rest[:2]:  # inline code differs from call to call
		rest = rest[: rest.index("-c") + 1]
	return " ".join([program, *(" ".join(w.split())[:40] for w in rest[:2])])


def timed(real, args_of, starts_child=False):
	"""The call `real`, recorded as a wait on the child that `args_of` names."""

	@functools.wraps(real)
	def call(*a, **k):
		if getattr(IN_CHILD_CALL, "on", False):
			return real(*a, **k)
		name, IN_CHILD_CALL.on, start = label(args_of(*a, **k)), True, time.perf_counter()
		try:
			result = real(*a, **k)
			if starts_child:
				SPAWNS.append(name)
			return result
		finally:
			IN_CHILD_CALL.on = False
			WAITS.append((start, time.perf_counter(), name))

	return call


def audit(event, args):
	if event == "time.sleep":
		if threading.current_thread() is threading.main_thread() and not getattr(IN_CHILD_CALL, "on", False):
			now = time.perf_counter()
			SLEEPS.append((now, now + args[0], ""))
	elif event == "_winapi.CreateProcess" and not getattr(IN_CHILD_CALL, "on", False):
		SPAWNS.append(label(args[1] or args[0] or "?"))


def covered(spans, start, end):
	"""Seconds of start..end that the spans cover, an overlap counted once."""
	total = 0.0
	for a, b, *_ in sorted(spans):
		a, b = max(a, start), min(b, end)
		if b > a:
			total, start = total + b - a, b
	return total


def drain():
	"""What was recorded since the last call."""
	since, now = STATE["since"], time.perf_counter()
	STATE["since"] = now
	spawns, waits, sleeps = ([seen.pop(0) for _ in range(len(seen))] for seen in (SPAWNS, WAITS, SLEEPS))
	commands = {name: [n, 0.0] for name, n in collections.Counter(spawns).items()}
	for name in {w[2] for w in waits}:
		commands.setdefault(name, [0, 0.0])[1] = covered([w for w in waits if w[2] == name], since, now)
	return {"commands": commands, "child": covered(waits, since, now), "sleep": covered(sleeps, since, now)}


def pytest_configure(config):
	STATE["xdist"] = config.pluginmanager.hasplugin("xdist")


def pytest_collection_finish(session):
	STATE["collected"], STATE["collection"] = len(session.items), drain()


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport():
	report = yield
	report.bench = drain()  # xdist carries a report's attributes from the worker to the controller
	return report


def pytest_runtest_logreport(report):
	STATE["phases"].append({"test": report.nodeid, "when": report.when, "seconds": report.duration, **getattr(report, "bench", {})})


def pytest_sessionfinish(session):
	if OUT and not hasattr(session.config, "workerinput"):
		Path(OUT).write_text(json.dumps(STATE), encoding="utf-8")


leave_no_trace_in_the_environment()
subprocess.Popen.__init__ = timed(subprocess.Popen.__init__, lambda self, args="?", *a, **k: args, starts_child=True)
subprocess.Popen.wait = timed(subprocess.Popen.wait, lambda self, *a, **k: self.args)
subprocess.Popen.communicate = timed(subprocess.Popen.communicate, lambda self, *a, **k: self.args)
os.system = timed(os.system, lambda command="?": command, starts_child=True)
sys.addaudithook(audit)
