"""
ci_status.py: the state of every current check on a pull request, commit statuses included.
"""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ci_checks import bucket, check_state, current_checks, run_cmd  # noqa: E402


def main():
	parser = argparse.ArgumentParser(description="Inspect CI checks for a GitHub PR.")
	parser.add_argument("repo", help="Target upstream repository (e.g. vercel-labs/skills)")
	parser.add_argument("pr", type=int, help="PR number")
	parser.add_argument("--json", action="store_true", help="Emit raw JSON")
	args = parser.parse_args()
	sys.stdout.reconfigure(encoding="utf-8")

	raw = run_cmd(["gh", "pr", "view", str(args.pr), "--repo", args.repo, "--json", "statusCheckRollup,mergeable,headRefOid,title"])
	if not raw:
		print(f"Failed to fetch CI checks for {args.repo}#{args.pr}")
		sys.exit(1)

	data = json.loads(raw)
	rollup = current_checks(args.repo, args.pr, data.get("statusCheckRollup") or [])
	mergeable = data.get("mergeable", "UNKNOWN")
	head_sha = (data.get("headRefOid") or "unknown")[:10]

	passed = []
	failed = []
	in_progress = []
	queued = []

	for check in rollup:
		state = check_state(check)
		entry = {
			"name": check.get("name") or check.get("context", "unnamed"),
			"state": state,
			"url": check.get("detailsUrl") or check.get("targetUrl", ""),
		}
		kind = bucket(check)
		if kind in ("fail", "cancel"):
			failed.append(entry)
		elif kind in ("pass", "skipping"):
			passed.append(entry)
		elif state == "IN_PROGRESS":
			in_progress.append(entry)
		else:
			queued.append(entry)

	report = {
		"repo": args.repo,
		"pr": args.pr,
		"title": data.get("title"),
		"head_sha": head_sha,
		"mergeable": mergeable,
		"total": len(rollup),
		"passed_count": len(passed),
		"failed_count": len(failed),
		"in_progress_count": len(in_progress),
		"queued_count": len(queued),
		"failures": failed,
		"in_progress": in_progress,
		"queued": queued,
	}

	if args.json:
		print(json.dumps(report, indent=2))
		return

	print(f"# CI Status for {args.repo}#{args.pr} ({data.get('title')})")
	print(f"HEAD: {head_sha} | Mergeable: `{mergeable}`")
	print(f"Checks: {len(passed)}/{len(rollup)} passed ({len(failed)} failed, {len(in_progress)} in-progress, {len(queued)} queued)\n")

	if failed:
		print("## Failed Checks")
		for f in failed:
			print(f"- **{f['name']}** [{f['state']}]: {f['url']}")
		print("")

	if in_progress or queued:
		print("## Pending Checks")
		for p in in_progress:
			print(f"- [IN_PROGRESS] {p['name']}: {p['url']}")
		for q in queued:
			print(f"- [{q['state']}] {q['name']}: {q['url']}")
		print("")

	if not rollup:
		print("No checks reported on this commit. That is not a pass.")
	elif not failed and not in_progress and not queued:
		print("All CI checks are GREEN!")


if __name__ == "__main__":
	main()
