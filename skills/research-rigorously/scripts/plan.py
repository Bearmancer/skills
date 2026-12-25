"""The approved plan: what `rr start` accepts and saves."""

from . import chapter, domains
from .workspace import SLUG

MODES = tuple(chapter.LAYOUTS)
KINDS = ("narrative", "explainer")


def _text(value):
	return isinstance(value, str) and bool(value.strip())


def _lines(value):
	return isinstance(value, list) and len(value) == 2 and all(isinstance(n, int) for n in value) and 1 <= value[0] <= value[1]


def problems(plan):
	"""Everything wrong with a plan, in plain words."""
	if not isinstance(plan, dict):
		return ["the plan is a JSON object"]
	out = [f"`{key}` is missing" for key in ("title", "subject", "question") if not _text(plan.get(key))]
	if not isinstance(plan.get("topic"), str) or not SLUG.fullmatch(plan["topic"]):
		out.append("`topic` is a lowercase hyphenated slug")
	mode = plan.get("mode")
	if mode not in MODES:
		out.append(f"`mode` is one of {', '.join(MODES)}")
	if plan.get("rules") not in domains.RULE_SETS:
		out.append(f"`rules` is one of {', '.join(domains.RULE_SETS)}")
	if mode == "recommend" and plan.get("rules") != "music/classical":
		out.append("recommend mode runs under the music/classical rules")
	if "kind" in plan and plan["kind"] not in KINDS:
		out.append(f"`kind` is one of {', '.join(KINDS)}")
	if mode == "verify" and not _text(plan.get("input")):
		out.append("verify mode needs `input`: the video, article or file that was read")
	chapters = plan.get("chapters")
	if not isinstance(chapters, list) or not chapters:
		return [*out, "`chapters` lists at least one chapter"]
	if mode == "recommend" and len(chapters) != 1:
		out.append("recommend mode has one chapter for all picks")
	for n, ch in enumerate(chapters, 1):
		if not isinstance(ch, dict) or not _text(ch.get("title")) or not _text(ch.get("covers")):
			out.append(f"chapter {n} needs `title` and `covers`")
			continue
		if not isinstance(ch.get("terms"), list) or not all(_text(t) for t in ch["terms"]):
			out.append(f"chapter {n} needs `terms`: the list of terms it explains, or []")
		if "lines" in ch and not _lines(ch["lines"]):
			out.append(f"chapter {n}: `lines` is [first, last] of the saved input")
		if mode == "verify" and len(chapters) > 1 and "lines" not in ch:
			out.append(f"chapter {n} needs `lines`: its section of the saved input")
	return out


def uncovered(text, chapters):
	"""The non-blank lines of the input no chapter's section holds."""
	if len(chapters) == 1 and "lines" not in chapters[0]:
		return []
	covered = {n for ch in chapters for n in range(ch["lines"][0], ch["lines"][1] + 1)}
	return [n for n, line in enumerate(text.splitlines(), 1) if line.strip() and n not in covered]
