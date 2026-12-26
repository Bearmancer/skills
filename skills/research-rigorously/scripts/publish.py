import contextlib
import hashlib
import re
import subprocess
import time
from collections import namedtuple
from pathlib import Path

from . import site, workspace
from .fetch import http_fetch
from .locks import LockTimeout, file_lock

# Always rebuilt from the clone at publish; the render dir holds one topic only.
HOME_INDEX = ("index.html", "assets/course-index.js")


class PublishError(RuntimeError):
	pass


PublishResult = namedtuple("PublishResult", "sha base branch pushed", defaults=(None, None, None, False))


def default_live_fetch(url):
	r = http_fetch(url, {"User-Agent": "research-rigorously-live-check/1", "Cache-Control": "no-cache"}, 30)
	return r.status, r.body


# One policy for publish and remove: a 5 s poll over a 240 s window, so a page that is live early is
# seen early and a slow deploy still has its minutes.
LIVE_ATTEMPTS = 48
LIVE_DELAY = 5.0


def live_problems(fetch, base, expected, removed=(), index=None):
	"""Published pages must match byte for byte and removed ones 404. The home index is shared with every
	other publish, so it is held only to what this one did to it: `index` is rel -> (the pages it must
	list, the pages it must not)."""
	problems = []
	for rel, want in expected.items():
		code, body = fetch(f"{base}/{rel}")
		if code != 200:
			problems.append(f"{rel}: HTTP {code}")
		elif site.lf(body) != want:
			problems.append(f"{rel}: live bytes differ from the published file")
	for rel in removed:
		code, _ = fetch(f"{base}/{rel}")
		if code != 404:
			problems.append(f"{rel}: HTTP {code}, want 404")
	for rel, (listed, unlisted) in (index or {}).items():
		code, body = fetch(f"{base}/{rel}")
		if code != 200:
			problems.append(f"{rel}: HTTP {code}")
			continue
		text = body.decode("utf-8", errors="replace")
		problems += [f"{rel}: does not list {page}" for page in listed if f'"{page}"' not in text]
		problems += [f"{rel}: still lists {page}" for page in unlisted if f'"{page}"' in text]
	return problems


def live_check_until(fetch, base, expected, removed=(), sleep=None, index=None):
	"""The one retry loop; returns (problems, attempts)."""
	sleep = sleep or time.sleep
	for attempt in range(LIVE_ATTEMPTS):
		problems = live_problems(fetch, base, expected, removed, index)
		if not problems or attempt == LIVE_ATTEMPTS - 1:
			return problems, attempt + 1
		sleep(LIVE_DELAY)


@contextlib.contextmanager
def topic_lock(layout):
	"""One publish or removal of a topic at a time: they share its pages and its run's scratch folders."""
	with contextlib.ExitStack() as held:
		try:
			held.enter_context(file_lock(layout.lock, timeout=0))
		except LockTimeout:
			raise ValueError(f"{layout.topic} is already being published or removed by another rr") from None
		yield


def _hash(data):
	return None if data is None else hashlib.sha256(site.lf(data)).hexdigest()


def _digest(path):
	"""The hash of a file's content, None where there is no file."""
	return _hash(path.read_bytes()) if path.is_file() else None


def rendered_files(root):
	"""Every file the render phase staged, as site-relative posix paths."""
	root = Path(root)
	return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def run_git(cwd, *args, check=True):
	proc = subprocess.run(
		["git", "-C", str(cwd), *args],
		capture_output=True,
		text=True,
		encoding="utf-8",
		check=False,
	)
	if check and proc.returncode != 0:
		raise PublishError(f"git {' '.join(args)} failed ({proc.returncode}): {(proc.stderr or proc.stdout).strip()[:300]}")
	return (proc.stdout or "").strip() if proc.returncode == 0 else ""


def _ok(cwd, *args):
	return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, check=False).returncode == 0


class GitPublisher:
	"""Publishes by writing the run's pages into the clone on `master`.

	The clone must be on `master`, hold no commit of the owner's that origin lacks, be clean in the
	paths the publish writes, and is fast-forwarded before anything is written. The paths are committed
	by name, never `-A`, so unrelated work stays untouched. They are journalled before they are written,
	so that what a kill leaves can be undone without touching anything else.
	"""

	def __init__(self, main_root, remote="origin", lock_timeout=600.0, git=run_git, state_root=None):
		self.main_root = Path(main_root)
		if not (self.main_root / ".git").exists():
			raise PublishError(f"site root {self.main_root} is not a git clone; clone the site repo first")
		self.remote = remote
		self.lock_timeout = lock_timeout
		self.git = git
		self.state_root = workspace._root(state_root)
		self.has_remote = bool(git(self.main_root, "remote"))

	@property
	def lock_path(self):
		return workspace.publish_lock_file(self.state_root)

	@property
	def pending_path(self):
		return self.lock_path.with_suffix(".pending")

	@property
	def journal_path(self):
		"""What is being written into this clone right now."""
		return self.state_root / f"journal-{hashlib.sha256(str(self.main_root.resolve()).encode('utf-8')).hexdigest()[:16]}.json"

	def head(self):
		return self.git(self.main_root, "rev-parse", "HEAD")

	def _g(self, *args, check=True):
		return self.git(self.main_root, *args, check=check)

	def _require_master(self):
		branch = self._g("rev-parse", "--abbrev-ref", "HEAD")
		if branch != "master":
			raise PublishError(f"the site clone is on {branch!r}, not 'master': check out master in {self.main_root} before publishing")

	def _require_clean(self, paths):
		dirty = self._g("status", "--porcelain", "--ignored", "--untracked-files=all", "--", *paths)
		if dirty:
			raise PublishError("the site clone has uncommitted changes in paths this run writes; commit or discard them first:\n" + dirty)

	def _require_idle(self):
		git_dir = Path(self._g("rev-parse", "--absolute-git-dir"))
		busy = ("REVERT_HEAD", "CHERRY_PICK_HEAD", "MERGE_HEAD")
		if any((git_dir / name).exists() for name in busy) or self._g("diff", "--name-only", "--diff-filter=U"):
			raise PublishError("the site clone has a revert, cherry-pick or merge in progress; finish or abort it first")
		self._g("update-index", "-q", "--refresh")

	def _require_level(self, own=None):
		"""Pushing master sends every commit on it: refuse any but `own`."""
		if not self.has_remote:
			return
		ahead = [line.split(" ", 1) for line in self._g("log", "--format=%H %h %s", "FETCH_HEAD..HEAD").splitlines()]
		if others := [shown for sha, shown in ahead if sha != own]:
			raise PublishError("the site clone has commits that are not on origin, and publishing would push them; push or remove them first:\n" + "\n".join(others))

	def _pull(self):
		if self.has_remote:
			self._g("pull", "--ff-only", "-q", self.remote, "master")

	def _on_remote(self, sha):
		self._g("fetch", "-q", self.remote, "master")
		return _ok(self.main_root, "merge-base", "--is-ancestor", sha, "FETCH_HEAD")

	def _drop(self, base):
		held = self._g("diff", "--cached", "--name-only").splitlines()
		self._g("reset", "-q", "--keep", base)
		if held:
			self._g("add", "--", *held, check=False)

	def _prune_folders(self, paths):
		for rel in paths:
			folder = (self.main_root / rel).parent
			while folder != self.main_root and folder.is_dir() and not any(folder.iterdir()):
				folder.rmdir()
				folder = folder.parent

	def _restore(self, paths):
		paths = list(paths)
		if not paths:
			return
		self._g("reset", "-q", "--", *paths, check=False)
		tracked = self._g("ls-tree", "-r", "--name-only", "HEAD", "--", *paths, check=False).splitlines()
		if tracked:
			self._g("restore", "--source=HEAD", "--worktree", "--", *tracked, check=False)
		self._g("clean", "-fdq", "--", *paths, check=False)
		self._prune_folders(paths)

	def _undo(self, note):
		"""Take back what a killed publish wrote, or the commit it made and never pushed."""
		head = self.head()
		if note["message"].startswith("Revert "):
			self._g("revert", "--quit", check=False)
		if head == note["base"]:
			mine = []
			for rel, digest in note["files"].items():
				path = self.main_root / rel
				for left in path.parent.glob(f".{path.name}.*"):
					if re.fullmatch(rf"\.{re.escape(path.name)}\.\d+\.\d+", left.name):
						left.unlink()
				# Only a file that still holds what was written there: anything else is the owner's.
				if _digest(path) == digest:
					mine.append(rel)
			self._restore(mine)
			self._prune_folders(note["files"])
		elif self.has_remote and self._g("rev-parse", "HEAD^") == note["base"] and self._g("log", "-1", "--format=%s") == note["message"] and not self._on_remote(head):
			self._drop(note["base"])

	def _recover(self):
		if note := workspace.read_json(self.journal_path):
			self._undo(note)
			self.journal_path.unlink()
		# Dropping a commit resets the branch checked out: nothing of the owner's may be in progress.
		self._require_idle()
		if not (self.has_remote and self.pending_path.exists()):
			return
		sha, base = self.pending_path.read_text(encoding="utf-8").split()
		if _ok(self.main_root, "merge-base", "--is-ancestor", sha, "HEAD") and not self._on_remote(sha):
			if self.head() != sha:
				raise PublishError(f"commit {sha[:8]} from an earlier run is unpushed and has other commits on top; push or remove it by hand")
			self._drop(base)
		self.pending_path.unlink(missing_ok=True)

	def recover(self):
		with file_lock(self.lock_path, timeout=self.lock_timeout):
			self._require_master()
			self._recover()

	def standing(self, message):
		"""The publish with this subject that no revert has undone, pushed if a kill left it local; else None.

		A revert quotes the subject, so the newest commit that names it says which of the two stands.
		"""
		with file_lock(self.lock_path, timeout=self.lock_timeout):
			self._require_master()
			self._recover()
			self._pull()
			sha, _, subject = self._g("log", "-1", "--fixed-strings", f"--grep={message}", "--format=%H %s").partition(" ")
			found = subject == message
			self._require_level(sha if found else None)
			if not found:
				return None
			if self.has_remote:
				self._g("push", "-q", self.remote, "master")
			return PublishResult(sha=sha, base=self._g("rev-parse", f"{sha}^"), branch="master", pushed=self.has_remote)

	def deleted_in(self, sha):
		return self._g("diff-tree", "-r", "--no-commit-id", "--name-only", "--diff-filter=D", sha).splitlines()

	def _commit_push(self, paths, message, base, add=True):
		if add:
			self._g("add", "--", *paths)
		if not _ok(self.main_root, "diff", "--cached", "--quiet", "--", *paths):
			self._g("commit", "-q", "-m", message, "--", *paths)
		sha = self.head()
		if self.has_remote:
			if sha != base:
				self.pending_path.write_text(f"{sha} {base}", encoding="utf-8")
			try:
				self._g("push", "-q", self.remote, "master")
			except PublishError:
				if not self._on_remote(sha):
					self._drop(base)
					self.pending_path.unlink(missing_ok=True)
					raise
			self.pending_path.unlink(missing_ok=True)
		return PublishResult(sha=sha, base=base, branch="master", pushed=self.has_remote)

	def _write(self, files, note):
		"""Journal `files` (site path -> bytes, None to delete), then write them."""
		note["files"].update({rel: _hash(data) for rel, data in files.items()})
		workspace.write_json(self.journal_path, note)
		for rel, data in files.items():
			if data is None:
				(self.main_root / rel).unlink(missing_ok=True)
			else:
				workspace._atomic_write(self.main_root / rel, data)
		self._prune_folders(files)

	def apply(self, message, writes):
		"""Write what `writes()` returns once the clone is current, rebuild the home index, commit and push."""
		with file_lock(self.lock_path, timeout=self.lock_timeout):
			self._require_master()
			self._recover()
			self._pull()
			self._require_level()
			files = writes()
			self._require_clean([*files, *HOME_INDEX])
			note = {"base": self.head(), "message": message, "files": {}}
			try:
				self._write(files, note)
				self._write(site.index_files(self.main_root), note)
				done = self._commit_push(list(note["files"]), message, note["base"])
			except Exception:
				self._restore(note["files"])
				self.journal_path.unlink(missing_ok=True)
				raise
			self.journal_path.unlink(missing_ok=True)
			return done

	def _blob(self, spec):
		done = subprocess.run(["git", "-C", str(self.main_root), "cat-file", "blob", spec], capture_output=True, check=False)
		return done.stdout if done.returncode == 0 else None

	def revert(self, result):
		"""Undo the published commit on master with a revert commit, and push it."""
		if not result or not result.sha or result.sha == result.base:
			return PublishResult()
		with file_lock(self.lock_path, timeout=self.lock_timeout):
			self._require_master()
			self._recover()
			self._pull()
			self._require_level()
			changed = self._g("diff-tree", "-r", "--no-commit-id", "--name-only", result.sha).splitlines()
			pages = [p for p in changed if p not in HOME_INDEX]
			base = self.head()
			if pages and _ok(self.main_root, "diff", "--quiet", f"{result.sha}^", "HEAD", "--", *pages):
				return PublishResult(sha=base, base=result.sha, branch="master", pushed=self.has_remote)
			paths = [*pages, *HOME_INDEX]
			self._require_clean(paths)
			message = f'Revert "{self._g("log", "-1", "--format=%s", result.sha)}"'
			note = {"base": base, "message": message, "files": {rel: _hash(self._blob(f"{result.sha}^:{rel}")) for rel in paths}}
			workspace.write_json(self.journal_path, note)
			try:
				try:
					self._g("revert", "--no-commit", result.sha)
				except PublishError:
					unmerged = self._g("diff", "--name-only", "--diff-filter=U").splitlines()
					if not unmerged or set(unmerged) - set(HOME_INDEX):
						raise
					site.regenerate_index(self.main_root)
					self._g("add", "--", *HOME_INDEX)
				note["files"] = {rel: _digest(self.main_root / rel) for rel in paths}
				workspace.write_json(self.journal_path, note)
				done = self._commit_push(paths, f"{message}\n\nThis reverts commit {result.sha}.", base, add=False)
			except Exception:
				self._g("revert", "--quit", check=False)
				self._restore(paths)
				self.journal_path.unlink(missing_ok=True)
				raise
			self.journal_path.unlink(missing_ok=True)
			return done._replace(base=result.sha)
