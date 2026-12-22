"""
rebase.py: rebase a pull request's branch onto its base in a scratch clone, and stop there.

It never pushes. The executed-fix gate (references/method.md) needs the repo's tests and the rebase gate to run between
the rebase and the push, so the script keeps the workspace and prints the push command for after that. The lease in that
command names the commit this run started from: a push over anyone else's newer commit is refused.

Exit 0: rebased, workspace kept. Exit 1: a step failed or nothing was left to rebase, workspace removed. Exit 3: the
rebase stopped on conflicts, workspace kept.
"""

import argparse
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile


def run_cmd(cmd, cwd=None, env=None, timeout=None):
	"""The finished process, or None when the program is missing or timed out."""
	try:
		return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=timeout)
	except (OSError, subprocess.TimeoutExpired) as e:
		print(f"Error running {cmd[0]}: {e}", file=sys.stderr)
		return None


class StepFailed(Exception):
	pass


def step(what, cmd, cwd=None):
	"""Run one step that the next one depends on; its output, or StepFailed."""
	res = run_cmd(cmd, cwd=cwd)
	if res is None or res.returncode != 0:
		raise StepFailed(f"{what} failed: {(res.stderr or res.stdout).strip()[:500] if res else 'could not run ' + cmd[0]}")
	return res.stdout.strip()


def remove_tree(path):
	"""Delete the scratch folder; git marks its object files read-only, which stops a plain rmtree on Windows."""

	def writable(func, name, _):
		os.chmod(name, stat.S_IWRITE)
		func(name)

	try:
		shutil.rmtree(path, onexc=writable)
	except OSError as e:
		print(f"Could not remove {path}: {e}", file=sys.stderr)


def rebase(repo, pr, tmp_dir):
	"""Clone, fetch and rebase; True when clean, False on conflicts."""
	info = json.loads(step("reading the PR", ["gh", "pr", "view", str(pr), "--repo", repo, "--json", "headRefName,baseRefName,headRepository,headRefOid"]))
	head, base, old_sha = info["headRefName"], info["baseRefName"], info["headRefOid"]
	fork = (info.get("headRepository") or {}).get("nameWithOwner")
	if not fork:
		raise StepFailed("the PR's head repository is gone")
	print(f"Rebasing {repo}#{pr}: {fork}:{head} onto {base}")

	repo_dir = tmp_dir / "repo"
	step("cloning", ["gh", "repo", "clone", repo, str(repo_dir), "--", "--filter=blob:none", "--branch", base])
	(repo_dir / ".git" / "info").mkdir(exist_ok=True)
	with open(repo_dir / ".git" / "info" / "exclude", "a", encoding="utf-8") as exclude:
		exclude.write(".codegraph/\n")
	index = run_cmd([shutil.which("codegraph") or "codegraph", "init", "-y"], cwd=repo_dir, env={**os.environ, "CODEGRAPH_PARSE_WORKERS": "2"}, timeout=900)
	if index is None or index.returncode != 0:
		print("WARNING: no CodeGraph index was built; the rebase goes on without it.")

	step("adding the fork", ["git", "remote", "add", "fork", f"https://github.com/{fork}.git"], cwd=repo_dir)
	step("fetching the PR's branch", ["git", "fetch", "fork", f"+refs/heads/{head}:refs/remotes/fork/{head}"], cwd=repo_dir)
	fetched = step("reading the PR's commit", ["git", "rev-parse", f"refs/remotes/fork/{head}"], cwd=repo_dir)
	if fetched != old_sha:
		raise StepFailed(f"the PR moved from {old_sha[:10]} to {fetched[:10]} while this ran; start again")
	# A name of its own: the PR's branch can share the base branch's name, which the clone has already checked out.
	step("creating the work branch", ["git", "switch", "--no-track", "-c", f"rebase-{pr}", f"refs/remotes/fork/{head}"], cwd=repo_dir)

	res = run_cmd(["git", "rebase", f"refs/remotes/origin/{base}"], cwd=repo_dir)
	# Only unmerged files are a conflict; a rebase can also stop on a failed signature or hook.
	if res is None or (res.returncode != 0 and not step("reading the conflicts", ["git", "ls-files", "--unmerged"], cwd=repo_dir)):
		raise StepFailed(f"rebasing failed: {res.stderr.strip()[:500] if res else 'git did not run'}")
	if res.returncode != 0:
		print(f"[CONFLICT] The rebase stopped. Resolve it in {repo_dir}, then `git rebase --continue`.")
		print(step("reading the status", ["git", "status"], cwd=repo_dir))
	else:
		if step("counting the PR's commits", ["git", "rev-list", "--count", f"refs/remotes/origin/{base}..HEAD"], cwd=repo_dir) == "0":
			raise StepFailed(f"every change of the PR is already in {base}, so nothing is left to push")
		print(f"[REBASED] New HEAD: {step('reading the new commit', ['git', 'rev-parse', 'HEAD'], cwd=repo_dir)}. Nothing has been pushed.")
	print(f"Workspace: {tmp_dir}")
	# The work branch, not HEAD: in the middle of a rebase HEAD holds only part of the PR, and the branch still holds all of it.
	print(f"Once the rebase is finished and the tests and the rebase gate pass there: git push --force-with-lease={head}:{old_sha} fork rebase-{pr}:refs/heads/{head}")
	return res.returncode == 0


def main():
	parser = argparse.ArgumentParser(description="Rebase a PR's branch in a scratch clone. Never pushes.")
	parser.add_argument("repo", help="Target upstream repository (e.g. vercel-labs/skills)")
	parser.add_argument("pr", type=int, help="PR number")
	args = parser.parse_args()
	sys.stdout.reconfigure(encoding="utf-8")

	tmp_dir = Path(tempfile.mkdtemp(prefix=f"gh-rebase-{args.pr}-"))
	try:
		clean = rebase(args.repo, args.pr, tmp_dir)
	except StepFailed as e:
		print(f"[FAILED] {e}", file=sys.stderr)
		remove_tree(tmp_dir)
		sys.exit(1)
	sys.exit(0 if clean else 3)


if __name__ == "__main__":
	main()
