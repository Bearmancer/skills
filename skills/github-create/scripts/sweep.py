"""
sweep.py: Bundled census engine for the github-create skill (housekeeping mode).
Autonomous account-wide discovery, third-party triage, and branch status checks.
A check counts as passed only when it passed, was skipped or is neutral; commit statuses count too.
Census limits are 1000 (the GitHub search API ceiling); hitting a limit emits a
truncation warning so an incomplete census is never mistaken for a complete one.
Any census call that fails also exits non-zero, so a partial report cannot pass as a
clean run.
"""

import argparse
import json
from pathlib import Path
import sys
from collections import defaultdict

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ci_checks import bucket, current_checks, current_user, run_cmd  # noqa: E402

CENSUS_LIMIT = 1000


def is_personal_repo(name_with_owner, current_user, forks_set):
	owner = name_with_owner.split("/")[0]
	return owner.lower() == current_user.lower() and name_with_owner.lower() not in forks_set


# The fields of `gh pr view --json mergeable,reviewDecision,headRefName,statusCheckRollup`, for many PRs in one request.
PR_FIELDS = """mergeable reviewDecision headRefName commits(last: 1) { nodes { commit { statusCheckRollup { contexts(first: 100) {
	pageInfo { hasNextPage }
	nodes { ... on CheckRun { name status conclusion checkSuite { workflowRun { workflow { name } } } } ... on StatusContext { context state } }
} } } } }"""
TOGETHER = 25


def from_graph(pr):
	"""One PR of the batch in the shape `gh pr view` prints, or None when it has more checks than one page holds."""
	commit = pr["commits"]["nodes"][0]["commit"]
	contexts = (commit.get("statusCheckRollup") or {}).get("contexts") or {"pageInfo": {"hasNextPage": False}, "nodes": []}
	if contexts["pageInfo"]["hasNextPage"]:
		return None
	rollup = []
	for check in contexts["nodes"]:
		check = dict(check)
		run = (check.pop("checkSuite", None) or {}).get("workflowRun") or {}
		if "context" not in check:
			check["workflowName"] = (run.get("workflow") or {}).get("name", "")
		rollup.append(check)
	return {"mergeable": pr["mergeable"], "reviewDecision": pr["reviewDecision"] or "", "headRefName": pr["headRefName"], "statusCheckRollup": rollup}


def read_together(prs):
	"""(repo, number) -> details, for every PR that a batch answered. Whatever is missing here is read alone."""
	found = {}
	for start in range(0, len(prs), TOGETHER):
		batch = prs[start : start + TOGETHER]
		parts = []
		for i, (repo, num) in enumerate(batch):
			owner, name = repo.split("/")
			parts.append(f'p{i}: repository(owner: "{owner}", name: "{name}") {{ pullRequest(number: {num}) {{ {PR_FIELDS} }} }}')
		# One unreadable PR makes `gh` exit 1, yet the answer still holds all the others.
		raw = run_cmd(["gh", "api", "graphql", "-f", "query={ " + " ".join(parts) + " }"], partial=True)
		try:
			answer = json.loads(raw or "")
			data = answer.get("data") or {}
			# A field that could not be read is null in the data and named here: that PR is read alone, never as "no checks".
			broken = {error["path"][0] for error in answer.get("errors") or []}
		except (ValueError, AttributeError, KeyError, IndexError, TypeError):
			continue
		for i, pr in enumerate(batch):
			if f"p{i}" in broken:
				continue
			try:
				found[pr] = from_graph(data[f"p{i}"]["pullRequest"])
			except (KeyError, IndexError, TypeError):
				pass
	return found


def read_alone(repo, num):
	try:
		return json.loads(run_cmd(["gh", "pr", "view", str(num), "--repo", repo, "--json", "mergeable,reviewDecision,statusCheckRollup,headRefName"]) or "")
	except ValueError:
		return None


def sweep_prs(current_user, forks_set, warnings, failures, fetch_details=True):
	raw = run_cmd(["gh", "search", "prs", "--author", "@me", "--limit", str(CENSUS_LIMIT), "--json", "repository,number,title,state,url,createdAt,updatedAt,closedAt"])
	if not raw:
		warnings.append("PR census failed (gh search prs returned nothing).")
		failures.append("PR census")
		return []
	try:
		items = json.loads(raw)
	except Exception:
		warnings.append("PR census unparseable; treat as incomplete.")
		failures.append("PR census")
		return []
	if len(items) >= CENSUS_LIMIT:
		warnings.append(f"PR census hit the {CENSUS_LIMIT}-result search ceiling; older PRs are missing.")

	third_party = [i for i in items if not is_personal_repo(i["repository"]["nameWithOwner"], current_user, forks_set)]

	if not fetch_details:
		return third_party

	still_open = [item for item in third_party if item.get("state", "").lower() == "open"]
	details = read_together([(item["repository"]["nameWithOwner"], item["number"]) for item in still_open])
	for item in still_open:
		repo = item["repository"]["nameWithOwner"]
		num = item["number"]
		d = details.get((repo, num)) or read_alone(repo, num)
		if d is None:
			warnings.append(f"Could not read {repo}#{num}; its checks, reviews and mergeability are unknown.")
			failures.append(f"{repo}#{num}")
			continue
		item["mergeable"] = d.get("mergeable")
		item["reviewDecision"] = d.get("reviewDecision")
		item["headRefName"] = d.get("headRefName")
		rollup = current_checks(repo, num, d.get("statusCheckRollup") or [])
		failed = [c.get("name") or c.get("context") for c in rollup if bucket(c) in ("fail", "cancel")]
		item["ci_total"] = len(rollup)
		item["ci_failures"] = len(failed)
		item["ci_in_progress"] = sum(bucket(c) == "pending" for c in rollup)
		item["failure_names"] = failed
	return third_party


def sweep_issues(current_user, forks_set, warnings, failures):
	raw = run_cmd(["gh", "search", "issues", "--author", "@me", "--limit", str(CENSUS_LIMIT), "--json", "repository,number,title,state,url,createdAt,updatedAt,closedAt"])
	if not raw:
		warnings.append("Issue census failed (gh search issues returned nothing).")
		failures.append("issue census")
		return []
	try:
		items = json.loads(raw)
	except Exception:
		warnings.append("Issue census unparseable; treat as incomplete.")
		failures.append("issue census")
		return []
	if len(items) >= CENSUS_LIMIT:
		warnings.append(f"Issue census hit the {CENSUS_LIMIT}-result search ceiling; older issues are missing.")

	return [i for i in items if not is_personal_repo(i["repository"]["nameWithOwner"], current_user, forks_set)]


def sweep_forks(warnings, failures):
	raw = run_cmd(["gh", "repo", "list", "--fork", "--json", "nameWithOwner,name,parent,defaultBranchRef", "--limit", str(CENSUS_LIMIT)])
	if not raw:
		warnings.append("Fork census failed (gh repo list returned nothing).")
		failures.append("fork census")
		return []
	try:
		forks = json.loads(raw)
	except Exception:
		warnings.append("Fork census unparseable; treat as incomplete.")
		failures.append("fork census")
		return []
	if len(forks) >= CENSUS_LIMIT:
		warnings.append(f"Fork census hit the {CENSUS_LIMIT}-repo ceiling; forks are missing.")
	return forks


def main():
	parser = argparse.ArgumentParser(description="Account-wide GitHub sweep for third-party PRs, issues, and fork branches.")
	parser.add_argument("--json", action="store_true", help="Output raw JSON")
	parser.add_argument("--open-only", action="store_true", help="Only include open items")
	parser.add_argument("--prs-only", action="store_true", help="Sweep PRs only")
	parser.add_argument("--issues-only", action="store_true", help="Sweep issues only")
	parser.add_argument("--forks-only", action="store_true", help="Sweep forks only")
	parser.add_argument("--out", type=str, help="Save report to specified file path")
	args = parser.parse_args()

	sys.stdout.reconfigure(encoding="utf-8")
	user = current_user()
	warnings = []
	failures = []
	forks = sweep_forks(warnings, failures)
	forks_set = {f["nameWithOwner"].lower() for f in forks}

	report = {"user": user, "forks": forks}

	if not args.issues_only and not args.forks_only:
		report["prs"] = sweep_prs(user, forks_set, warnings, failures)
	if not args.prs_only and not args.forks_only:
		report["issues"] = sweep_issues(user, forks_set, warnings, failures)

	if args.open_only:
		for kind in ("prs", "issues"):
			if kind in report:
				report[kind] = [i for i in report[kind] if i.get("state", "").lower() == "open"]

	summary = {}
	if "prs" in report:
		states = [p.get("state", "").lower() for p in report["prs"]]
		summary["prs"] = {
			"total": len(states),
			"open": states.count("open"),
			"merged": states.count("merged"),
			"closed": states.count("closed"),
		}
	if "issues" in report:
		states = [i.get("state", "").lower() for i in report["issues"]]
		summary["issues"] = {
			"total": len(states),
			"open": states.count("open"),
			"closed": states.count("closed"),
		}
	summary["forks"] = len(forks)
	report["summary"] = summary
	report["warnings"] = warnings

	if args.json:
		output_str = json.dumps(report, indent=2)
		if args.out:
			Path(args.out).write_text(output_str, encoding="utf-8")
		else:
			print(output_str)
		sys.exit(1 if failures else 0)

	lines = []
	lines.append(f"# Third-Party GitHub Sweep Report (@{user})\n")
	for w in warnings:
		lines.append(f"**WARNING:** {w}")
	if warnings:
		lines.append("")
	if "prs" in summary:
		p = summary["prs"]
		lines.append(f"**Pull Requests:** {p['total']} total ({p['open']} Open, {p['merged']} Merged, {p['closed']} Closed)")
	if "issues" in summary:
		i = summary["issues"]
		lines.append(f"**Issues:** {i['total']} total ({i['open']} Open, {i['closed']} Closed)")
	lines.append(f"**Tracked Forks:** {summary['forks']}")
	lines.append("")

	if "prs" in report:
		open_prs = [p for p in report["prs"] if p.get("state", "").lower() == "open"]
		lines.append("## Open Pull Requests")
		if not open_prs:
			lines.append("No open third-party pull requests.\n")
		else:
			for pr in open_prs:
				repo = pr["repository"]["nameWithOwner"]
				num = pr["number"]
				title = pr["title"]
				mergeable = pr.get("mergeable", "UNKNOWN")
				rev = pr.get("reviewDecision") or "NONE"
				ci_tot = pr.get("ci_total", 0)
				ci_fail = pr.get("ci_failures", 0)
				ci_run = pr.get("ci_in_progress", 0)

				ci_str = f"CI: {ci_tot - ci_fail - ci_run}/{ci_tot} passed" if "ci_total" in pr else "CI: unknown, this PR could not be read"
				if ci_fail > 0:
					ci_str += f" ({ci_fail} failed: {', '.join(pr.get('failure_names', []))})"
				if ci_run > 0:
					ci_str += f" ({ci_run} queued/running)"

				lines.append(f"- **[{repo}#{num}]** {title}")
				lines.append(f"  - Mergeable: `{mergeable}` | Review: `{rev}` | {ci_str}")
				lines.append(f"  - URL: {pr['url']}")
			lines.append("")

	if "issues" in report:
		open_issues = [i for i in report["issues"] if i.get("state", "").lower() == "open"]
		lines.append("## Open Issues by Repository")
		by_repo = defaultdict(list)
		for iss in open_issues:
			by_repo[iss["repository"]["nameWithOwner"]].append(iss)

		for r, r_issues in sorted(by_repo.items()):
			lines.append(f"### {r} ({len(r_issues)} open)")
			for iss in r_issues:
				lines.append(f"- **#{iss['number']}**: {iss['title']} ([Link]({iss['url']}))")
			lines.append("")

	out_text = "\n".join(lines)
	if args.out:
		Path(args.out).write_text(out_text, encoding="utf-8")
		print(f"Report written to {args.out}")
	else:
		print(out_text)
	sys.exit(1 if failures else 0)


if __name__ == "__main__":
	main()
