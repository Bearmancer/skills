"""
purge_branches.py: Autonomous maximal branch purge for user forks.
Deletes remote fork branches whose PRs are merged or closed and which carry 0 unique
commits vs upstream, or which have no PR and 0 unique commits vs upstream.
A merged or closed PR alone never proves a branch divergence-free: squash merges leave
the branch ahead, so every branch is compared before deletion.
Never deletes branches that anyone has an open PR on, default branches, branches with unmerged work,
or branches checked out in a local worktree (bounded scan of cwd and ~/Dev).

Fail-closed: an unknown account, an incomplete PR census, unknown upstream, inconclusive
compare or failed worktree scan (outside --dry-run) aborts or preserves; never guesses.
Exit 0 means that every delete it tried went through.

Compares run as batched GraphQL alias queries (50 branches per query) with a
per-branch REST fallback, so branches that stay cost few calls. A branch about to
go is checked for open PRs and compared once more right before its delete.
"""

import argparse
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ci_checks import current_user, run_cmd  # noqa: E402


def ref_path(name):
	"""Percent-encode a ref name for a REST path, slashes included, as GitHub asks; gh api cuts a raw path at '#' and '?'."""
	return quote(name, safe="")


def get_forks():
	"""Forks of the authenticated user; None when the listing call failed (fail closed)."""
	raw = run_cmd(["gh", "repo", "list", "--fork", "--json", "nameWithOwner,name,parent,defaultBranchRef", "--limit", "1000"])
	if not raw:
		return None
	try:
		return json.loads(raw)
	except Exception:
		return None


def get_all_prs():
	"""Paginated viewer PR census. Returns None when incomplete (fail closed)."""
	query = "query($cursor: String) { viewer { pullRequests(first: 100, after: $cursor, orderBy: {field: CREATED_AT, direction: DESC}) { pageInfo { hasNextPage endCursor } nodes { headRefName state headRepository { nameWithOwner } repository { nameWithOwner } } } } }"
	nodes = []
	cursor = None
	for _ in range(50):  # hard cap: 5000 PRs; beyond that, refuse to guess
		cmd = ["gh", "api", "graphql", "-f", f"query={query}"]
		if cursor:
			cmd += ["-f", f"cursor={cursor}"]
		raw = run_cmd(cmd)
		if not raw:
			return None
		try:
			data = json.loads(raw)
		except Exception:
			return None
		pr = data.get("data", {}).get("viewer", {}).get("pullRequests", {})
		nodes.extend(pr.get("nodes", []))
		page_info = pr.get("pageInfo", {})
		if not page_info.get("hasNextPage"):
			return nodes
		cursor = page_info.get("endCursor")
		if not cursor:
			return None
	return None


def repo_of(url):
	"""owner/repo from a remote URL, whatever its host: an SSH alias or ssh.github.com still names the fork."""
	m = re.search(r"[:/]([^/:\s]+/[^/\s]+?)(?:\.git)?/?$", url)
	return m.group(1).lower() if m else None


def held_branch(worktree):
	"""The branch a detached worktree is in the middle of rebasing or bisecting, "" for none, None when git failed."""
	for state in ("rebase-merge/head-name", "rebase-apply/head-name", "BISECT_START"):
		path = run_cmd(["git", "-C", worktree, "rev-parse", "--path-format=absolute", "--git-path", state])
		if not path:
			return None
		if Path(path).is_file():
			return Path(path).read_text(encoding="utf-8").strip().removeprefix("refs/heads/")
	return ""


def get_worktree_branches():
	"""(fork_full, branch) pairs checked out in local worktrees.

	Bounded scan: the repo around cwd, cwd and ~/Dev, the last two with their immediate subdirectories. Linked
	worktrees are covered by `git worktree list` on their parent repo. A branch counts under its local name and under the
	name it tracks on the remote.
	Returns (pairs, scan_ok); scan_ok False means a git probe failed.
	"""
	pairs = set()
	scan_ok = True
	cwd = Path.cwd()
	candidates = [p for p in (cwd, *cwd.parents) if (p / ".git").exists()][:1]
	for root in (cwd, Path.home() / "Dev"):
		if root.is_dir():
			candidates += [p for p in (root, *root.iterdir()) if (p / ".git").exists()]
	for c in dict.fromkeys(candidates):
		remotes = run_cmd(["git", "-C", str(c), "remote", "-v"])
		if remotes == "":
			continue
		wt = run_cmd(["git", "-C", str(c), "worktree", "list", "--porcelain"])
		tracked = run_cmd(["git", "-C", str(c), "for-each-ref", "--format=%(refname) %(upstream:remoteref) %(push:remoteref)", "refs/heads"])
		if remotes is None or wt is None or tracked is None:
			print(f"WARNING: git could not read {c}", file=sys.stderr)
			scan_ok = False
			continue
		repos = {repo_of(line.split()[1]) for line in remotes.splitlines() if len(line.split()) > 1} - {None}
		names = {line.split()[0]: line.split() for line in tracked.splitlines() if line}
		worktree = None
		for line in wt.splitlines():
			if line.startswith("worktree "):
				worktree = line.removeprefix("worktree ")
			branch = line.removeprefix("branch refs/heads/") if line.startswith("branch refs/heads/") else held_branch(worktree) if line == "detached" else ""
			if branch is None and Path(worktree).exists():
				print(f"WARNING: git could not read {worktree}", file=sys.stderr)
				scan_ok = False
			if branch:
				refs = names.get(f"refs/heads/{branch}", []) + [branch]
				pairs |= {(repo, ref.removeprefix("refs/heads/")) for repo in repos for ref in refs}
	return pairs, scan_ok


def open_pr_count(upstream_full, fork_full, branch):
	"""Open PRs by anyone that use the branch, as head upstream or in the fork, or as base in the fork; None when unknown."""
	owner = fork_full.split("/")[0]
	total = 0
	for repo, key, value in ((upstream_full, "head", f"{owner}:{branch}"), (fork_full, "head", f"{owner}:{branch}"), (fork_full, "base", branch)):
		count = run_cmd(["gh", "api", "-X", "GET", f"repos/{repo}/pulls", "-f", "state=open", "-f", f"{key}={value}", "--jq", "length"])
		if count is None or not count.isdigit():
			return None
		total += int(count)
	return total


def graphql_compare_batch(upstream_full, upstream_default, head_owner, branches):
	"""branch -> (status, ahead_by) or None when inconclusive.

	One GraphQL query per 50 branches: repository(upstream).ref(default)
	.compare(headRef: "forkOwner:branch"). Cross-repo headRef is supported.
	A failed query marks its whole chunk None so the caller falls back to
	per-branch REST compares (fail closed).
	"""
	owner, name = upstream_full.split("/", 1)
	esc_default = upstream_default.replace("\\", "\\\\").replace('"', '\\"')
	out = {}
	for i in range(0, len(branches), 50):
		chunk = branches[i : i + 50]
		fields = []
		for j, b in enumerate(chunk):
			esc = b.replace("\\", "\\\\").replace('"', '\\"')
			fields.append(f'c{j}: ref(qualifiedName: "refs/heads/{esc_default}") {{ compare(headRef: "{head_owner}:{esc}") {{ status aheadBy }} }}')
		query = f'query {{ repository(owner: "{owner}", name: "{name}") {{ ' + " ".join(fields) + " } }"
		raw = run_cmd(["gh", "api", "graphql", "-f", f"query={query}"])
		repo_node = None
		if raw:
			try:
				repo_node = json.loads(raw).get("data", {}).get("repository")
			except Exception:
				repo_node = None
		for j, b in enumerate(chunk):
			cmp_node = None
			if isinstance(repo_node, dict):
				alias = repo_node.get(f"c{j}")
				if isinstance(alias, dict):
					cmp_node = alias.get("compare")
			if isinstance(cmp_node, dict) and cmp_node.get("aheadBy") is not None:
				status = str(cmp_node.get("status") or "").lower()
				out[b] = (status, cmp_node["aheadBy"])
			else:
				out[b] = None
	return out


def rest_compare(upstream_full, upstream_default, head_owner, branch):
	"""(status, ahead_by) or None when inconclusive (fail closed)."""
	cmp_raw = run_cmd(["gh", "api", f"repos/{upstream_full}/compare/{ref_path(upstream_default)}...{head_owner}:{ref_path(branch)}", "--jq", "{status: .status, ahead_by: .ahead_by}"])
	if not cmp_raw:
		return None
	try:
		cmp_data = json.loads(cmp_raw)
	except Exception:
		return None
	if cmp_data.get("ahead_by") is None:
		return None
	return (cmp_data.get("status"), cmp_data["ahead_by"])


def main():
	parser = argparse.ArgumentParser(description="Purge merged/closed/stale branches across all user forks without prompts.")
	parser.add_argument("--dry-run", action="store_true", help="Report candidates without deleting")
	parser.add_argument("--verbose", action="store_true", help="Print detailed evaluation per branch")
	parser.add_argument(
		"--fork",
		action="append",
		help="Restrict the audit to these forks (owner/repo, repeatable)",
	)
	args = parser.parse_args()
	sys.stdout.reconfigure(encoding="utf-8")

	user = current_user()
	forks = get_forks()
	if forks is None:
		print(
			"ERROR: fork listing failed; refusing to report a clean purge (fail closed).",
			file=sys.stderr,
		)
		sys.exit(2)
	if args.fork:
		wanted = {f.lower() for f in args.fork}
		forks = [f for f in forks if f["nameWithOwner"].lower() in wanted]
		if unknown := wanted - {f["nameWithOwner"].lower() for f in forks}:
			print(f"ERROR: not a fork of this account: {', '.join(sorted(unknown))}", file=sys.stderr)
			sys.exit(2)

	prs = get_all_prs()
	if prs is None:
		print("ERROR: PR census incomplete or failed; refusing to purge (fail closed).")
		sys.exit(2)

	worktree_pairs, worktree_scan_ok = get_worktree_branches()
	if not worktree_scan_ok and not args.dry_run:
		print("ERROR: local worktree scan failed; refusing to purge (fail closed).")
		sys.exit(2)

	# Index PRs by (head repository, head ref). A bare ref is not enough:
	# the same branch name can exist in many forks with different PR states.
	pr_states = {}
	unknown_head_refs = set()

	for p in prs:
		ref = p.get("headRefName")
		state = str(p.get("state") or "").upper()
		if not ref or not state:
			continue
		head = p.get("headRepository") or {}
		head_repo = head.get("nameWithOwner") if isinstance(head, dict) else None
		if head_repo:
			pr_states.setdefault((head_repo, ref), set()).add(state)
		else:
			# The fork may be deleted or inaccessible. Never use this PR as
			# proof that an arbitrary fork branch is safe to delete.
			unknown_head_refs.add(ref)

	purged = []
	failed = []
	preserved = []
	upstream_defaults = {}

	print(f"Auditing {len(forks)} forks for @{user} ({len(prs)} PRs censused)...")

	for f in forks:
		fork_full = f["nameWithOwner"]
		# gh repo list returns parent as {id, name, owner{login}} only:
		# nameWithOwner and defaultBranchRef are NOT populated on parent.
		parent = f.get("parent") or {}
		parent_owner = (parent.get("owner") or {}).get("login")
		parent_name = parent.get("name")
		upstream_full = f"{parent_owner}/{parent_name}" if parent_owner and parent_name else None
		upstream_default = None
		if upstream_full:
			if upstream_full not in upstream_defaults:
				upstream_defaults[upstream_full] = run_cmd(["gh", "api", f"repos/{upstream_full}", "--jq", ".default_branch"])
			upstream_default = upstream_defaults[upstream_full]
		fork_default = (f.get("defaultBranchRef") or {}).get("name", "main")

		# Get remote branches on fork (paginated: forks can carry thousands).
		raw_branches = run_cmd(["gh", "api", f"repos/{fork_full}/branches", "--paginate", "--jq", ".[].name"])
		if not raw_branches:
			print(
				f"ERROR: branch listing failed for {fork_full}; refusing to report a clean purge (fail closed).",
				file=sys.stderr,
			)
			sys.exit(2)
		branch_names = raw_branches.splitlines()
		head_owner = fork_full.split("/")[0]

		# First pass: invariable safety checks; collect branches needing compare.
		def preserve(b, reason):
			preserved.append({"fork": fork_full, "branch": b, "reason": reason})

		pending = []
		for b in branch_names:
			if b in [fork_default, upstream_default, "main", "master", "dev"]:
				preserve(b, "Default base branch")
				continue

			states = pr_states.get((fork_full, b), set())
			if "OPEN" in states:
				preserve(b, "Active OPEN pull request")
				continue

			if (fork_full.lower(), b) in worktree_pairs:
				preserve(b, "Checked out in a local worktree")
				continue

			if b in unknown_head_refs:
				preserve(b, "PR head repository unknown; fail closed")
				continue

			if not upstream_full or not upstream_default:
				preserve(b, "Upstream unknown; cannot compare")
				continue

			pending.append((b, states))

		if not pending:
			continue

		# Batched compares, REST fallback for anything inconclusive.
		batch = graphql_compare_batch(upstream_full, upstream_default, head_owner, [b for b, _ in pending])

		for b, states in pending:
			result = batch.get(b)
			if result is None:
				result = rest_compare(upstream_full, upstream_default, head_owner, b)
			if result is None:
				preserve(b, "Comparison check inconclusive")
				continue
			status, ahead = result

			# Always compare against upstream before deleting. A merged or
			# closed PR does not prove that the branch has no extra commits
			# (squash merges leave the branch ahead of the default branch).
			if ahead > 0:
				preserve(b, f"Unmerged work (ahead by {ahead})")
				continue

			open_prs = open_pr_count(upstream_full, fork_full, b)
			if open_prs is None:
				preserve(b, "Open PR check inconclusive")
				continue
			if open_prs:
				preserve(b, "Open pull request by someone")
				continue

			# Time has passed since the batch: a push in between must not go with the branch.
			if not args.dry_run:
				now = rest_compare(upstream_full, upstream_default, head_owner, b)
				if now is None or now[1] > 0:
					preserve(b, "New commits since the first compare" if now else "Comparison check inconclusive")
					continue

			if "MERGED" in states:
				delete_reason = "PR was MERGED upstream"
			elif "CLOSED" in states:
				delete_reason = "PR was CLOSED"
			else:
				delete_reason = f"0 unmerged commits vs upstream ({status})"

			if not args.dry_run:
				if run_cmd(["gh", "api", "-X", "DELETE", f"repos/{fork_full}/git/refs/heads/{ref_path(b)}"], show_error=True) is not None:
					purged.append({"fork": fork_full, "branch": b, "reason": delete_reason})
					print(f"  [PURGED] {fork_full}:{b} ({delete_reason})")
				else:
					failed.append(f"{fork_full}:{b}")
					print(f"  [FAILED] Could not delete {fork_full}:{b}")
			else:
				purged.append({"fork": fork_full, "branch": b, "reason": f"[DRY-RUN] {delete_reason}"})
				print(f"  [CANDIDATE] {fork_full}:{b} ({delete_reason})")

	print("\n=== PURGE REPORT ===")
	print(f"Branches purged: {len(purged)}")
	print(f"Branches preserved: {len(preserved)}")
	if failed:
		print(f"Deletes that failed: {len(failed)}")
	if not worktree_scan_ok:
		print("WARNING: local worktree scan incomplete; candidates need a manual B4 check.")
	if unsure := sum(any(word in p["reason"] for word in ("inconclusive", "unknown")) for p in preserved):
		print(f"WARNING: {unsure} branches kept only because a check could not answer; --verbose names them.")
	if args.verbose:
		for p in preserved:
			print(f"  - Preserved: {p['fork']}:{p['branch']} ({p['reason']})")
	sys.exit(1 if failed else 0)


if __name__ == "__main__":
	main()
