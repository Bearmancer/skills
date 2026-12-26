"""What each step's reply must hold. Every function returns the list of what is missing or wrong, in plain words."""

import codecs
import json
import re

from . import chapter, gate

VERDICTS = ("supported", "wider", "unsupported", "no-fact")
FENCE = re.compile(r"```(?:json)?[ \t]*\n(.*)\n```", re.DOTALL)
# A timestamp, a range of two, or line numbers.
TIME = r"\[?(?:\d{1,3}:)?\d{1,3}:\d\d\]?"
AT = re.compile(rf"({TIME})(?: ?- ?{TIME})?|((?:lines? )?\d{{1,6}}(?: ?- ?\d{{1,6}})?)")


def place(at):
	"""Where a claim stands: the start of a time range, line numbers as given, None for anything else."""
	found = AT.fullmatch(at)
	return found and (found[1] or found[2])


def load(data):
	"""(the reply's object, problems). A byte order mark names the encoding; without one it is UTF-8."""
	try:
		text = data.decode("utf-16" if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)) else "utf-8-sig")
	except UnicodeDecodeError:
		return None, ["the reply is not UTF-8 text: write it as UTF-8"]
	found = FENCE.search(text.replace("\r\n", "\n"))
	try:
		value = json.loads(found[1] if found else text)
	except ValueError as exc:
		return None, [f"the reply is not one JSON object: {exc}"]
	if not isinstance(value, dict):
		return None, ["the reply is not one JSON object"]
	return value, [f"`{key}` is a list" for key in ("unsettled", "ignored_instructions") if not isinstance(value.get(key) or [], list)]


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
		if gate.ADDRESS.search(statement):
			problems.append(f"{where}: a statement holds no web address or file path")
		if not isinstance(quotes, list) or not all(isinstance(q, dict) for q in quotes) or (not quotes and not claim):
			problems.append(f"{where} needs `quotes`, a list of objects")
			quotes = []
		problems += [f"{where}: {p}" for q in quotes for p in gate.quote_problems(q)]
		fact = {"id": name, "statement": statement, "quotes": [{k: str(q[k]).strip() for k in ("quote", "url", "publisher", "kind", "stance", "link") if q.get(k)} for q in quotes]}
		fact.update({k: str(row[k]) for k in ("length", "pick") if row.get(k)})
		# `at` is shown on the page: only a place in the input, never free text.
		if at := place(str(row.get("at") or "")):
			fact["at"] = at
		if claim:
			fact["claim"] = True
		out.append(fact)
	return out, problems


def _stray_claims(reply):
	return ["`claims` does not belong in this reply: leave it out"] if reply.get("claims") else []


def _reused(rows, held):
	"""A fact's id keeps one statement: quotes join it only under the words they were found for."""
	stated = {fid: gate.normalize_text(statement) for fid, statement in held.items()}
	names = sorted({f["id"] for f in rows if stated.setdefault(f["id"], gate.normalize_text(f["statement"])) != gate.normalize_text(f["statement"])})
	return [f"id {name} already names another statement: repeat that statement to add quotes, or give the new one a new id" for name in names]


def research(reply, mode):
	found, problems = facts(reply, required=True)
	if mode == "verify":
		claims, wrong = facts(reply, "claims", required=True)
		found, problems = claims + found, problems + wrong
	else:
		problems += _stray_claims(reply)
	names = [f["id"] for f in found]
	problems += [f"id {name} is used twice" for name in sorted({n for n in names if names.count(n) > 1})]
	return problems


def write(reply, mode, terms, *, claims=(), held=None):
	"""`held`: id -> statement of every fact the chapter already has."""
	found, problems = facts(reply)
	problems += _stray_claims(reply) + _reused(found, held or {})
	built, wrong = chapter.build(reply.get("chapter"), mode, claims=claims)
	problems += wrong
	if not wrong:
		done = gate.explained(built.items.values())
		problems += [f'no item explains the term {term}: set `"explains": "{term}"` on the item that does, and use the term in it' for term in terms if gate.normalize_text(term) not in done]
	return problems


def _texts(row, *keys):
	return all(isinstance(row.get(key), str) and row[key] for key in keys)


def verdicts(reply, asked, facts, context, confirm=()):
	"""`asked`: item id -> the item judged; `confirm`: the ids of the quotes to check for their side. What the gate would refuse in a verdict itself goes back to the
	checker, so that its slip costs the item nothing."""
	problems, seen = [], set()
	for row in _rows(reply, "verdicts", problems, required=True):
		name = row.get("item")
		if not isinstance(name, str):
			problems.append("`verdicts`: `item` is one item id")
			continue
		if name not in asked:
			continue
		seen.add(name)
		found, quotes = row.get("verdict"), gate.carrying(asked[name], facts, context)
		if found not in VERDICTS:
			problems.append(f"{name}: `verdict` is one of {', '.join(VERDICTS)}")
		elif found == "no-fact" and asked[name].facts:
			problems.append(f"{name}: `no-fact` is only for an item that names no fact")
		elif found == "supported" and quotes and not gate.copies(str(row.get("words") or ""), quotes):
			problems.append(f"{name}: a supported item needs `words`: at least three words, word for word, of {gate.sides(asked[name], facts, context)}, or the whole quote when it is shorter. When no such quote carries the item, it is not `supported`")
	problems += [f"no verdict for item {name}" for name in asked if name not in seen]
	problems += [f"`kinds`: each is a url and a kind out of {', '.join(gate.KINDS)}" for row in _rows(reply, "kinds", problems, required=False) if not _texts(row, "url", "kind") or row["kind"] not in gate.KINDS]
	problems += ["`terms`: each is a term and the item that uses it" for row in _rows(reply, "terms", problems, required=False) if not _texts(row, "term", "item")]
	sides = (*gate.STANCES, "neither")
	wrong = _rows(reply, "wrong_sides", problems, required=bool(confirm))
	problems += [f"`wrong_sides`: each has an `id` out of {', '.join(confirm) or 'none'} and `takes`, one of {', '.join(sides)}" for row in wrong if not _texts(row, "id", "takes") or row["id"] not in confirm or row["takes"] not in sides]
	missing = reply.get("missing", [])
	if not isinstance(missing, list) or not all(isinstance(m, str) for m in missing):
		problems.append("`missing` is a list of claim texts")
	return problems


def repair(reply, failed, missing, *, held=None):
	found, problems = facts(reply)
	claims, wrong = facts(reply, "claims")
	problems += wrong + _reused(claims + found, held or {})
	if not missing:
		problems += _stray_claims(reply)
	items = reply.get("items")
	if not isinstance(items, dict):
		return [*problems, "`items` is an object: item id -> the replacement item, or null"]
	for name in failed:
		if name not in items:
			problems.append(f"item {name} is missing: give a replacement or null")
		elif items[name] is not None:
			entry = {"text": items[name]} if isinstance(items[name], str) else items[name]
			named = entry.get("facts", []) if isinstance(entry, dict) else None
			if not isinstance(named, list) or not all(isinstance(f, str) for f in named) or not str(entry.get("text") or "").strip():
				problems.append(f"item {name} is a string, or an object with `text` and `facts`, or null")
	if len(claims) < len(missing):
		problems.append(f"`claims` holds each of the {len(missing)} claims listed as missing")
	explanations = {} if reply.get("explanations") is None else reply["explanations"]
	if not isinstance(explanations, dict):
		return [*problems, "`explanations` is an object: claim id -> list of items"]
	built = chapter.Built("verify")
	for cid, entries in explanations.items():
		built.many(entries, f"explanation of {cid}")
	return problems + built.problems
