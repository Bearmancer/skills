"""
workspace.py: the run directory of the github-create skill, from the first read of a repo's rules to the guarded delete.

  open <owner>/<repo>...     a run directory per repo, with only the files that can hold a rule: seconds on any repo
  index <dir>...             the rest of the clone and its CodeGraph index
  tree <dir> <name>          a git worktree for one issue or PR, with an index of its own copied from the base clone's
  close <dir>...             delete the run directory, unless it holds work that is not on GitHub

A run directory holds `repo` (the base clone), one folder per `tree`, `notes`, `ledgers`, and the drafts: every `.md` file
directly in it is a text that has not been posted yet, and `close` keeps the folder for it.
Several repos are opened or indexed three at a time. Exit 0 only when every one of them succeeded.
"""

import argparse
import os
import re
import shutil
import signal
import sqlite3
import stat
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

AT_ONCE = 3
INDEX_SECONDS = 180
# Past this many changed files a sync takes longer than a fresh index.
SYNC_LIMIT = 300
# Everything `preflight` reads from a clone: files at the root, .github, docs, decision records and rejected requests.
RULES = ("/*", "!/*/", "/.github/", "/.out-of-scope/", "/docs/*", "!/docs/*/", "/docs/adr/", "/docs/decisions/", "/docs/PULL_REQUEST_TEMPLATE/", "/PULL_REQUEST_TEMPLATE/", "/docs/*/*[Pp][Oo][Ll][Ii][Cc][YyIi]*")
# The name a run directory takes once its work is checked and only the delete is left.
CLOSING = "-closing"
RESERVED = re.compile(r"repo|notes|ledgers|scratch|owner-defaults.*", re.IGNORECASE)


class StepFailed(Exception):
	pass


def step(what, cmd, cwd=None):
	"""Run one step that the next one depends on; its output, or StepFailed."""
	try:
		res = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
	except OSError as e:
		raise StepFailed(f"{what} failed: could not run {cmd[0]}: {e}") from e
	if res.returncode != 0:
		raise StepFailed(f"{what} failed: {(res.stderr or res.stdout).strip()[:500]}")
	return res.stdout.strip()


def git(where, *argv):
	return step(f"git {argv[0]}", ["git", "-C", str(where), *argv])


def stop_tree(proc):
	"""End a process and everything it started. A plain kill ends only the first one, and the rest go on writing."""
	if os.name == "nt":
		subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
	else:
		try:
			os.killpg(proc.pid, signal.SIGKILL)
		except ProcessLookupError:
			pass
	proc.wait()


def interrupt(proc):
	"""Ask a command to stop and clean up after itself, as Ctrl+C would."""
	try:
		if os.name == "nt":
			proc.send_signal(signal.CTRL_BREAK_EVENT)
		else:
			os.killpg(proc.pid, signal.SIGINT)
		proc.wait(timeout=20)
	except (OSError, subprocess.TimeoutExpired):
		pass


def run_limited(cmd, seconds, cwd=None, env=None, polite=False):
	"""(exit code, output) of a command, with None as the exit code when it ran past the limit and was stopped.

	`polite` first gives it the chance to clean up, which act needs to remove its containers.

	The output goes through a file: a pipe stays open as long as any child of a stopped command does.
	"""
	with tempfile.TemporaryFile() as out:
		group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
		proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, **group)
		try:
			code = proc.wait(timeout=seconds)
		except subprocess.TimeoutExpired:
			if polite:
				interrupt(proc)
			stop_tree(proc)
			code = None
		except BaseException:
			stop_tree(proc)
			raise
		out.seek(0)
		return code, out.read().decode("utf-8", errors="replace").strip()


def remove_tree(path):
	"""Delete a folder; git marks its object files read-only, which stops a plain rmtree on Windows."""

	def writable(func, name, _):
		os.chmod(name, stat.S_IWRITE)
		func(name)

	shutil.rmtree(path, onexc=writable)


def codegraph(*argv, cwd, seconds):
	exe = shutil.which("codegraph")
	if not exe:
		raise StepFailed("codegraph is not on PATH")
	return run_limited([exe, *argv], seconds, cwd=cwd, env={**os.environ, "CODEGRAPH_PARSE_WORKERS": "2"})


def drop_index(where):
	if (where / ".codegraph").exists():
		remove_tree(where / ".codegraph")


def build_index(where, seconds=INDEX_SECONDS):
	"""Index a checkout; False when it ran past the limit, with nothing half-built left to query."""
	drop_index(where)
	code, out = codegraph("init", "-y", "--local-only", cwd=where, seconds=seconds)
	if code == 0:
		return True
	drop_index(where)
	if code is None:
		return False
	raise StepFailed(f"codegraph init failed in {where}: {out[-500:]}")


def copy_index(source, target):
	"""Copy the base's index and bring it up to the target's files; False, with the copy gone, when that fails: it would answer wrong."""
	(target / ".codegraph").mkdir()
	shutil.copy(source / ".codegraph" / ".gitignore", target / ".codegraph" / ".gitignore")
	# SQLite's own copy takes in what still sits in the write-ahead log; a file copy does not.
	old, new = sqlite3.connect(source / ".codegraph" / "codegraph.db"), sqlite3.connect(target / ".codegraph" / "codegraph.db")
	try:
		old.backup(new)
	finally:
		old.close()
		new.close()
	code, _ = codegraph("sync", cwd=target, seconds=INDEX_SECONDS)
	if code != 0:
		drop_index(target)
	return code == 0


def no_index(where):
	return f"NO INDEX for {where}: it took too long. Trace callers by text search there, and say so in the report."


def open_repo(slug):
	if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", slug):
		raise StepFailed(f"bad repo {slug!r}; expected owner/repo")
	d = Path(tempfile.mkdtemp(prefix=f"gh-{slug.split('/')[1][:20]}-"))
	repo = d / "repo"
	try:
		step(f"cloning {slug}", ["gh", "repo", "clone", slug, str(repo), "--", "--depth", "1", "--filter=blob:none", "--no-checkout", "-c", "core.longpaths=true"])
		git(repo, "sparse-checkout", "set", "--no-cone", *RULES)
		git(repo, "checkout", "-q")
	except StepFailed:
		remove_tree(d)
		raise
	return f"{slug}: {d}\nrules only, at {git(repo, 'rev-parse', 'HEAD')}; run `index` before you read any code"


def index_repo(d, seconds):
	repo = Path(d) / "repo"
	before = git(repo, "rev-parse", "HEAD")
	if git(repo, "rev-parse", "--is-shallow-repository") == "true":
		git(repo, "remote", "set-branches", "origin", "*")
		git(repo, "fetch", "-q", "--unshallow", "--tags", "--filter=blob:none", "origin")
	git(repo, "sparse-checkout", "disable")
	git(repo, "merge", "-q", "--ff-only", "origin/HEAD")
	after = git(repo, "rev-parse", "HEAD")
	lines = [f"{d}: every file, at {after}"]
	if after != before:
		lines.append(f"MOVED: the default branch was at {before} when you read the rules. Read the contract again.")
	lines.append("index: ok" if build_index(repo, seconds) else no_index(repo))
	return "\n".join(lines)


def add_tree(d, name, branch, start):
	d = Path(d)
	repo, where = d / "repo", d / name
	if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name) or RESERVED.fullmatch(name):
		raise StepFailed(f"bad name {name!r}: letters, digits, dots, dashes and underscores, and not a folder the run uses itself")
	if git(repo, "rev-parse", "--is-shallow-repository") == "true":
		raise StepFailed("only the rules are here; run `index` first")
	git(repo, "worktree", "add", "-q", "--no-track", "-b", branch, str(where), start)
	head = f"{where}: branch {branch} at {git(where, 'rev-parse', 'HEAD')}"
	if not (repo / ".codegraph" / "codegraph.db").exists():
		return f"{head}\n{no_index(where)}"
	# The base clone's index is of its own HEAD.
	changed = len(git(repo, "diff", "--name-only", "HEAD", branch).splitlines())
	done = (changed <= SYNC_LIMIT and copy_index(repo, where)) or build_index(where)
	return f"{head}\n{'index: ok' if done else no_index(where)}"


def unsaved(d):
	"""What the run directory holds that GitHub does not, one line each; a git that cannot answer counts as unsaved work."""
	found = [f"unposted draft: {p.name}" for p in sorted(Path(d).glob("*.md", case_sensitive=False)) if p.is_file()]
	repo = Path(d) / "repo"
	if not (repo / ".git").exists():
		return found
	try:
		trees = [line[len("worktree ") :] for line in git(repo, "worktree", "list", "--porcelain").splitlines() if line.startswith("worktree ")]
		found += [f"stash: {line}" for line in git(repo, "stash", "list").splitlines()]
		found += [f"commit: {line}" for line in git(repo, "log", "--branches", "--not", "--remotes", "--oneline").splitlines()]
		for tree in trees:
			if not Path(tree).exists():
				continue
			found += [f"commit on no branch in {tree}: {line}" for line in git(tree, "log", "HEAD", "--not", "--branches", "--remotes", "--oneline").splitlines()]
			found += [f"file in {tree}: {line}" for line in git(tree, "status", "--porcelain").splitlines()]
	except StepFailed as e:
		found.append(str(e))
	return found


def state_dir():
	return Path(os.environ.get("GITHUB_CREATE_STATE_DIR") or Path.home() / ".github-create")


def close_run(d):
	d = Path(d)
	if not re.match(r"gh-.", d.name) or not d.is_absolute():
		raise StepFailed(f"refusing to delete '{d}': not the full path of a run directory")
	if not d.is_dir():
		raise StepFailed(f"'{d}' is not there")
	if not d.name.endswith(CLOSING):
		if left := unsaved(d):
			raise StepFailed(f"kept '{d}', it holds work that is not on GitHub:\n  " + "\n  ".join(left[:20]))
		for ledger in sorted((d / "ledgers").glob("*.md")):
			kept = state_dir() / "ledgers" / d.name
			kept.mkdir(parents=True, exist_ok=True)
			shutil.copy(ledger, kept / ledger.name)
			print(f"ledger: {kept / ledger.name}")
	# Windows refuses the rename while a program still uses the folder, so it fails whole instead of half deleted.
	try:
		going = d if d.name.endswith(CLOSING) else d.rename(d.with_name(d.name + CLOSING))
		remove_tree(going)
	except OSError as e:
		raise StepFailed(f"could not delete '{d}': {e}. Close whatever still uses it, then run `close` on what is left: {', '.join(map(str, d.parent.glob(d.name + '*')))}") from e
	return f"deleted {d}"


def attempt(work, item):
	try:
		return True, work(item)
	except StepFailed as e:
		return False, f"[FAILED] {e}"


def each(work, items):
	"""Do the same for every item, a few at a time, and print each one's result whole."""
	with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
		results = list(pool.map(lambda item: attempt(work, item), items))
	for ok, text in results:
		print(text, file=sys.stdout if ok else sys.stderr)
	return all(ok for ok, _ in results)


def main():
	parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	sub = parser.add_subparsers(dest="cmd", required=True)
	sub.add_parser("open").add_argument("repos", nargs="+", metavar="owner/repo")
	index = sub.add_parser("index")
	index.add_argument("dirs", nargs="+", metavar="dir")
	index.add_argument("--seconds", type=int, default=INDEX_SECONDS, help="stop each index that takes longer, and go on without it (default: %(default)s)")
	tree = sub.add_parser("tree")
	tree.add_argument("dir")
	tree.add_argument("name", help="the worktree's folder in the run directory")
	tree.add_argument("--branch", help="the branch to create; fix/<name> when left out")
	tree.add_argument("--from", dest="start", default="origin/HEAD", help="where the branch starts; the default branch when left out")
	sub.add_parser("close").add_argument("dirs", nargs="+", metavar="dir")
	args = parser.parse_args()
	for stream in (sys.stdout, sys.stderr):
		stream.reconfigure(encoding="utf-8")
	if args.cmd == "open":
		ok = each(open_repo, args.repos)
	elif args.cmd == "index":
		ok = each(lambda d: index_repo(d, args.seconds), args.dirs)
	elif args.cmd == "tree":
		ok = each(lambda name: add_tree(args.dir, name, args.branch or f"fix/{name}", args.start), [args.name])
	else:
		ok = each(close_run, args.dirs)
	sys.exit(0 if ok else 1)


if __name__ == "__main__":
	main()
