import shutil
import subprocess
from collections import namedtuple
from pathlib import Path

from . import site, workspace
from .keys import file_lock

PAGES_BRANCH = "main"  # the branch GitHub Pages serves
# Always rebuilt from the clone at publish; the render dir holds one topic only.
HOME_INDEX = ("index.html", "assets/course-index.js")


class PublishError(RuntimeError):
    pass


PublishResult = namedtuple(
    "PublishResult", "sha base branch pushed", defaults=(None, None, None, False)
)


def rendered_files(root):
    """Every file the render phase staged, as site-relative posix paths."""
    root = Path(root)
    return sorted(
        p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()
    )


def run_git(cwd, *args, check=True):
    proc = subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if check and proc.returncode != 0:
        raise PublishError(
            f"git {' '.join(args)} failed ({proc.returncode}): {(proc.stderr or proc.stdout).strip()[:300]}"
        )
    return (proc.stdout or "").strip() if proc.returncode == 0 else ""


def _ok(cwd, *args):
    return (
        subprocess.run(
            ["git", "-C", str(cwd), *args], capture_output=True, check=False
        ).returncode
        == 0
    )


class GitPublisher:
    """Publishes by writing the run's pages into the clone on the Pages branch.

    The clone must be on `main`, clean in the paths the run writes, and
    fast-forwarded before anything is copied. The allowlist is committed by name,
    never `-A`, so unrelated work stays untouched.
    """

    def __init__(
        self,
        main_root,
        remote="origin",
        lock_timeout=600.0,
        git=run_git,
        pages_branch=PAGES_BRANCH,
        state_root=None,
    ):
        self.main_root = Path(main_root)
        if not (self.main_root / ".git").exists():
            raise PublishError(
                f"site root {self.main_root} is not a git clone; clone the site repo first"
            )
        self.remote = remote
        self.lock_timeout = lock_timeout
        self.git = git
        self.pages_branch = pages_branch
        self.state_root = workspace._root(state_root)
        self.has_remote = bool(git(self.main_root, "remote"))

    @property
    def lock_path(self):
        return workspace.publish_lock_file(self.state_root)

    def head(self):
        return self.git(self.main_root, "rev-parse", "HEAD")

    def _require_main(self):
        branch = self.git(self.main_root, "rev-parse", "--abbrev-ref", "HEAD")
        if branch != self.pages_branch:
            raise PublishError(
                f"the site clone is on {branch!r}, not {self.pages_branch!r}: check out "
                f"{self.pages_branch} in {self.main_root} before publishing"
            )

    def _require_clean(self, paths):
        dirty = self.git(self.main_root, "status", "--porcelain", "--", *paths)
        if dirty:
            raise PublishError(
                "the site clone has uncommitted changes in paths this run writes; "
                "commit or discard them first:\n" + dirty
            )

    def _pull(self):
        if self.has_remote:
            self.git(
                self.main_root,
                "pull",
                "--ff-only",
                "-q",
                self.remote,
                self.pages_branch,
            )

    @property
    def pending_path(self):
        return self.lock_path.with_suffix(".pending")

    def _g(self, *args, check=True):
        return self.git(self.main_root, *args, check=check)

    def _require_idle(self):
        git_dir = Path(self._g("rev-parse", "--absolute-git-dir"))
        busy = ("REVERT_HEAD", "CHERRY_PICK_HEAD", "MERGE_HEAD")
        if any((git_dir / name).exists() for name in busy) or self._g(
            "diff", "--name-only", "--diff-filter=U"
        ):
            raise PublishError(
                "the site clone has a revert, cherry-pick or merge in progress; "
                "finish or abort it first"
            )
        self._g("update-index", "-q", "--refresh")

    def _on_remote(self, sha):
        self._g("fetch", "-q", self.remote, self.pages_branch)
        return _ok(self.main_root, "merge-base", "--is-ancestor", sha, "FETCH_HEAD")

    def _drop(self, base):
        held = self._g("diff", "--cached", "--name-only").splitlines()
        self._g("reset", "-q", "--keep", base)
        if held:
            self._g("add", "--", *held, check=False)

    def _restore(self, paths):
        self._g("revert", "--quit", check=False)
        self._g("reset", "-q", "--", *paths, check=False)
        tracked = self._g(
            "ls-tree", "-r", "--name-only", "HEAD", "--", *paths, check=False
        ).splitlines()
        if tracked:
            self._g("restore", "--source=HEAD", "--worktree", "--", *tracked, check=False)
        self._g("clean", "-fdq", "--", *paths, check=False)

    def _recover(self):
        if not (self.has_remote and self.pending_path.exists()):
            return
        sha, base = self.pending_path.read_text(encoding="utf-8").split()
        if _ok(
            self.main_root, "merge-base", "--is-ancestor", sha, "HEAD"
        ) and not self._on_remote(sha):
            if self.head() != sha:
                raise PublishError(
                    f"commit {sha[:8]} from an earlier run is unpushed and has other "
                    "commits on top; push or remove it by hand"
                )
            self._drop(base)
        self.pending_path.unlink(missing_ok=True)

    def recover(self, own=None):
        with file_lock(self.lock_path, timeout=self.lock_timeout):
            # Dropping a commit resets the branch checked out: guard it first.
            self._require_main()
            self._require_idle()
            if own and self.has_remote:
                self.pending_path.write_text(" ".join(own), encoding="utf-8")
            self._recover()

    def deleted_in(self, sha):
        return self._g(
            "diff-tree", "-r", "--no-commit-id", "--name-only", "--diff-filter=D", sha
        ).splitlines()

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
                self._g("push", "-q", self.remote, self.pages_branch)
            except PublishError:
                if not self._on_remote(sha):
                    self._drop(base)
                    self.pending_path.unlink(missing_ok=True)
                    raise
            self.pending_path.unlink(missing_ok=True)
        return PublishResult(
            sha=sha, base=base, branch=self.pages_branch, pushed=self.has_remote
        )

    def apply(self, paths, message, change):
        paths = list(paths)
        with file_lock(self.lock_path, timeout=self.lock_timeout):
            self._require_main()
            self._require_idle()
            self._recover()
            self._require_clean(paths)
            self._pull()
            base = self.head()
            extra = []
            try:
                extra = list(change() or ())
                return self._commit_push([*paths, *extra], message, base)
            except Exception:
                self._restore([*paths, *extra])
                raise

    def publish(self, paths, source_root, message, generated=(), after=None):
        def change():
            for rel in paths:
                dst = self.main_root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(Path(source_root) / rel, dst)
            return after() if after is not None else ()

        return self.apply((*paths, *generated), message, change)

    def remove(self, paths, message, change):
        return self.apply(paths, message, change)

    def revert(self, result):
        """Undo the published commit on main with a revert commit, and push it."""
        if not result or not result.sha or result.sha == result.base:
            return PublishResult()
        with file_lock(self.lock_path, timeout=self.lock_timeout):
            self._require_main()
            self._require_idle()
            self._recover()
            self._pull()
            changed = self._g(
                "diff-tree", "-r", "--no-commit-id", "--name-only", result.sha
            ).splitlines()
            pages = [p for p in changed if p not in HOME_INDEX]
            base = self.head()
            if pages and _ok(
                self.main_root, "diff", "--quiet", f"{result.sha}^", "HEAD", "--", *pages
            ):
                return PublishResult(
                    sha=base, base=result.sha, branch=self.pages_branch, pushed=self.has_remote
                )
            paths = [*pages, *HOME_INDEX]
            self._require_clean(paths)
            try:
                try:
                    self._g("revert", "--no-commit", result.sha)
                except PublishError:
                    unmerged = self._g("diff", "--name-only", "--diff-filter=U").splitlines()
                    if not unmerged or set(unmerged) - set(HOME_INDEX):
                        raise
                    site.regenerate_index(self.main_root)
                    self._g("add", "--", *HOME_INDEX)
                subject = self._g("log", "-1", "--format=%s", result.sha)
                message = f'Revert "{subject}"\n\nThis reverts commit {result.sha}.'
                done = self._commit_push(paths, message, base, add=False)
                return done._replace(base=result.sha)
            except Exception:
                self._restore(paths)
                raise

    def cleanup(self):
        return None
