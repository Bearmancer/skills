"""Append one attempt record to attempts.jsonl (ADR 0015). Agents call this once per attempt, any route.

Record: claim, round, query_variant, url, surface, paradigm, ladder, route, status, error_class, reason (HTTP status or why; set on every failed attempt), content_hash, at.
Surface, route and ladder are validated against the registry, so a typo or an unwired surface fails loudly.
"""

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from . import registry

QUERY_VARIANTS = ("supporting", "opposing", "primary", "other-language", "fetch")
ATTEMPT_STATUSES = ("ok", "error", "blocked", "empty")


class AttemptError(ValueError):
	pass


# Logged rows that are not a real try: a skipped surface costs the page nothing.
SKIP_REASONS = ("surface unavailable, skipped",)
# A fully rate-limited verify wave ends its claims with this reason (phases/verify.py).
RATE_LIMITED_PREFIX = "rate limited across all wave retries"
# The attempt reason of a read a missing program stopped; the program's name follows (fetch.MissingCommand).
MISSING_PREFIX = "command not found: "
# The same for a video yt-dlp could not give; yt-dlp's reason follows (fetch.VideoFailed).
VIDEO_PREFIX = "yt-dlp failed: "
# The same when yt-dlp got the audio and the media ask could not read it.
AUDIO_PREFIX = "video audio not read: "
UNREAD_PREFIXES = (MISSING_PREFIX, VIDEO_PREFIX, AUDIO_PREFIX)
RATE_LIMITED_REASON = f"{RATE_LIMITED_PREFIX}; discovery surfaces unavailable"


def unavailable(attempts, claims, failed_tasks=None, sources=()):
	"""The run's unavailable list: surfaces with an unavailable attempt row, sources a missing program or a failed video read left unread, claims a fully rate-limited wave ended, and wave tasks that failed."""
	from .workspace import normalize_url  # workspace imports this module

	# A saved copy or the agent's read can still serve the source: its status says so, since a saved copy logs no row.
	read = {normalize_url(s["url"]) for s in sources if s["status"] == "read"}
	surfaces, unread = set(), set()
	for a in attempts:
		if str(a.get("reason") or "").startswith(UNREAD_PREFIXES):
			if normalize_url(a["url"]) not in read:
				unread.add(f"{a['url']} ({a['reason']})")
		elif a.get("error_class") == registry.UNAVAILABLE:
			surfaces.add(a["surface"])
	ended = {c["id"] for c in claims if str(c.get("unchecked_reason") or "").startswith(RATE_LIMITED_PREFIX)}
	failed = {f"{task} ({error})" for task, error in (failed_tasks or {}).items()}
	return sorted(surfaces | unread | ended | failed)


def url_failures(attempts, url):
	"""Failed fetch tries for `url` on any surface since its last success (ADR 0052)."""
	n = 0
	for a in attempts:
		if a.get("claim") != "fetch" or a.get("url") != url:
			continue
		if a["status"] == "ok":
			n = 0
		elif a.get("reason") not in SKIP_REASONS and a.get("error_class") != "unavailable":
			n += 1
	return n


def failed_tries(attempts, url, last_surface):
	n = 0
	for a in attempts:
		if a.get("claim") != "fetch" or a.get("url") != url:
			continue
		if a["status"] == "ok":
			n = 0
		elif a["surface"] == last_surface:
			n += 1
	return n


def build_record(
	reg,
	*,
	claim,
	round_no,
	surface,
	route,
	url,
	status,
	query_variant="supporting",
	error_class=None,
	content=None,
	reason=None,
	now=None,
):
	surf = registry.surfaces(reg).get(surface)
	if surf is None:
		raise AttemptError(f"unknown surface {surface}")
	if not surf.wired:
		raise AttemptError(f"surface {surface} is not wired")
	if route not in surf.routes:
		raise AttemptError(f"{surface} has no {route} route (has {sorted(surf.routes)})")
	if status not in ATTEMPT_STATUSES:
		raise AttemptError(f"status must be one of {ATTEMPT_STATUSES}")
	if query_variant not in QUERY_VARIANTS:
		raise AttemptError(f"query_variant must be one of {QUERY_VARIANTS}")
	if not 1 <= round_no <= reg["max_rounds"]:
		raise AttemptError(f"round must be 1..{reg['max_rounds']}")
	if error_class is not None and error_class not in (
		*registry.ERROR_CLASSES,
		registry.UNAVAILABLE,
		"unknown",
	):
		raise AttemptError(f"unknown error_class {error_class}")
	if status == "ok" and error_class:
		raise AttemptError("ok attempt cannot carry an error_class")
	stamp = (now or datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%SZ")
	return {
		"claim": claim,
		"round": round_no,
		"query_variant": query_variant,
		"url": url,
		"surface": surface,
		"paradigm": surf.paradigm,
		"ladder": surf.ladder,
		"route": route,
		"status": status,
		"error_class": error_class,
		"reason": None if status == "ok" else reason or error_class or status,
		"content_hash": hashlib.sha256(content).hexdigest()[:16] if content is not None else None,
		"at": stamp,
	}


def append(path, record):
	path.parent.mkdir(parents=True, exist_ok=True)
	with path.open("a", encoding="utf-8") as fh:
		fh.write(json.dumps(record, ensure_ascii=True, sort_keys=True) + "\n")


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__)
	ap.add_argument("--file", type=Path, required=True, help="attempts.jsonl")
	ap.add_argument("--claim", required=True)
	ap.add_argument("--round", type=int, required=True, dest="round_no", metavar="ROUND")
	ap.add_argument("--surface", required=True, help="<server>.<capability>")
	ap.add_argument("--route", required=True, choices=registry.ROUTE_KINDS)
	ap.add_argument("--url", default="")
	ap.add_argument("--status", required=True, choices=ATTEMPT_STATUSES)
	ap.add_argument("--query-variant", default="supporting", choices=QUERY_VARIANTS)
	ap.add_argument("--error-class", default=None)
	ap.add_argument("--reason", default=None, help="HTTP status or reason for a failed attempt")
	ap.add_argument("--content-file", type=Path, default=None, dest="content", metavar="CONTENT_FILE")
	args = vars(ap.parse_args(argv))
	file, content = args.pop("file"), args.pop("content")
	args["content"] = content.read_bytes() if content else None
	try:
		rec = build_record(registry.load(), **args)
	except AttemptError as err:
		print(json.dumps({"error": str(err)}), file=sys.stderr)
		return 1
	append(file, rec)
	print(json.dumps(rec, sort_keys=True))
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
