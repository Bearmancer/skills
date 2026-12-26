"""Each helper's brief: its standing instructions from references/roles.md, then the job."""

import json
import re
from functools import lru_cache
from pathlib import Path

from . import domains, gate

REFERENCES = Path(__file__).resolve().parent.parent / "references"
PASSAGE_WORDS = 50


@lru_cache(maxsize=1)
def sections():
	text = (REFERENCES / "roles.md").read_text(encoding="utf-8")
	parts = re.split(r"^## (.+)$", text, flags=re.MULTILINE)
	return {name.strip(): body.strip() for name, body in zip(parts[1::2], parts[2::2])}


def passage(text, quote):
	"""The quote with the words around it."""
	found = gate.find_words(text, quote)
	if not found:
		return ""
	words = text.split()
	return " ".join(words[max(0, found[0] - PASSAGE_WORDS) : found[1] + PASSAGE_WORDS])


def role_of(step):
	"""The helper a step's brief goes to."""
	return {"research": "researcher", "write": "second-looker", "repair": "second-looker"}.get(step, "checker")


def _sections_of(mode, step):
	"""The roles.md sections of a step's brief: what every helper of its role is held to, then the step's."""
	if role_of(step) == "checker":
		return ["Every helper", "Source kinds", "Checker"]
	verify = mode == "verify"
	shared = ["Every helper", "Looking things up", "Source kinds", "Facts and quotes"]
	if step == "research":
		return [*shared, "Fact-check researcher" if verify else "Researcher"]
	writer = ["Items", "Fact-check writer" if verify else "Writer"]
	return [*shared, *writer, *(["Repair"] if step == "repair" else [])]


def _extras(plan, role):
	"""The rule files a role's brief carries."""
	mode, out = plan["mode"], []
	if role == "checker":
		return out
	out.append(domains.rules_block(plan["rules"]))
	if mode == "rules":
		out.append("## Rules mode\n\n" + sections()["Rules mode"])
	if mode == "recommend":
		out.append((domains.DOMAINS_DIR / "music" / "classical" / "recommend.md").read_text(encoding="utf-8").strip())
	if role == "second-looker":
		if mode != "verify":
			out.append((REFERENCES / "layouts.md").read_text(encoding="utf-8").strip())
		out.append("## Reader profile\n\n" + sections()["Reader profile"])
	return out


def build(plan, step, job, reply_path):
	"""`job`: what is to be done, as data."""
	role = role_of(step)
	parts = [f"# {role.capitalize()} brief", *(f"## {name}\n\n{sections()[name]}" for name in _sections_of(plan["mode"], step))]
	parts += _extras(plan, role)
	parts.append("## The job\n\n```json\n" + json.dumps(job, indent=1, ensure_ascii=False) + "\n```")
	parts.append(f"Write your reply to: {reply_path}")
	return "\n\n".join(parts) + "\n"
