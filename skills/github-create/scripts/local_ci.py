"""
local_ci.py: run the Linux jobs of a repo's own pull-request workflows here, in Docker, with nektos/act.

  local_ci.py <clone> [--workflow <file>]... [--job <id>] [--minutes 20]

It prints one line per job: PASS, FAIL or NOT RUN with the reason. act itself exits 0 when it skips a job, and it can run
the Windows half of a mixed job on Linux and call it a success, so only a job whose runner has a Linux image here counts.

A pass is a hint and not the repo's CI: it runs without secrets, ignores permissions and time limits, and its image lacks
tools that GitHub's has. A failure is evidence only when the same job passes on the base commit.

The jobs are someone else's code, so they get no GitHub token, no Docker socket, no host network and no host folder, and
act runs from outside the clone. Only one run goes at a time on a machine, and the next one waits: act names its containers
after the job alone, so two would take each other's. Exit 0: every job that ran passed, and at least one ran. Exit 1: a job failed or ran out of time.
Exit 3: nothing could run.
"""

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from preflight import pr_workflows, read, safe_load  # noqa: E402
from workspace import StepFailed, git, remove_tree, run_limited  # noqa: E402

IMAGES = {f"ubuntu-{v}": f"catthehacker/ubuntu:act-{v}" for v in ("latest", "24.04", "22.04")}
# Without a GITHUB_TOKEN of its own act asks `gh` for yours and hands it to every job, so it gets an empty one.
SAFE = ("--secret", "GITHUB_TOKEN=", "--container-daemon-socket", "-", "--container-options-policy", "restrict", "--network", "bridge", "--pull=false", "--rm")
MATRIX = re.compile(r"\$\{\{\s*matrix\.([\w-]+)\s*\}\}")


def cannot(why):
	print(f"NOT RUN: {why}")
	sys.exit(3)


def tools():
	act = shutil.which("act")
	if not act:
		cannot("act is not installed (winget install nektos.act)")
	if "--container-options-policy" not in subprocess.run([act, "--help"], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout:
		cannot("this act is too old to keep a job away from host folders; update it (winget upgrade nektos.act)")
	docker = shutil.which("docker")
	kind = subprocess.run([docker, "info", "--format", "{{.OSType}}"], capture_output=True, text=True, encoding="utf-8", errors="replace") if docker else None
	if not kind or kind.returncode or kind.stdout.strip() != "linux":
		cannot("Docker is not running, or not with Linux containers")
	return act


def wait_for_turn():
	"""Hold the machine's one place for a run until this process ends, however it ends."""
	place = open(Path(tempfile.gettempdir()) / "github-create-local-ci.lock", "a+b")  # noqa: SIM115
	said = False
	while True:
		try:
			if os.name == "nt":
				import msvcrt

				place.seek(0)
				msvcrt.locking(place.fileno(), msvcrt.LK_NBLCK, 1)
			else:
				import fcntl

				fcntl.flock(place, fcntl.LOCK_EX | fcntl.LOCK_NB)
			return place
		except OSError:
			if not said:
				print("waiting for another local_ci run to end", flush=True)
				said = True
			time.sleep(0.5)


def whole_clone(clone, where):
	"""A worktree's git data lies outside its folder, where a job cannot see it, so a job gets a copy that holds both."""
	own, shared = (Path(git(clone, "rev-parse", "--path-format=absolute", flag)) for flag in ("--git-dir", "--git-common-dir"))
	if where.exists():
		remove_tree(where)
	shutil.copytree(shared, where / ".git", ignore=lambda folder, _: ["worktrees"] if Path(folder) == shared else [])
	for name in ("HEAD", "index"):
		shutil.copy(own / name, where / ".git" / name)
	for name in git(clone, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0"):
		source = clone / name
		if name and (source.is_symlink() or source.is_file()):
			(where / name).parent.mkdir(parents=True, exist_ok=True)
			shutil.copy2(source, where / name, follow_symlinks=False)
	return where


def runner(job, matrix):
	"""The label a job runs on once its matrix is filled in, or None when it cannot be told from the file."""
	label = job.get("runs-on")
	if isinstance(label, dict):
		label = label.get("labels")
	if isinstance(label, list) and len(label) == 1:
		label = label[0]
	if not isinstance(label, str):
		return str(label) if label else None
	label = MATRIX.sub(lambda m: str(matrix.get(m[1], m[0])), label)
	return None if "${{" in label else label


def shown(matrix):
	return f" ({', '.join(f'{k}={v}' for k, v in matrix.items())})" if matrix else ""


def events(output):
	for line in output.splitlines():
		try:
			event = json.loads(line)
		except ValueError:
			continue
		if isinstance(event, dict):
			yield event


def tail(output, name):
	"""The last lines a failed job printed."""
	said = [str(e.get("msg", "")).rstrip() for e in events(output) if e.get("job") == name and (e.get("raw_output") or e.get("level") == "error")]
	return [line for text in said for line in text.splitlines()][-15:]


def judge(jobs, output):
	"""(verdict, job, detail) for every job of a workflow, one per matrix leg that act reports."""
	seen, out = set(), []
	for e in events(output):
		if "jobResult" not in e:
			continue
		job, matrix = e.get("jobID"), e.get("matrix") or {}
		seen.add(job)
		label = runner(jobs.get(job) or {}, matrix)
		name = f"{job}{shown(matrix)}"
		if e["jobResult"] == "skipped":
			out.append(("NOT RUN", name, "its `if` was false here"))
		elif label not in IMAGES:
			out.append(("NOT RUN", name, f"its runner is {label or 'not readable from the file'}, so what act did does not count"))
		elif e["jobResult"] == "success":
			out.append(("PASS", name, ""))
		else:
			out.append(("FAIL", name, "\n".join("    | " + line for line in tail(output, e.get("job")))))
	for job, spec in jobs.items():
		if job in seen:
			continue
		label = runner(spec, {})
		if spec.get("uses"):
			why = f"it calls another workflow, {spec['uses']}"
		elif label and label not in IMAGES:
			why = f"its runner is {label}"
		else:
			why = "act did not start it: its `if`, a job it needs, or its runner"
		out.append(("NOT RUN", job, why))
	return out


def run_workflow(act, clone, path, job, minutes, logs):
	jobs = {k: v or {} for k, v in ((safe_load(read(path)) or {}).get("jobs") or {}).items()}
	if job:
		if job not in jobs:
			return []
		jobs = {job: jobs[job]}
	platforms = [part for label, image in IMAGES.items() for part in ("-P", f"{label}={image}")]
	cmd = [act, "pull_request", "-C", str(clone), "-W", str(path.relative_to(clone)), *(["-j", job] if job else []), "--json", *SAFE, *platforms]
	# Without a server of its own act fails every job that uploads an artifact; the port is free, so two runs do not clash.
	with socket.socket() as probe:
		probe.bind(("127.0.0.1", 0))
		port = probe.getsockname()[1]
	cmd += ["--artifact-server-path", str(logs / "artifacts"), "--artifact-server-port", str(port)]
	code, output = run_limited(cmd, minutes * 60, cwd=logs, polite=True)
	(logs / f"{path.stem}.log").write_text(output, encoding="utf-8")
	found = judge(jobs, output)
	if code is None:
		found.append(("FAIL", "(workflow)", f"    | stopped after {minutes} minutes; `docker ps` shows any container it left"))
	elif code and not any(verdict == "FAIL" for verdict, _, _ in found):
		said = [str(e.get("msg")) for e in events(output) if e.get("level") in ("error", "fatal")] or output.splitlines()
		found.append(("FAIL", "(workflow)", "\n".join("    | " + line for line in said[-5:])))
	return found


def main():
	parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	parser.add_argument("clone")
	parser.add_argument("--workflow", action="append", help="a file name in .github/workflows; every pull-request workflow when left out")
	parser.add_argument("--job", help="one job, with the jobs it needs")
	parser.add_argument("--minutes", type=int, default=20, help="the limit for each workflow")
	args = parser.parse_args()
	for stream in (sys.stdout, sys.stderr):
		stream.reconfigure(encoding="utf-8")
	clone = Path(args.clone).resolve()
	paths = [path for path, _ in pr_workflows(clone) if not args.workflow or path.name in args.workflow]
	if missing := set(args.workflow or ()) - {path.name for path in paths}:
		cannot(f"no such pull-request workflow: {', '.join(sorted(missing))}")
	if not paths:
		cannot("this repo has no workflow that runs on pull requests")
	act = tools()
	logs = clone.parent / "notes" / f"ci-{clone.name}"
	logs.mkdir(parents=True, exist_ok=True)
	place = wait_for_turn()
	copy = None
	if (clone / ".git").is_file():
		try:
			copy = whole_clone(clone, logs / "clone")
		except (StepFailed, OSError) as e:
			cannot(f"could not copy the worktree: {e}")
		paths = [copy / path.relative_to(clone) for path in paths]
	tally = {"PASS": 0, "FAIL": 0, "NOT RUN": 0}
	for path in paths:
		print(path.name)
		for verdict, name, detail in run_workflow(act, copy or clone, path, args.job, args.minutes, logs):
			tally[verdict] += 1
			print(f"  {verdict} {name}" + (f": {detail}" if verdict == "NOT RUN" else f"\n{detail}" if detail else ""))
	print(f"{tally['PASS']} passed, {tally['FAIL']} failed, {tally['NOT RUN']} not run. Logs: {logs}")
	place.close()
	if copy:
		remove_tree(copy)
	sys.exit(1 if tally["FAIL"] else 0 if tally["PASS"] else 3)


if __name__ == "__main__":
	main()
