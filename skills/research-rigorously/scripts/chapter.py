"""A written chapter as items: what a helper's chapter must hold, and what a removal takes with it.

A chapter becomes a tree of the same shape with every visible text replaced by the id of its item, and
a table of those items. Verdicts and repairs name ids; removals prune the tree.
"""

from . import gate

LAYOUTS = {
	"learn": ("concept", "glossary", "qa", "table", "timeline", "cause-effect", "diagram"),
	"rules": ("concept", "glossary", "table", "decision-tree", "steps", "cheat-sheet"),
	"answer": ("concept",),
	"recommend": ("concept", "table"),
	"verify": ("claims",),
}


class Ref(str):
	"""An item id where the item's text stands."""


class Built:
	def __init__(self, mode):
		self.mode = mode
		self.items = {}
		self.tree = {}
		self.problems = []

	def add(self, raw, where, *, label=False, section="", box=""):
		"""One item from a helper's `raw`: a string, or {text, facts, attributed, explains}."""
		raw = {"text": raw} if isinstance(raw, str) else raw
		if not isinstance(raw, dict) or not isinstance(raw.get("text"), str) or not raw["text"].strip():
			self.problems.append(f"{where} needs an item with `text`")
			return None
		facts = raw.get("facts", [])
		if not isinstance(facts, list) or not all(isinstance(f, str) for f in facts):
			self.problems.append(f"{where}: `facts` is a list of fact ids")
			facts = []
		ref = Ref(f"i{len(self.items) + 1}")
		self.items[ref] = gate.Item(raw["text"].strip(), list(facts), label=label, attributed=bool(raw.get("attributed")), explains=str(raw.get("explains") or ""), box=box, section=section or "")
		return ref

	def unshown(self, raw):
		"""A text a reply carries that no page shows. It only takes the next id, so that the replies on disk,
		which name items by id, keep their meaning."""
		self.items[Ref(f"i{len(self.items) + 1}")] = gate.Item(str(raw), [])

	def many(self, raw, where, **kw):
		if not isinstance(raw, list) or not raw:
			self.problems.append(f"{where} needs a list of at least one item")
			return []
		return [self.add(entry, f"{where} {n}", **kw) for n, entry in enumerate(raw, 1)]

	def rows(self, raw, where):
		if not isinstance(raw, list) or not raw or not all(isinstance(r, dict) for r in raw):
			self.problems.append(f"the body needs a list of at least one {where}")
			return []
		return raw


def _sections(built, raw, where, head, body, group):
	"""Headed groups of sentences: sections, glossary entries, questions."""
	out = []
	for n, row in enumerate(built.rows(raw, where), 1):
		section = f"{group}{n}"
		out.append({head: built.add(row.get(head), f"{where} {n} {head}", label=True, section=section), body: built.many(row.get(body), f"{where} {n} {body}", section=section)})
	return out


def _pairs(built, raw, where, label, group):
	out = []
	for n, row in enumerate(built.rows(raw, where), 1):
		section = f"{group}{n}"
		out.append({label: built.add(row.get(label), f"{where} {n} {label}", label=True, section=section), "item": built.add(row.get("item"), f"{where} {n} item", section=section)})
	return out


def _node(built, raw, where):
	if not isinstance(raw, dict) or ("outcome" not in raw and "question" not in raw):
		built.problems.append(f"{where} needs `outcome`, or `question` and `branches`")
		return None
	if "outcome" in raw:
		return {"outcome": built.add(raw["outcome"], f"{where} outcome")}
	out = {"question": built.add(raw["question"], f"{where} question", label=True), "branches": []}
	for n, branch in enumerate(built.rows(raw.get("branches"), f"{where} branch"), 1):
		out["branches"].append({"label": built.add(branch.get("label"), f"{where} branch {n} label", label=True), "node": _node(built, branch.get("node"), f"{where} branch {n}")})
	return out


def _table(built, body):
	columns = built.many(body.get("columns"), "column", label=True)
	rows = []
	raw = body.get("rows")
	if not isinstance(raw, list) or not raw:
		built.problems.append("the table needs a list of at least one row")
		return {"columns": columns, "rows": rows}
	for n, row in enumerate(raw, 1):
		if not isinstance(row, list) or len(row) != len(columns):
			built.problems.append(f"row {n} is a list of {len(columns)} cells, one for each column")
			continue
		rows.append([built.add(cell, f"row {n} cell {c}", label=c == 1, section=f"row{n}") for c, cell in enumerate(row, 1)])
	return {"columns": columns, "rows": rows}


def _diagram(built, body):
	nodes, edges, seen = [], [], set()
	for n, node in enumerate(built.rows(body.get("nodes"), "node"), 1):
		name = str(node.get("id") or "")
		if not name or name in seen:
			built.problems.append(f"node {n} needs an `id` of its own")
		seen.add(name)
		nodes.append({"id": name, "label": built.add(node.get("label"), f"node {n} label", label=True)})
	for n, edge in enumerate(body.get("edges") or [], 1):
		if not isinstance(edge, dict) or edge.get("from") not in seen or edge.get("to") not in seen:
			built.problems.append(f"edge {n} joins unknown node {edge.get('from') if isinstance(edge, dict) else edge} or {edge.get('to') if isinstance(edge, dict) else ''}")
			continue
		out = {"from": edge["from"], "to": edge["to"]}
		if edge.get("label"):
			out["label"] = built.add(edge["label"], f"edge {n} label", label=True)
		edges.append(out)
	return {"nodes": nodes, "edges": edges, "caption": built.add(body.get("caption"), "caption")}


def _body(built, layout, body):
	match layout:
		case "concept":
			return {"sections": _sections(built, body.get("sections"), "section", "heading", "items", "sec")}
		case "glossary":
			return {"entries": _sections(built, body.get("entries"), "entry", "term", "items", "entry")}
		case "qa":
			return {"items": _sections(built, body.get("items"), "question", "question", "answer", "qa")}
		case "table":
			return _table(built, body)
		case "decision-tree":
			return {"root": _node(built, body.get("root"), "root")}
		case "steps":
			return {"steps": built.many(body.get("steps"), "step")}
		case "timeline":
			return {"events": _pairs(built, body.get("events"), "event", "when", "event")}
		case "cause-effect":
			return {"chain": built.many(body.get("chain"), "link of the chain")}
		case "cheat-sheet":
			return {"cells": _pairs(built, body.get("cells"), "cell", "label", "cell")}
		case "diagram":
			return _diagram(built, body)


def build(raw, mode, *, claims=()):
	"""(Built, problems) for a helper's chapter.

	In a fact-check the chapter holds `explanations`, claim id -> items, for the ids in `claims`.
	"""
	built = Built(mode)
	if not isinstance(raw, dict):
		return built, ["`chapter` is an object"]
	tree = built.tree
	# The page shows the plan's title, and a fact-check's answer is counted from its verdicts.
	if "title" in raw:
		built.unshown(raw["title"])
	if mode == "verify":
		if raw.get("answer"):
			built.unshown(raw["answer"])
		tree["answer"] = None
		tree["layout"] = "claims"
		explained = raw.get("explanations", {})
		if not isinstance(explained, dict):
			built.problems.append("`explanations` is an object: claim id -> list of items")
			explained = {}
		tree["body"] = {cid: built.many(entries, f"explanation of {cid}", section=cid) for cid, entries in explained.items() if cid in claims and entries}
	else:
		tree["answer"] = built.add(raw.get("answer"), "`answer`")
		layout, body = raw.get("layout"), raw.get("body")
		if layout not in LAYOUTS[mode]:
			built.problems.append(f"`layout` is one of {', '.join(LAYOUTS[mode])}")
		elif not isinstance(body, dict):
			built.problems.append("`body` is an object")
		else:
			tree["layout"] = layout
			tree["body"] = _body(built, layout, body)
	shown = raw if mode != "verify" else {}
	if mode == "verify":
		built.problems += [f"a fact-check has no `{key}`: put what it says in `explanations`" for key in ("debate", "errata", "extra") if raw.get(key)]
	for box in ("debate", "errata"):
		tree[box] = built.many(shown[box], box, box=box) if shown.get(box) else []
	tree["extra"] = _sections(built, shown["extra"], "extra section", "heading", "items", "extra") if shown.get("extra") else []
	return built, built.problems


def refs(tree):
	"""The item ids a tree shows, in reading order."""
	if isinstance(tree, Ref):
		yield tree
	elif isinstance(tree, dict):
		for value in tree.values():
			yield from refs(value)
	elif isinstance(tree, list):
		for value in tree:
			yield from refs(value)


def content(built):
	"""The ids of the body items that are not labels: what a chapter must keep at least one of."""
	return [ref for ref in refs([built.tree.get("body"), built.tree.get("extra")]) if not built.items[ref].label]


def _keep(ref, gone):
	return None if ref is None or ref in gone else ref


def _list(entries, gone):
	return [ref for ref in entries if ref not in gone]


def _groups(groups, head, body, gone):
	out = []
	for group in groups:
		rest = _list(group[body], gone)
		if group[head] not in gone and rest:
			out.append({head: group[head], body: rest})
	return out


def _prune_node(node, gone):
	if node is None:
		return None
	if "outcome" in node:
		return node if node["outcome"] not in gone else None
	if node["question"] in gone:
		return None
	branches = []
	for branch in node["branches"]:
		child = _prune_node(branch["node"], gone)
		if branch["label"] not in gone and child:
			branches.append({"label": branch["label"], "node": child})
	return {"question": node["question"], "branches": branches} if branches else None


def _prune_body(layout, body, gone):
	match layout:
		case "concept":
			return {"sections": _groups(body["sections"], "heading", "items", gone)}
		case "glossary":
			return {"entries": _groups(body["entries"], "term", "items", gone)}
		case "qa":
			return {"items": _groups(body["items"], "question", "answer", gone)}
		case "table":
			kept = [i for i, ref in enumerate(body["columns"]) if ref not in gone]
			# A row goes whole when any cell of it goes; a removed column is not a removed cell.
			rows = [[row[i] for i in kept] for row in body["rows"] if not any(row[i] in gone for i in kept)]
			columns = [body["columns"][i] for i in kept]
			return {"columns": columns if rows else [], "rows": rows if columns else []}
		case "decision-tree":
			return {"root": _prune_node(body["root"], gone)}
		case "steps":
			return {"steps": _list(body["steps"], gone)}
		case "timeline":
			return {"events": [e for e in body["events"] if e["when"] not in gone and e["item"] not in gone]}
		case "cause-effect":
			return {"chain": _list(body["chain"], gone)}
		case "cheat-sheet":
			return {"cells": [c for c in body["cells"] if c["label"] not in gone and c["item"] not in gone]}
		case "diagram":
			nodes = [n for n in body["nodes"] if n["label"] not in gone]
			names = {n["id"] for n in nodes}
			edges = [e for e in body["edges"] if e["from"] in names and e["to"] in names and e.get("label") not in gone]
			return {"nodes": nodes, "edges": edges, "caption": _keep(body["caption"], gone) if nodes else None}
		case "claims":
			return {cid: rest for cid, entries in body.items() if (rest := _list(entries, gone))}


def prune(tree, gone):
	"""(the tree without `gone` and what they held up, every id no longer shown)."""
	out = {
		"answer": _keep(tree.get("answer"), gone),
		"layout": tree.get("layout"),
		"body": _prune_body(tree.get("layout"), tree["body"], gone),
		"debate": _list(tree.get("debate", []), gone),
		"errata": _list(tree.get("errata", []), gone),
		"extra": _groups(tree.get("extra", []), "heading", "items", gone),
	}
	return out, set(refs(tree)) - set(refs(out))


def sentence_of(ref, items, prefix, cite):
	"""A shown item as the renderer takes it: its text, and whose quotes of which claims carry it."""
	return {"id": f"s{prefix}-{ref[1:]}", "text": items[ref].text, "cites": cite(items[ref])} if ref else None


def lesson_body(tree, items, prefix, cite):
	"""The body and boxes of a tree in the renderer's shape: a label that names no fact as a string, every
	other item as a sentence with its citations."""

	def sentence(ref):
		return sentence_of(ref, items, prefix, cite)

	def label(ref):
		return sentence(ref) if items[ref].facts else items[ref].text

	def groups(rows, head, body, out_body):
		return [{head: label(r[head]), out_body: [sentence(i) for i in r[body]]} for r in rows]

	def node(n):
		if n is None:
			return None
		if "outcome" in n:
			return {"outcome": sentence(n["outcome"])}
		return {"question": label(n["question"]), "branches": [{"label": label(b["label"]), "node": node(b["node"])} for b in n["branches"]]}

	body, layout = tree.get("body"), tree.get("layout")
	match layout:
		case "concept":
			out = {"sections": groups(body["sections"], "heading", "items", "sentences")}
		case "glossary":
			out = {"entries": groups(body["entries"], "term", "items", "sentences")}
		case "qa":
			out = {"items": groups(body["items"], "question", "answer", "answer")}
		case "table":
			out = {"columns": [label(c) for c in body["columns"]], "rows": [{"cells": [label(c) for c in row]} for row in body["rows"]]}
		case "decision-tree":
			out = {"root": node(body["root"])}
		case "steps":
			out = {"steps": [sentence(i) for i in body["steps"]]}
		case "timeline":
			out = {"events": [{"when": label(e["when"]), "sentence": sentence(e["item"])} for e in body["events"]]}
		case "cause-effect":
			out = {"chain": [sentence(i) for i in body["chain"]]}
		case "cheat-sheet":
			out = {"cells": [{"label": label(c["label"]), "sentence": sentence(c["item"])} for c in body["cells"]]}
		case "diagram":
			out = {
				"nodes": [{"id": n["id"], "label": label(n["label"])} for n in body["nodes"]],
				"edges": [{**e, "label": label(e["label"]) if e.get("label") else ""} for e in body["edges"]],
				"caption": sentence(body["caption"]),
			}
		case _:
			out = {cid: [sentence(i) for i in entries] for cid, entries in body.items()}
	return {
		"body": out,
		"debate": [sentence(i) for i in tree.get("debate", [])],
		"errata": [sentence(i) for i in tree.get("errata", [])],
		"extra": groups(tree.get("extra", []), "heading", "items", "sentences"),
	}
