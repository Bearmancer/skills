"""The check bar of the scripts beside it: `uv run selfcheck.py [name part]`.

Each case runs a script as a user would, in a process, home and folder of its own. git is real and works on local
repositories; `gh` and `codegraph` are answered from the case's own list, so nothing reaches GitHub. A call the case did
not list fails, as it would with no network. Set GITHUB_CREATE_SCRIPTS to another copy's `scripts` folder to run the
same cases on it. Needs git, pwsh and ruamel.yaml. Exit 0 only when every case passes.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json, os, re, runpy, shutil, stat, subprocess, sys, tempfile

HERE = Path(__file__).resolve().parent
SCRIPTS = Path(os.environ.get("GITHUB_CREATE_SCRIPTS") or HERE)
CASES = []


# ---- inside the child process: run one script with `gh` answered from the case's list


def drive(script, plan_file, argv):
	plan = json.loads(Path(plan_file).read_text(encoding="utf-8"))
	real_run, real_which = subprocess.run, shutil.which

	def run(cmd, **kw):
		name = Path(str(cmd[0])).stem
		line = " ".join([name, *map(str, cmd[1:])])
		for rule in plan["rules"]:
			if re.search(rule["match"], line):
				with open(plan["log"], "a", encoding="utf-8") as log:
					log.write(line + "\n")
				if "clone" in rule:
					cmd, kw["cwd"] = ["git", "clone", "-q", rule["clone"], cmd[cmd.index("--") - 1]], None
					break
				res = subprocess.CompletedProcess(cmd, rule.get("rc", 0), rule.get("out", ""), rule.get("err", ""))
				if kw.get("check") and res.returncode:
					raise subprocess.CalledProcessError(res.returncode, cmd, res.stdout, res.stderr)
				return res
		else:
			if name != "git":
				return subprocess.CompletedProcess(cmd, 1, "", f"not listed: {line}")
		# Windows reads a child's output in the ANSI code page unless told otherwise; do the same everywhere.
		if kw.get("text") and not kw.get("encoding"):
			kw["encoding"] = "cp1252"
		return real_run(cmd, **kw)

	subprocess.run = run
	shutil.which = lambda name, *a, **kw: name if name in ("gh", "codegraph", "bun") else real_which(name, *a, **kw)
	sys.argv = [script, *argv]
	sys.path.insert(0, str(Path(script).parent))
	runpy.run_path(script, run_name="__main__")


# ---- the harness


class Result:
	def __init__(self, proc, calls):
		self.code, self.out, self.err, self.calls = proc.returncode, proc.stdout, proc.stderr, calls
		self.all = proc.stdout + proc.stderr

	def __repr__(self):
		return f"exit {self.code}\n{self.all[-900:]}\ncalls: {self.calls}"


class Box:
	"""One case's folder, home and `gh` answers."""

	def __init__(self, root):
		self.root = root
		self.home, self.cwd, self.tmp = root / "home", root / "cwd", root / "tmp"
		for d in (self.home, self.cwd, self.tmp):
			d.mkdir()
		self.rules = []
		self.config = self.home / ".gitconfig"
		self.config.write_text('[user]\n\tname = t\n\temail = t@example.com\n[init]\n\tdefaultBranch = main\n[core]\n\tautocrlf = false\n[protocol "file"]\n\tallow = always\n', encoding="utf-8")

	@property
	def env(self):
		drop = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "GITHUB_CREATE"))}
		return drop | {
			"HOME": str(self.home), "USERPROFILE": str(self.home), "GIT_CONFIG_GLOBAL": str(self.config), "GIT_CONFIG_NOSYSTEM": "1",
			"TMPDIR": str(self.tmp), "TEMP": str(self.tmp), "TMP": str(self.tmp), "PYTHONIOENCODING": "cp1252", "GIT_EDITOR": "true",
			"GITHUB_CREATE_STATE_DIR": str(self.root / "state"), "GIT_CEILING_DIRECTORIES": str(self.root), "PYTHONDONTWRITEBYTECODE": "1",
		}  # fmt: skip

	def git(self, where, *argv, ok=True):
		res = subprocess.run(["git", "-C", str(where), *argv], capture_output=True, text=True, encoding="utf-8", env=self.env)
		assert res.returncode == 0 or not ok, f"git {argv}: {res.stderr}"
		return res.stdout.strip()

	def commit(self, repo, name, text):
		(repo / name).parent.mkdir(parents=True, exist_ok=True)
		(repo / name).write_text(text, encoding="utf-8")
		self.git(repo, "add", "-A")
		self.git(repo, "commit", "-q", "-m", name)
		return self.git(repo, "rev-parse", "HEAD")

	def repo(self, path, **files):
		path.mkdir(parents=True)
		self.git(path, "init", "-q")
		for name, text in (files or {"README.md": "hello\n"}).items():
			self.commit(path, name, text)
		return path

	def gh(self, match, out="", rc=0, err="", **more):
		"""Answer the first call that matches; earlier answers win."""
		self.rules.append({"match": match, "out": out if isinstance(out, str) else json.dumps(out), "rc": rc, "err": err, **more})

	def run(self, script, *argv, cwd=None):
		plan, log = self.root / "plan.json", self.root / "calls.log"
		log.write_text("", encoding="utf-8")
		plan.write_text(json.dumps({"rules": self.rules, "log": str(log)}), encoding="utf-8")
		cmd = [sys.executable, str(Path(__file__).resolve()), "--drive", str(SCRIPTS / script), str(plan), *map(str, argv)]
		proc = subprocess.run(cmd, cwd=cwd or self.cwd, env=self.env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=100)
		return Result(proc, log.read_text(encoding="utf-8").splitlines())


def case(fn):
	CASES.append((fn.__name__, fn))
	return fn


def expect(ok, res):
	assert ok, res


# ---- rebase.py


def pull_request(box, head="fix", base="main", conflict=False):
	"""An upstream that has moved on and a fork whose PR branch holds one commit; returns the fork and that commit."""
	up = box.repo(box.root / "up" / "own" / "app.git", **{"a.txt": "one\n"})
	fork = box.root / "up" / "me" / "app.git"
	fork.parent.mkdir()
	box.git(box.root, "clone", "-q", str(up), str(fork))
	if head != "main":
		box.git(fork, "switch", "-q", "-c", head)
	sha = box.commit(fork, "a.txt" if conflict else "pr.txt", "pr work\n")
	box.git(fork, "switch", "-q", "--detach")
	box.commit(up, "a.txt", "upstream moved\n")
	with open(box.config, "a", encoding="utf-8") as f:
		f.write(f'[url "{(box.root / "up").as_uri()}/"]\n\tinsteadOf = https://github.com/\n')
	info = {"headRefName": head, "baseRefName": base, "headRepository": {"nameWithOwner": "me/app"}, "headRepositoryOwner": {"login": "me"}, "headRefOid": sha}
	box.gh(r"^gh pr view", info)
	box.gh(r"^gh repo clone", clone=up.as_uri())
	box.gh(r"^codegraph init")
	return fork, sha


def workspaces(box):
	return [p for p in box.tmp.iterdir() if p.name.startswith("gh-rebase-")]


@case
def rebase_never_overwrites_a_pr_branch_named_like_the_base(box):
	fork, sha = pull_request(box, head="main")
	box.run("rebase.py", "own/app", 7, "--push")
	assert box.git(fork, "rev-parse", "main") == sha, "the fork's branch lost the PR's commit"
	res = box.run("rebase.py", "own/app", 7)
	expect(res.code == 0, res)
	work = workspaces(box)[0] / "repo"
	assert (work / "pr.txt").exists() and (work / "a.txt").read_text() == "upstream moved\n"


@case
def rebase_never_pushes(box):
	fork, sha = pull_request(box)
	res = box.run("rebase.py", "own/app", 7, "--push")
	expect(res.code != 0, res)
	assert box.git(fork, "rev-parse", "fix") == sha


@case
def rebase_keeps_a_clean_result_and_prints_a_lease_on_the_old_commit(box):
	fork, sha = pull_request(box)
	res = box.run("rebase.py", "own/app", 7)
	expect(res.code == 0 and f"--force-with-lease=fix:{sha} fork rebase-7:refs/heads/fix" in res.out, res)
	work = workspaces(box)[0] / "repo"
	box.git(work, "push", "-q", f"--force-with-lease=fix:{sha}", "fork", "rebase-7:refs/heads/fix")
	assert box.git(fork, "rev-parse", "fix") == box.git(work, "rev-parse", "HEAD") != sha


@case
def rebase_reports_a_failed_fetch(box):
	fork, _ = pull_request(box)
	box.git(fork, "branch", "-D", "fix")
	res = box.run("rebase.py", "own/app", 7)
	expect(res.code == 1 and "SUCCESS" not in res.out and "fetching" in res.err, res)
	assert not workspaces(box)


@case
def rebase_reports_a_failed_clone(box):
	pull_request(box)
	box.rules = [r for r in box.rules if "clone" not in r["match"]]
	res = box.run("rebase.py", "own/app", 7)
	expect(res.code == 1 and "cloning failed" in res.err, res)
	assert not workspaces(box)


@case
def rebase_stops_when_the_pr_moved_meanwhile(box):
	fork, _ = pull_request(box)
	box.git(fork, "switch", "-q", "fix")
	box.commit(fork, "late.txt", "someone else\n")
	res = box.run("rebase.py", "own/app", 7)
	expect(res.code == 1 and "moved" in res.err, res)


@case
def rebase_conflict_is_no_success(box):
	pull_request(box, conflict=True)
	res = box.run("rebase.py", "own/app", 7)
	expect(res.code == 3 and "[CONFLICT]" in res.out, res)
	assert workspaces(box)


@case
def rebase_push_command_cannot_drop_commits_in_the_middle_of_a_conflict(box):
	fork, _ = pull_request(box, conflict=True)
	box.git(fork, "switch", "-q", "fix")
	sha = box.commit(fork, "later.txt", "second commit\n")
	box.rules[0]["out"] = box.rules[0]["out"].replace(json.loads(box.rules[0]["out"])["headRefOid"], sha)
	box.git(fork, "switch", "-q", "--detach")
	res = box.run("rebase.py", "own/app", 7)
	push = re.search(r"git (push .*)", res.out)
	expect(res.code == 3 and push, res)
	box.git(workspaces(box)[0] / "repo", *push[1].split(), ok=False)
	assert "later.txt" in box.git(fork, "ls-tree", "--name-only", "fix"), "the push dropped a commit"


@case
def rebase_reports_a_stop_that_is_no_conflict(box):
	pull_request(box)
	with open(box.config, "a", encoding="utf-8") as f:
		f.write("[commit]\n\tgpgSign = true\n[gpg]\n\tprogram = no-such-program\n")
	res = box.run("rebase.py", "own/app", 7)
	expect(res.code == 1 and "CONFLICT" not in res.out and "rebasing failed" in res.err, res)


@case
def rebase_says_when_the_work_is_already_upstream(box):
	pull_request(box)
	box.commit(box.root / "up" / "own" / "app.git", "pr.txt", "pr work\n")
	res = box.run("rebase.py", "own/app", 7)
	expect(res.code == 1 and "already in main" in res.err, res)


@case
def rebase_goes_on_without_an_index_and_says_so(box):
	pull_request(box)
	box.rules = [r for r in box.rules if "codegraph" not in r["match"]]
	res = box.run("rebase.py", "own/app", 7)
	expect(res.code == 0 and "WARNING" in res.out, res)


# ---- purge_branches.py


def fork_with(box, *branches, ahead=0, prs=(), count="0", batch=None, parent=True, more=False):
	"""One fork, me/app of own/app, with these branches besides main. `batch` is the GraphQL compare's answer for the first."""
	fork = {"nameWithOwner": "me/app", "name": "app", "parent": {"name": "app", "owner": {"login": "own"}} if parent else None, "defaultBranchRef": {"name": "main"}}
	box.gh(r"^gh api user", "me")
	box.gh(r"^gh repo list --fork", [fork])
	nodes = [{"headRefName": ref, "state": state, "headRepository": {"nameWithOwner": repo} if repo else None} for ref, state, repo in prs]
	box.gh(r"^gh api graphql .*viewer", {"data": {"viewer": {"pullRequests": {"pageInfo": {"hasNextPage": more, "endCursor": None}, "nodes": nodes}}}})
	box.gh(r"^gh api repos/own/app --jq", "main")
	box.gh(r"^gh api repos/me/app/branches", "\n".join(("main", *branches)))
	if batch is None:
		box.gh(r"^gh api graphql .*compare", rc=1)
	else:
		box.gh(r'^gh api graphql .*owner: "own", name: "app".*heads/main.*compare\(headRef: "me:', {"data": {"repository": {"c0": {"compare": {"status": "AHEAD" if batch else "BEHIND", "aheadBy": batch}}}}})
	box.gh(r"^gh api repos/own/app/compare/main\.\.\.me:", {"status": "ahead" if ahead else "behind", "ahead_by": ahead})
	box.gh(r"^gh api -X GET repos/\S+/pulls -f state=open", count)
	box.gh(r"^gh api -X DELETE")


def deleted(res):
	return [c.rsplit("/heads/", 1)[1] for c in res.calls if "-X DELETE" in c]


@case
def purge_deletes_a_merged_branch_with_nothing_of_its_own(box):
	fork_with(box, "done", prs=[("done", "MERGED", "me/app")])
	res = box.run("purge_branches.py")
	expect(deleted(res) == ["done"] and res.code == 0, res)


@case
def purge_keeps_a_branch_with_commits_of_its_own(box):
	fork_with(box, "squashed", ahead=2, prs=[("squashed", "MERGED", "me/app")])
	res = box.run("purge_branches.py")
	expect(deleted(res) == [] and res.code == 0, res)


@case
def purge_believes_the_batch_compare(box):
	fork_with(box, "squashed", batch=2, prs=[("squashed", "MERGED", "me/app")])
	res = box.run("purge_branches.py", "--verbose")
	expect(deleted(res) == [] and "ahead by 2" in res.out, res)


@case
def purge_deletes_on_a_batch_compare_that_the_second_look_confirms(box):
	fork_with(box, "done", batch=0)
	res = box.run("purge_branches.py")
	expect(deleted(res) == ["done"], res)


@case
def purge_keeps_a_branch_pushed_to_after_the_batch_compare(box):
	fork_with(box, "done", batch=0, ahead=1)
	res = box.run("purge_branches.py")
	expect(deleted(res) == [], res)


@case
def purge_keeps_a_branch_it_cannot_compare(box):
	fork_with(box, "done")
	box.rules = [r for r in box.rules if "own/app/compare" not in r["match"]]
	res = box.run("purge_branches.py")
	expect(deleted(res) == [] and "could not answer" in res.out, res)


@case
def purge_keeps_everything_when_the_upstream_is_unknown(box):
	fork_with(box, "done", parent=False)
	res = box.run("purge_branches.py")
	expect(deleted(res) == [], res)


@case
def purge_keeps_default_branches(box):
	fork_with(box, "master", "dev")
	res = box.run("purge_branches.py")
	expect(deleted(res) == [] and res.code == 0, res)


@case
def purge_stops_on_an_incomplete_pr_census(box):
	fork_with(box, "done", more=True)
	res = box.run("purge_branches.py")
	expect(deleted(res) == [] and res.code == 2, res)


@case
def purge_stops_when_a_branch_list_fails(box):
	fork_with(box, "done")
	box.rules = [r for r in box.rules if "me/app/branches" not in r["match"]]
	res = box.run("purge_branches.py")
	expect(deleted(res) == [] and res.code == 2, res)


@case
def purge_stops_when_git_cannot_list_worktrees(box):
	for probe in ("worktree list", "rev-parse .*rebase-merge"):
		box.rules = []
		shutil.rmtree(box.cwd / "app", ignore_errors=True)
		if (box.cwd / "app").exists():
			(box.cwd / "app").rename(box.root / "used")
		repo = checked_out(box)
		box.git(repo, "switch", "-q", "--detach")
		box.gh(rf"^git .*{probe}", rc=128, err="fatal")
		res = box.run("purge_branches.py")
		expect(deleted(res) == [] and res.code == 2, res)


@case
def purge_keeps_a_branch_checked_out_under_the_dev_folder(box):
	(box.home / "Dev").mkdir()
	box.cwd, away = box.home / "Dev", box.cwd
	checked_out(box)
	box.cwd = away
	res = box.run("purge_branches.py")
	expect(deleted(res) == [], res)


@case
def purge_keeps_a_branch_in_the_middle_of_a_bisect(box):
	repo = checked_out(box)
	first = box.git(repo, "rev-parse", "HEAD")
	for n in range(4):
		box.commit(repo, "sub/a.txt", f"{n}\n")
	box.git(repo, "bisect", "start", "HEAD", first)
	res = box.run("purge_branches.py")
	expect(deleted(res) == [], res)


@case
def purge_looks_for_open_prs_in_all_three_places(box):
	for query in (r"repos/own/app/pulls -f state=open -f head=me:shared", r"repos/me/app/pulls -f state=open -f head=me:shared", r"repos/me/app/pulls -f state=open -f base=shared"):
		box.rules = []
		box.gh(rf"^gh api -X GET {query}", "1")
		fork_with(box, "shared")
		res = box.run("purge_branches.py")
		expect(deleted(res) == [], res)


@case
def purge_dry_run_deletes_nothing(box):
	fork_with(box, "done")
	res = box.run("purge_branches.py", "--dry-run")
	expect(deleted(res) == [] and "[CANDIDATE] me/app:done" in res.out, res)


@case
def purge_stops_when_git_cannot_read_a_clone(box):
	fork_with(box, "done")
	box.repo(box.cwd / "app")
	box.gh(r"^git .* remote -v", rc=128, err="fatal")
	res = box.run("purge_branches.py")
	expect(deleted(res) == [] and res.code == 2, res)


@case
def purge_keeps_a_branch_someone_else_has_an_open_pr_on(box):
	fork_with(box, "shared", count="1")
	res = box.run("purge_branches.py")
	expect(deleted(res) == [], res)


@case
def purge_keeps_a_branch_when_the_open_pr_check_fails(box):
	fork_with(box, "shared")
	box.rules = [r for r in box.rules if "/pulls" not in r["match"]]
	res = box.run("purge_branches.py")
	expect(deleted(res) == [], res)


@case
def purge_keeps_an_open_pr_whose_head_repo_is_unknown(box):
	fork_with(box, "fix", prs=[("fix", "OPEN", None), ("fix", "CLOSED", "me/app")])
	res = box.run("purge_branches.py")
	expect(deleted(res) == [], res)


@case
def purge_refuses_a_fork_it_does_not_know(box):
	fork_with(box, "done")
	res = box.run("purge_branches.py", "--fork", "me/typo")
	expect(res.code == 2, res)


@case
def purge_reports_a_delete_that_failed(box):
	fork_with(box, "done")
	box.rules = [r for r in box.rules if "DELETE" not in r["match"]]
	box.gh(r"^gh api -X DELETE", rc=1, err="HTTP 403")
	res = box.run("purge_branches.py")
	expect(res.code == 1 and "[FAILED]" in res.out and "HTTP 403" in res.all, res)


@case
def purge_encodes_the_branch_name(box):
	fork_with(box, "fix/a?b#c")
	res = box.run("purge_branches.py")
	expect(deleted(res) == ["fix%2Fa%3Fb%23c"], res)


@case
def purge_does_not_guess_the_account(box):
	fork_with(box, "done")
	box.rules = [r for r in box.rules if "api user" not in r["match"]]
	box.repo(box.cwd / "app")
	box.git(box.cwd / "app", "remote", "add", "origin", "https://github.com/someone/app.git")
	res = box.run("purge_branches.py", cwd=box.cwd / "app")
	expect(deleted(res) == [] and res.code == 2, res)


def checked_out(box, url="https://github.com/me/app.git", local="wip", tracks="wip"):
	repo = box.repo(box.cwd / "app", **{"sub/a.txt": "one\n"})
	box.git(repo, "remote", "add", "fork", url)
	box.git(repo, "update-ref", f"refs/remotes/fork/{tracks}", "HEAD")
	box.git(repo, "switch", "-q", "--track", "-c", local, f"fork/{tracks}")
	fork_with(box, "wip")
	return repo


@case
def purge_keeps_a_checked_out_branch(box):
	checked_out(box)
	res = box.run("purge_branches.py")
	expect(deleted(res) == [], res)


@case
def purge_keeps_a_checked_out_branch_seen_from_a_subfolder(box):
	repo = checked_out(box)
	res = box.run("purge_branches.py", cwd=repo / "sub")
	expect(deleted(res) == [], res)


@case
def purge_keeps_a_checked_out_branch_behind_an_ssh_alias(box):
	checked_out(box, url="git@github-personal:me/app.git")
	res = box.run("purge_branches.py")
	expect(deleted(res) == [], res)


@case
def purge_keeps_a_checked_out_branch_with_another_local_name(box):
	checked_out(box, local="my-wip")
	res = box.run("purge_branches.py")
	expect(deleted(res) == [], res)


@case
def purge_keeps_a_branch_in_the_middle_of_a_rebase(box):
	repo = checked_out(box)
	box.git(repo, "switch", "-q", "main")
	box.commit(repo, "sub/a.txt", "main\n")
	box.git(repo, "switch", "-q", "wip")
	box.commit(repo, "sub/a.txt", "wip\n")
	box.git(repo, "rebase", "main", ok=False)
	assert (repo / ".git" / "rebase-merge").exists()
	res = box.run("purge_branches.py")
	expect(deleted(res) == [], res)


# ---- sweep.py


def census(box, *rollup, detail=True, title="Fix it", state="open"):
	def item(number, state):
		return {"repository": {"nameWithOwner": "own/app"}, "number": number, "title": title, "state": state, "url": f"https://github.com/own/app/pull/{number}"}

	box.gh(r"^gh api user", "me")
	box.gh(r"^gh repo list --fork", "[]")
	box.gh(r"^gh search prs", [item(1, state), item(2, "merged")])
	box.gh(r"^gh search issues", [item(3, "open"), item(4, "closed")])
	if detail:
		box.gh(r"^gh pr view", {"mergeable": "MERGEABLE", "reviewDecision": "", "headRefName": "fix", "statusCheckRollup": list(rollup)})


GREEN = {"name": "build", "status": "COMPLETED", "conclusion": "SUCCESS"}


@case
def sweep_does_not_guess_the_account(box):
	census(box)
	box.rules = [r for r in box.rules if "api user" not in r["match"]]
	repo = box.repo(box.cwd / "app")
	box.git(repo, "remote", "add", "origin", "https://github.com/someone/app.git")
	res = box.run("sweep.py", "--json", cwd=repo)
	expect(res.code == 2, res)


@case
def sweep_reports_a_pr_it_could_not_read(box):
	census(box, detail=False)
	res = box.run("sweep.py", "--json")
	expect(res.code == 1 and any("own/app#1" in w for w in json.loads(res.out)["warnings"]), res)


@case
def sweep_counts_only_passed_checks_as_passed(box):
	census(
		box,
		GREEN,
		{"context": "deploy", "state": "FAILURE"},
		{"name": "cancelled", "status": "COMPLETED", "conclusion": "CANCELLED"},
		{"name": "waiting", "status": "WAITING", "conclusion": ""},
		{"context": "slow", "state": "PENDING"},
		{"name": "late", "status": "COMPLETED", "conclusion": "TIMED_OUT"},
		{"name": "asks", "status": "COMPLETED", "conclusion": "ACTION_REQUIRED"},
	)
	res = box.run("sweep.py", "--json")
	pr = json.loads(res.out)["prs"][0]
	expect((pr["ci_total"], pr["ci_failures"], pr["ci_in_progress"]) == (7, 4, 2), res)


CANCELLED = GREEN | {"conclusion": "CANCELLED"}


@case
def a_replaced_run_does_not_count(box):
	box.gh(r"^gh pr checks", [{"name": "build", "bucket": "pass"}])
	census(box, CANCELLED, GREEN)
	res = box.run("sweep.py", "--json")
	pr = json.loads(res.out)["prs"][0]
	expect((pr["ci_total"], pr["ci_failures"]) == (1, 0), res)
	box.rules = box.rules[:1]
	res = status(box, CANCELLED, GREEN)
	expect("GREEN" in res.out, res)


@case
def a_replaced_run_still_counts_when_gh_cannot_say(box):
	res = status(box, CANCELLED, GREEN)
	expect("GREEN" not in res.out, res)


@case
def a_cancelled_run_of_another_event_still_counts(box):
	box.gh(r"^gh pr checks", [{"name": "build", "bucket": "pass"}, {"name": "build", "bucket": "cancel"}])
	res = status(box, CANCELLED, GREEN)
	expect("GREEN" not in res.out, res)


@case
def a_failed_job_is_not_hidden_by_a_passed_one_of_the_same_name(box):
	box.gh(r"^gh pr checks", [{"name": "build", "bucket": "pass", "state": "SUCCESS", "link": ""}])
	res = status(box, GREEN | {"conclusion": "FAILURE"}, GREEN)
	expect("GREEN" not in res.out, res)


@case
def sweep_reports_a_failed_issue_census(box):
	census(box, GREEN)
	box.rules = [r for r in box.rules if "search issues" not in r["match"]]
	res = box.run("sweep.py", "--json")
	expect(res.code == 1, res)


@case
def sweep_open_only_lists_what_is_open(box):
	census(box, GREEN)
	data = json.loads(box.run("sweep.py", "--open-only", "--json").out)
	assert [p["number"] for p in data["prs"]] == [1] and [i["number"] for i in data["issues"]] == [3], data
	res = box.run("sweep.py", "--open-only")
	expect("**#3**" in res.out, res)


@case
def sweep_prints_any_title(box):
	census(box, GREEN, title="Fix \N{ROCKET} \N{RIGHTWARDS ARROW} it")
	res = box.run("sweep.py")
	expect(res.code == 0 and "\N{ROCKET}" in res.out, res)


# ---- ci_status.py


def status(box, *rollup, title="Fix it"):
	box.gh(r"^gh pr view", {"title": title, "mergeable": "MERGEABLE", "headRefOid": "a" * 40, "commits": [{"oid": "b" * 40}], "statusCheckRollup": list(rollup)})
	return box.run("ci_status.py", "own/app", 1)


@case
def ci_status_green_when_all_passed(box):
	res = status(box, GREEN, {"context": "deploy", "state": "SUCCESS"})
	expect(res.code == 0 and "GREEN" in res.out and "aaaaaaaaaa" in res.out, res)


@case
def ci_status_sees_a_failed_commit_status(box):
	res = status(box, GREEN, {"context": "deploy", "state": "FAILURE"})
	expect("GREEN" not in res.out and "deploy" in res.out, res)


@case
def ci_status_sees_stale_and_startup_failures(box):
	for conclusion in ("STALE", "STARTUP_FAILURE"):
		box.rules = []
		res = status(box, GREEN, {"name": "odd", "status": "COMPLETED", "conclusion": conclusion})
		expect("GREEN" not in res.out, res)


@case
def ci_status_no_checks_is_not_green(box):
	res = status(box)
	expect("GREEN" not in res.out, res)


@case
def ci_status_prints_any_title(box):
	res = status(box, GREEN, title="Fix \N{ROCKET} it")
	expect(res.code == 0 and "\N{ROCKET}" in res.out, res)


# ---- preflight.py and rebase-gate.py

BANNER = "\n\n> *This was generated by AI during triage.*\n"
LAYOUT = f"## Counterfactual ledger\n\nx\n\n## Environment\n\ny\n\nhttps://github.com/own/app/blob/{'a' * 40}/x.py#L1-L2\n"


def comment(box, text):
	(box.root / "c.md").write_text(text + BANNER, encoding="utf-8")
	return box.run("preflight.py", "check-comment", "--body", box.root / "c.md")


@case
def comment_check_passes_a_clean_comment(box):
	res = comment(box, "Reproduced on main \N{RIGHTWARDS ARROW} see the log.")
	expect(res.code == 0, res)


@case
def comment_check_finds_a_token(box):
	res = comment(box, "ran with ghp_" + "a1B2" * 9)
	expect(res.code == 1, res)


@case
def comment_check_finds_a_home_path(box):
	for text in (r"C:\Users\someone\app.log", r"C:\\Users\\someone\\app.log", r"d:\users\someone", "C:/Users/someone", "/home/someone/x", "file:///home/someone", "/Users/someone/x", "/c/Users/someone/x", "/var/home/someone", "PATH=/bin:/Users/someone"):
		res = comment(box, f"log at {text} here")
		expect(res.code == 1, (text, res))


@case
def comment_check_passes_a_path_that_names_nobody(box):
	res = comment(box, r"see C:\Users\<user>\x, C:\Users\Public\x and /home/runner/work")
	expect(res.code == 0, res)


def clone_of(box, defaults=None, answer=None, folder="repo", **files):
	"""A clone of own/app; `defaults` is what own/.github holds, `answer` replaces GitHub's word on whether it exists."""
	d = box.root / "run"
	repo = box.repo(d / folder, **files)
	box.git(repo, "remote", "add", "origin", "https://github.com/own/app.git")
	if defaults:
		box.gh(r"^gh api repos/own/\.github", "own/.github")
		box.gh(r"^gh repo clone own/\.github", clone=box.repo(box.root / "defaults", **defaults).as_uri())
	box.gh(r"^gh api repos/own/\.github", **(answer or {"rc": 1, "err": "gh: Not Found (HTTP 404)"}))
	(d / "issue.md").write_text(LAYOUT, encoding="utf-8")
	return repo, d / "issue.md"


def check_issue(box, repo, body, policy="none"):
	return box.run("preflight.py", "check", repo, "issue", "--body", body, "--title", "t", "--ai-policy", policy)


@case
def contract_finds_a_policy_file_of_its_own(box):
	repo, body = clone_of(box, **{"AI_POLICY.md": "AI-generated pull requests are not accepted.\n"})
	res = box.run("preflight.py", "contract", repo, "issue")
	expect("file: AI_POLICY.md" in res.out and "AI policy: AI_POLICY.md:1" in res.out, res)
	res = check_issue(box, repo, body)
	expect(res.code == 1 and "AI policy lines exist" in res.out, res)


@case
def contract_finds_a_policy_file_whatever_its_name(box):
	names = ("GENERATIVE_AI.md", "AI Usage.md", "AI.adoc", "AI_POLICY", "docs/ai/policy.md", "docs/policies/ai.md", "docs/contributing/ai.md", ".github/LLM-USE.markdown")
	repo, _ = clone_of(box, **dict.fromkeys(names, "Ask first.\n"), **{"llms.txt": "x\n", "MAINTAINERS.md": "x\n", "docs/ai/models.md": "x\n"})
	res = box.run("preflight.py", "contract", repo, "issue")
	listed = {line.removeprefix("file: ").replace("\\", "/") for line in res.out.splitlines() if line.startswith("file: ")}
	expect(set(names) <= listed and not {"llms.txt", "MAINTAINERS.md", "docs/ai/models.md"} & listed, res)


@case
def contract_lists_policy_files_in_a_folder_named_like_a_template(box):
	repo, _ = clone_of(box, folder="astro-template", **{"AI_POLICY.md": "Ask first.\n"})
	res = box.run("preflight.py", "contract", repo, "issue")
	expect("file: AI_POLICY.md" in res.out, res)


@case
def contract_finds_a_policy_file_in_the_owners_defaults(box):
	repo, body = clone_of(box, defaults={"AI_POLICY.md": "AI-generated issues are banned.\n"})
	res = check_issue(box, repo, body)
	expect(res.code == 1 and "AI policy lines exist" in res.out, res)


@case
def a_broken_clone_of_the_owners_defaults_is_not_reused(box):
	repo, body = clone_of(box, answer={"out": "own/.github"})
	for _ in range(2):
		res = check_issue(box, repo, body)
		expect(res.code == 3, res)


@case
def contract_finds_an_inherited_policy(box):
	repo, body = clone_of(box, defaults={"CONTRIBUTING.md": "We do not accept AI-generated issues.\n"})
	res = box.run("preflight.py", "contract", repo, "issue")
	expect("owner's .github repo" in res.out and "AI-generated issues" in res.out, res)
	res = check_issue(box, repo, body)
	expect(res.code == 1 and "AI policy lines exist" in res.out, res)


@case
def own_contributing_guide_does_not_hide_the_owners_rules(box):
	repo, body = clone_of(box, defaults={"CONTRIBUTING.md": "AI-generated issues are closed on sight.\n"}, **{"docs/contributing.md": "Run tox.\n"})
	res = box.run("preflight.py", "contract", repo, "issue")
	expect("file: docs" in res.out and "owner's .github repo" in res.out and "closed on sight" in res.out, res)
	res = check_issue(box, repo, body)
	expect(res.code == 1 and "AI policy lines exist" in res.out, res)


FORM = "name: Bug\ndescription: d\nbody:\n  - type: input\n    attributes:\n      label: Version\n    validations:\n      required: true\n"


@case
def check_uses_an_inherited_issue_form(box):
	repo, body = clone_of(box, defaults={".github/ISSUE_TEMPLATE/bug.yml": FORM})
	res = check_issue(box, repo, body)
	expect(res.code == 1 and "Version" in res.out, res)


@case
def own_issue_config_switches_the_inherited_forms_off(box):
	own = {".github/ISSUE_TEMPLATE/config.yml": "blank_issues_enabled: true\n"}
	repo, body = clone_of(box, defaults={".github/ISSUE_TEMPLATE/bug.yml": FORM}, **own)
	res = check_issue(box, repo, body)
	expect(res.code == 0, res)


@case
def check_passes_when_the_owner_has_no_defaults(box):
	repo, body = clone_of(box)
	res = check_issue(box, repo, body)
	expect(res.code == 0, res)


@case
def check_refuses_when_github_cannot_say(box):
	repo, body = clone_of(box, answer={"rc": 1, "err": "HTTP 502"})
	res = check_issue(box, repo, body)
	expect(res.code == 3, res)


@case
def pr_check_reads_any_diff(box):
	repo, _ = clone_of(box)
	box.git(repo, "switch", "-q", "-c", "fix")
	(repo / "caf\u00e9.txt").write_bytes("caf\u00e9 \u201cquoted\u201d \u2192\n".encode())
	box.git(repo, "add", "-A")
	box.git(repo, "commit", "-q", "-m", "fix \N{RIGHTWARDS ARROW} it \u201dx\u201d")
	body = box.root / "pr.md"
	body.write_text("## Summary\n\na \N{RIGHTWARDS ARROW} b\n\n## Evidence\n\nx\n\n## Merge Danger\n\ny\n\n" + LAYOUT, encoding="utf-8")
	res = box.run("preflight.py", "check", repo, "pr", "--body", body, "--title", "t", "--ai-policy", "none", "--base", "main")
	expect(res.code == 0, res)
	res = box.run("rebase-gate.py", "check-rebase", repo, "main", "--allow", "caf\u00e9.txt")
	expect(res.code == 0, res)


@case
def contract_prints_any_text(box):
	repo, _ = clone_of(box, **{"CONTRIBUTING.md": "Use Conventional Commits \N{RIGHTWARDS ARROW} feat, fix \N{ROCKET}\n"})
	res = box.run("preflight.py", "contract", repo, "pr")
	expect(res.code == 0 and "\N{ROCKET}" in res.out, res)


# ---- the delete block in references/method.md


def run_directory(box, name="gh-app-1a2b3c4d"):
	"""A run directory whose clone holds nothing of its own, with a subagent's note beside it."""
	up = box.repo(box.root / "up")
	d = box.tmp / name
	(d / "notes").mkdir(parents=True)
	(d / "notes" / "trace.md").write_text("found it\n", encoding="utf-8")
	box.git(d, "clone", "-q", up.as_uri(), "repo")
	return d


def delete_block(box, d):
	"""Run the block as the skill has it, in PowerShell, with $d set to the folder."""
	text = (SCRIPTS.parent / "references" / "method.md").read_text(encoding="utf-8")
	block = re.search(r"^### Delete the run directory$.*?^```powershell\n(.*?)^```$", text, re.M | re.S)[1]
	script = box.root / "delete.ps1"
	script.write_text(f"$d = '{d}'\n{block}", encoding="utf-8")
	proc = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", str(script)], cwd=box.cwd, env=box.env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=100)
	return Result(proc, [])


@case
def delete_removes_a_run_directory_with_nothing_left_in_it(box):
	d = run_directory(box)
	res = delete_block(box, d)
	expect(not d.exists() and res.out.strip().endswith("False"), res)


@case
def delete_keeps_an_unposted_draft(box):
	d = run_directory(box)
	(d / "issue.md").write_text("never posted\n", encoding="utf-8")
	res = delete_block(box, d)
	expect((d / "issue.md").exists() and "issue.md" in res.all, res)


@case
def delete_keeps_a_draft_when_the_clone_failed(box):
	d = box.tmp / "gh-app-1a2b3c4d"
	d.mkdir()
	(d / "comment.md").write_text("never posted\n", encoding="utf-8")
	res = delete_block(box, d)
	expect((d / "comment.md").exists() and "comment.md" in res.all, res)


@case
def delete_keeps_a_commit_that_was_never_pushed(box):
	d = run_directory(box)
	box.commit(d / "repo", "fix.txt", "work\n")
	res = delete_block(box, d)
	expect((d / "repo" / "fix.txt").exists() and "fix.txt" in res.all, res)


@case
def delete_refuses_a_folder_that_is_no_run_directory(box):
	d = run_directory(box, name="Documents")
	res = delete_block(box, d)
	expect(d.exists() and "refusing" in res.all, res)


@case
def delete_refuses_an_unset_folder(box):
	d = run_directory(box)
	res = delete_block(box, "")
	expect(d.exists() and "refusing" in res.all, res)


# ---- the history of a file in a blobless clone


def blobless(box):
	"""A blobless clone, and its upstream, of a file with 5 versions: 3 under an old name and one from a merged branch."""
	up = box.repo(box.root / "up", **{"old name.txt": "1\n2\n3\n"})
	box.git(up, "config", "uploadpack.allowFilter", "true")
	box.git(up, "config", "uploadpack.allowAnySHA1InWant", "true")
	box.commit(up, "old name.txt", "1\nb\n3\n")
	box.commit(up, "old name.txt", "1\nc\n3\n")
	box.git(up, "mv", "old name.txt", "new.txt")
	box.git(up, "commit", "-q", "-m", "move")
	box.git(up, "switch", "-q", "-c", "side")
	box.commit(up, "new.txt", "1\nc\n3\n4\n")
	box.git(up, "switch", "-q", "main")
	box.commit(up, "new.txt", "0\n1\nc\n3\n")
	box.git(up, "merge", "-q", "--no-edit", "side")
	repo = box.root / "repo"
	box.git(box.root, "clone", "-q", "--filter=blob:none", up.as_uri(), str(repo))
	return repo, up


@case
def history_lets_blame_run_without_the_network(box):
	repo, up = blobless(box)
	truth = box.git(up, "blame", "-C", "new.txt")
	res = box.run("preflight.py", "history", repo, "new.txt")
	expect(res.code == 0 and "fetched" in res.out, res)
	up.rename(box.root / "offline")
	assert box.git(repo, "blame", "-C", "new.txt") == truth


@case
def blame_needs_the_network_without_history(box):
	repo, up = blobless(box)
	up.rename(box.root / "offline")
	res = subprocess.run(["git", "-C", str(repo), "blame", "new.txt"], capture_output=True, text=True, env=box.env)
	assert res.returncode != 0, res


@case
def history_refuses_an_unknown_path(box):
	repo, _ = blobless(box)
	res = box.run("preflight.py", "history", repo, "new.txt", "nowhere.txt")
	expect(res.code == 3 and "nowhere.txt" in res.err, res)


@case
def history_says_when_the_fetch_failed(box):
	repo, up = blobless(box)
	up.rename(box.root / "offline")
	res = box.run("preflight.py", "history", repo, "new.txt")
	expect(res.code == 3 and "cannot fetch" in res.err, res)


@case
def history_fetches_nothing_in_a_full_clone(box):
	repo = box.repo(box.root / "repo")
	res = box.run("preflight.py", "history", repo, "README.md")
	expect(res.code == 0 and "already holds" in res.out, res)


def verdict(tmp, number, item):
	name, fn = item
	root = tmp / f"{number} {name[:30]}"
	root.mkdir()
	try:
		fn(Box(root))
		return ""
	except Exception as e:  # noqa: BLE001 - a case fails on any error
		return f"{type(e).__name__}: {str(e)[:1500]}"


def main():
	sys.stdout.reconfigure(encoding="utf-8")
	tmp = Path(tempfile.mkdtemp(prefix="github-create-")).resolve()
	chosen = [c for c in CASES if "".join(sys.argv[1:2]) in c[0]]
	failed = []
	with ThreadPoolExecutor(max_workers=os.cpu_count()) as pool:
		for (name, _), why in zip(chosen, pool.map(lambda c: verdict(tmp, *c), enumerate(chosen)), strict=True):
			print(f"FAIL {name}: {why}" if why else f"PASS {name}")
			if why:
				failed.append(name)

	def writable(func, name, _):
		os.chmod(name, stat.S_IWRITE)
		func(name)

	print(json.dumps({"passed": len(chosen) - len(failed), "failed": failed}))
	try:
		shutil.rmtree(tmp, onexc=writable)
	except OSError as e:
		print(f"left behind: {tmp} ({e})")
	raise SystemExit(bool(failed) or not chosen)


if __name__ == "__main__":
	if sys.argv[1:2] == ["--drive"]:
		drive(sys.argv[2], sys.argv[3], sys.argv[4:])
	else:
		main()
