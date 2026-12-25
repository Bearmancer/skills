"""What each step's reply must hold. Every function returns the list of what is missing or wrong, in plain words."""

import json
import re

from . import chapter, gate

VERDICTS = ("supported", "wider", "unsupported", "no-fact")
FENCE = re.compile(r"```(?:json)?[ \t]*\n(.*)\n```", re.DOTALL)


def load(text):
	"""(the reply's object, problems)."""
	found = FENCE.search(text)
	try:
		value = json.loads(found[1] if found else text)
	except ValueError as exc:
		return None, [f"the reply is not one JSON object: {exc}"]
	return (value, []) if isinstance(value, dict) else (None, ["the reply is not one JSON object"])


def _rows(reply, key, problems, *, required):
	rows = reply.get(key)
	if rows is None and not required:
		return []
	if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
		problems.append(f"`{key}` is a list of objects")
		return []
	return rows


def facts(reply, key="facts", *, required=False):
	"""The facts, or claims, of a reply as one shape, and what is wrong with them."""
	problems, out = [], []
	for n, row in enumerate(_rows(reply, key, problems, required=required), 1):
		claim = key == "claims"
		name = str(row.get("id") or "").strip()
		statement = str(row.get("text" if claim else "statement") or "").strip()
		where = f"{'claim' if claim else 'fact'} {name or n}"
		quotes = row.get("quotes")
		if not name or not statement:
			problems.append(f"{where} needs `id` and `{'text' if claim else 'statement'}`")
		if not isinstance(quotes, list) or not all(isinstance(q, dict) for q in quotes) or (not quotes and not claim):
			problems.append(f"{where} needs `quotes`, a list of objects")
			quotes = []
		problems += [f"{where}: {p}" for q in quotes for p in gate.quote_problems(q)]
		fact = {"id": name, "statement": statement, "quotes": [{k: str(q[k]).strip() for k in ("quote", "url", "publisher", "kind", "stance", "link") if q.get(k)} for q in quotes]}
		fact.update({k: row[k] for k in ("length", "pick", "at") if row.get(k)})
		if claim:
			fact["claim"] = True
		out.append(fact)
	return out, problems


def research(reply, mode):
	found, problems = facts(reply, required=True)
	if mode == "verify":
		claims, wrong = facts(reply, "claims", required=True)
		found, problems = claims + found, problems + wrong
	names = [f["id"] for f in found]
	problems += [f"id {name} is used twice" for name in sorted({n for n in names if names.count(n) > 1})]
	return problems


def write(reply, mode, terms, *, claims=()):
	_found, problems = facts(reply)
	built, wrong = chapter.build(reply.get("chapter"), mode, claims=claims)
	problems += wrong
	if not wrong:
		explained = {gate.normalize_text(i.explains) for i in built.items.values() if i.explains and gate.normalize_text(i.explains) in gate.normalize_text(i.text)}
		problems += [f'no item explains the term {term}: set `"explains": "{term}"` on the item that does, and use the term in it' for term in terms if gate.normalize_text(term) not in explained]
	return problems


def verdicts(reply, asked):
	"""`asked`: item id -> the item judged."""
	problems, seen = [], set()
	for row in _rows(reply, "verdicts", problems, required=True):
		name = row.get("item")
		if name not in asked:
			continue
		seen.add(name)
		if row.get("verdict") not in VERDICTS:
			problems.append(f"{name}: `verdict` is one of {', '.join(VERDICTS)}")
		elif row["verdict"] == "supported" and asked[name].facts and not str(row.get("words") or "").strip():
			problems.append(f"{name}: a supported item needs `words`, copied from one of its quotes")
	problems += [f"no verdict for item {name}" for name in asked if name not in seen]
	problems += [f"`kinds`: each is a url and a kind out of {', '.join(gate.KINDS)}" for row in _rows(reply, "kinds", problems, required=False) if not row.get("url") or row.get("kind") not in gate.KINDS]
	problems += ["`terms`: each is a term and the item that uses it" for row in _rows(reply, "terms", problems, required=False) if not row.get("term") or not row.get("item")]
	missing = reply.get("missing", [])
	if not isinstance(missing, list) or not all(isinstance(m, str) for m in missing):
		problems.append("`missing` is a list of claim texts")
	return problems


def repair(reply, failed, missing):
	_found, problems = facts(reply)
	claims, wrong = facts(reply, "claims")
	problems += wrong
	items = reply.get("items")
	if not isinstance(items, dict):
		return [*problems, "`items` is an object: item id -> the replacement item, or null"]
	for name in failed:
		if name not in items:
			problems.append(f"item {name} is missing: give a replacement or null")
		elif items[name] is not None:
			entry = {"text": items[name]} if isinstance(items[name], str) else items[name]
			if not isinstance(entry, dict) or not str(entry.get("text") or "").strip() or not isinstance(entry.get("facts", []), list):
				problems.append(f"item {name} is a string, or an object with `text` and `facts`, or null")
	if len(claims) < len(missing):
		problems.append(f"`claims` holds each of the {len(missing)} claims listed as missing")
	if not isinstance(reply.get("explanations", {}), dict):
		problems.append("`explanations` is an object: claim id -> list of items")
	return problems
