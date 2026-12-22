"""CI-check reads shared by the scripts: a check failed only when its bucket is fail or cancel, never by raw state."""

import json
import re
import subprocess
import sys

BUCKETS = {
	"SUCCESS": "pass",
	"SKIPPED": "skipping",
	"NEUTRAL": "skipping",
	"ERROR": "fail",
	"FAILURE": "fail",
	"TIMED_OUT": "fail",
	"ACTION_REQUIRED": "fail",
	"STARTUP_FAILURE": "fail",
	"CANCELLED": "cancel",
}


def check_state(check):
	"""The one state of an entry of `statusCheckRollup`: a check run has a status and a conclusion, a commit status only a state."""
	if check.get("state"):
		return str(check["state"]).upper()
	status = str(check.get("status") or "").upper()
	return str(check.get("conclusion") or "").upper() if status == "COMPLETED" else status


def bucket(check):
	"""The bucket `gh pr checks` would print, with a startup failure as a failure; an unknown state is pending, never passed."""
	return BUCKETS.get(check_state(check), "pending")


def current_checks(slug, pr, rollup):
	"""The rollup without the runs that a later run replaced.

	`gh pr view` lists both and does not say which event started a run, so where a name comes up twice, ask `gh pr checks`,
	which knows. When it cannot answer, the old runs stay: a check may then read as failed, never as passed.
	"""
	keys = [(c.get("name"), c.get("workflowName"), c.get("context")) for c in rollup]
	if len(set(keys)) == len(keys):
		return rollup
	latest = gh_json(run_cmd, "pr", "checks", str(pr), "--repo", slug, "--json", "name,state,link")
	return [{"name": c["name"], "state": c["state"], "detailsUrl": c["link"]} for c in latest] if latest else rollup


def run_cmd(cmd, show_error=False):
	"""A command's output, or None when it failed."""
	try:
		res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
	except OSError:
		return None
	if res.returncode != 0 and show_error:
		print(res.stderr.strip()[:500], file=sys.stderr)
	return res.stdout.strip() if res.returncode == 0 else None


def current_user():
	"""The signed-in login, read live. No fallback: a guess could pass a personal repo off as someone else's."""
	user = run_cmd(["gh", "api", "user", "--jq", ".login"])
	if not user:
		print("ERROR: `gh api user` did not answer, so the account is unknown; stopping.", file=sys.stderr)
		sys.exit(2)
	return user


def gh_json(run, *argv):
	try:
		return json.loads(run(["gh", *argv]) or "null")
	except ValueError:
		return None


FAILED_JOBS = ("failure", "timed_out")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
TS = re.compile(r"^\d{4}-\d\d-\d\dT[\d:.]+Z\s*")


def failed_checks(slug, pr, run):
	"""Failed checks of a PR, or None when the probe itself failed (fail closed)."""
	checks = gh_json(run, "pr", "checks", str(pr), "--repo", slug, "--json", "name,workflow,state,bucket,link")
	if checks is None:
		return None
	return [c for c in checks if str(c.get("bucket")).lower() in ("fail", "cancel")]


def log_tail(run, slug, run_id, job_id=None):
	"""Last lines of a run's (or one job's) failed log, joined; None when gh cannot answer."""
	out = run(["gh", "run", "view", str(run_id), "--repo", slug, "--log-failed", *(["--job", str(job_id)] if job_id else [])])
	if out is None:
		return None
	lines = [TS.sub("", ANSI.sub("", x.split("\t", 2)[-1]).strip()) for x in out.splitlines()]
	lines = [x for x in lines if x]
	marks = [i for i, x in enumerate(lines) if "##[error]" in x]
	if marks:  # the job log ends in cleanup noise, so start at the first error annotation
		return " / ".join(lines[max(0, marks[0] - 6) : marks[0] + 6])[:900]
	return " / ".join(lines[-12:])[-900:]
