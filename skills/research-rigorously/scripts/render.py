import re

from .footnotes import Notes, esc, safe_url
from .gate import LISTED

THEME_INIT = "<script>try{var t=localStorage.getItem('theme');if(t==='light'||t==='dark')document.documentElement.setAttribute('data-theme',t)}catch(e){}</script>"
STATUS_ORDER = ("true", "untrue", "disputed", "not-found")
# The site's theme styles a disputed pill under this class.
PILL_CLASS = {"disputed": "interpretive"}


def slug(text):
	return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "x"


def _anchor(url, label, cls=""):
	safe = safe_url(url)
	if safe is None:
		return esc(label)
	extra = f' class="{cls}"' if cls else ""
	return f'<a{extra} href="{esc(safe)}">{esc(label)}</a>'


def _term_links(text, terms):
	if not terms:
		return esc(text)
	pattern = re.compile(r"(?<!\w)(" + "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True)) + r")(?!\w)", re.IGNORECASE)
	out, pos, seen = [], 0, set()
	for m in pattern.finditer(text):
		key = m.group(1).lower()
		if key in seen:
			continue
		seen.add(key)
		out.append(esc(text[pos : m.start()]))
		out.append(f'<a class="term" href="#term-{esc(terms[key])}">{esc(m.group(1))}</a>')
		pos = m.end()
	out.append(esc(text[pos:]))
	return "".join(out)


def _anchor_rel(href, label):
	return f'<a href="{esc(href)}">{esc(label)}</a>'


def page_shell(title, body, *, asset_prefix, head_extra=""):
	"""One page. The site's shell.js fills the empty A-bar from the site's course index."""
	return f'<!DOCTYPE html>\n<html lang="en" data-size="M">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n{head_extra}{THEME_INIT}\n<title>{esc(title)}</title>\n<link rel="stylesheet" href="{esc(asset_prefix)}assets/lesson.css">\n</head>\n<body>\n<header class="A-bar"></header>\n{body}\n\t\t<script src="{esc(asset_prefix)}assets/course-index.js"></script>\n\t\t<script src="{esc(asset_prefix)}assets/shell.js"></script>\n</body>\n</html>\n'


def _sources(sources_doc):
	return {s["id"]: s for s in sources_doc.get("sources", [])}


def _pill(status):
	return f'<span class="pill st-{PILL_CLASS.get(status, status)}">{status}</span>'


def appendix(sources_doc, extra_html=""):
	rows = sources_doc["sources"]
	read = [s for s in rows if s["status"] == "read"]
	failed = [s for s in rows if s["status"] == "failed"]
	read_items = "".join(f'<li>{_anchor(s["url"], s["publisher"])} <span class="small">({esc(s["tier"])})</span></li>' for s in read) or "<li>none</li>"
	fail_items = "".join(f"<li>{esc(s['url'])}: {esc(s.get('fail_reason', ''))}</li>" for s in failed) or "<li>none</li>"
	return f'<section class="appendix" aria-labelledby="appendix-h"><h2 id="appendix-h">Appendix</h2><h3>Sources read ({len(read)})</h3><ul class="sources-read">{read_items}</ul><h3>Sources failed to grab ({len(failed)})</h3><ul class="sources-failed">{fail_items}</ul>{extra_html}</section>'


def _machine_note(machine):
	return '<p class="small">Some quotes on this page are from a machine transcript.</p>\n' if machine else ""


class _Ctx:
	def __init__(self, claims_doc, sources_doc):
		self.claims = {c["id"]: c for c in claims_doc["claims"]}
		self.sources = _sources(sources_doc)
		self.terms = {}
		self.skip_term = None
		self.notes = Notes(self.sources)

	def text(self, s):
		terms = {k: v for k, v in self.terms.items() if k != self.skip_term}
		return _term_links(s["text"], terms)

	def cite(self, cites):
		"""`cites`: (claim id, the stances of its quotes that carry the sentence) pairs."""
		pairs = []
		for cid, stances in cites:
			for ev in self.claims.get(cid, {}).get("evidence", []):
				if ev["stance"] in stances and (ev["source"], ev["locator"]) not in pairs:
					pairs.append((ev["source"], ev["locator"]))
		return self.notes.cite_all(pairs)

	def span(self, s):
		return f'<span class="s" id="{esc(s["id"])}" data-claims="{esc(" ".join(cid for cid, _ in s["cites"]))}">{self.text(s)}</span>{self.cite(s["cites"])}'

	def label(self, x):
		"""A label is a string, or a sentence when it names a fact and so is cited."""
		return esc(x) if isinstance(x, str) else self.span(x)

	def paras(self, sentences):
		return "".join(f"<p>{self.span(s)}</p>" for s in sentences)

	def box(self, kind, title, status, sentences):
		if not sentences:
			return ""
		items = "".join(f"<li>{self.span(s)}</li>" for s in sentences)
		return f'<aside class="{kind}"><span class="box-title">{title} {_pill(status)}</span><ul>{items}</ul></aside>'


def _text_of(label):
	return label if isinstance(label, str) else label["text"]


def _node(ctx, node):
	if "outcome" in node:
		return f'<span class="outcome">{ctx.span(node["outcome"])}</span>'
	branches = "".join(f'<li><span class="branch">{ctx.label(b["label"])}</span>{_node(ctx, b["node"])}</li>' for b in node["branches"])
	return f'<span class="q">{ctx.label(node["question"])}</span><ul>{branches}</ul>'


def _layers(nodes, edges):
	layer = {n["id"]: 0 for n in nodes}
	for _ in range(len(nodes)):
		moved = False
		for e in edges:
			if layer[e["to"]] < layer[e["from"]] + 1 and layer[e["from"]] + 1 < len(nodes):
				layer[e["to"]] = layer[e["from"]] + 1
				moved = True
		if not moved:
			break
	return layer


def _wrap(label, width=18):
	lines, cur = [], ""
	for word in label.split():
		if cur and len(cur) + 1 + len(word) > width:
			lines.append(cur)
			cur = word
		else:
			cur = f"{cur} {word}".strip()
	lines.append(cur)
	return lines


def diagram_svg(nodes, edges, title):
	wrapped = {n["id"]: _wrap(n["label"]) for n in nodes}
	w, h, gx, gy, pad = 150, max(52, 16 * max(map(len, wrapped.values())) + 20), 70, 26, 14
	layer = _layers(nodes, edges)
	rows = {}
	pos = {}
	for n in nodes:
		l = layer[n["id"]]
		r = rows.get(l, 0)
		rows[l] = r + 1
		pos[n["id"]] = (pad + l * (w + gx), pad + r * (h + gy))
	width = pad * 2 + (max(layer.values()) + 1) * w + max(layer.values()) * gx
	height = pad * 2 + max(rows.values()) * h + (max(rows.values()) - 1) * gy + 30
	parts = [
		f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-labelledby="dg-title dg-desc">',
		f'<title id="dg-title">{esc(title)}</title>',
		'<desc id="dg-desc">' + esc("; ".join(f"{_label(nodes, e['from'])} to {_label(nodes, e['to'])}" + (f" ({e['label']})" if e.get("label") else "") for e in edges)) + "</desc>",
		'<defs><marker id="dg-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path class="arrow" d="M0 0L10 5L0 10z"/></marker></defs>',
	]
	for e in edges:
		x1, y1 = pos[e["from"]]
		x2, y2 = pos[e["to"]]
		if layer[e["to"]] > layer[e["from"]]:
			sx, sy, ex, ey = x1 + w, y1 + h / 2, x2, y2 + h / 2
			d = f"M{sx} {sy}L{ex - 2} {ey}"
			lx, ly = (sx + ex) / 2, (sy + ey) / 2 - 5
		else:
			sx, sy, ex, ey = x1 + w / 2, y1 + h, x2 + w / 2, y2 + h
			drop = max(sy, ey) + 22
			d = f"M{sx} {sy}C{sx} {drop} {ex} {drop} {ex} {ey + 2}"
			lx, ly = (sx + ex) / 2, drop - 4
		parts.append(f'<path class="edge" d="{d}" marker-end="url(#dg-arrow)"/>')
		if e.get("label"):
			parts.append(f'<text class="elabel" x="{lx:.0f}" y="{ly:.0f}" text-anchor="middle">{esc(e["label"])}</text>')
	for n in nodes:
		x, y = pos[n["id"]]
		lines = wrapped[n["id"]]
		parts.append(f'<rect class="node" x="{x}" y="{y}" width="{w}" height="{h}" rx="6"/>')
		top = y + h / 2 - (len(lines) - 1) * 8 + 4
		for i, line in enumerate(lines):
			parts.append(f'<text x="{x + w / 2}" y="{top + i * 16:.0f}" text-anchor="middle">{esc(line)}</text>')
	parts.append("</svg>")
	return "".join(parts)


def _label(nodes, nid):
	return next(n["label"] for n in nodes if n["id"] == nid)


def _diagram(part, ctx):
	"""The drawing holds text only: a label that names a fact is repeated under it with its citations."""
	b = part["body"]
	nodes, edges = ([{**row, "label": _text_of(row.get("label", ""))} for row in b[key]] for key in ("nodes", "edges"))
	cited = "".join(f"<li>{ctx.span(row['label'])}</li>" for row in (*b["nodes"], *b["edges"]) if isinstance(row.get("label"), dict))
	cited = f'<ul class="small">{cited}</ul>' if cited else ""
	caption = f"<figcaption>{ctx.span(b['caption'])}</figcaption>" if b["caption"] else ""
	return f'<figure class="diagram">{diagram_svg(nodes, edges, part["title"])}{cited}{caption}</figure>'


def render_body(part, ctx):
	layout, b = part["layout"], part["body"]
	if not any(b.values()):
		return ""
	match layout:
		case "concept":
			return "".join(f"<h2>{ctx.label(s['heading'])}</h2>{ctx.paras(s['sentences'])}" for s in b["sections"])
		case "glossary":
			out = []
			for e in b["entries"]:
				ctx.skip_term = _text_of(e["term"]).lower()
				out.append(f'<dt id="term-{esc(slug(_text_of(e["term"])))}">{ctx.label(e["term"])}</dt><dd>{ctx.paras(e["sentences"])}</dd>')
			ctx.skip_term = None
			return f'<dl class="glossary">{"".join(out)}</dl>'
		case "qa":
			return '<dl class="qa">' + "".join(f"<dt>{ctx.label(i['question'])}</dt><dd>{ctx.paras(i['answer'])}</dd>" for i in b["items"]) + "</dl>"
		case "table":
			head = "".join(f'<th scope="col">{ctx.label(c)}</th>' for c in b["columns"])
			# The first cell of a row is its label.
			rows = [f'<tr><th scope="row">{ctx.label(r["cells"][0])}</th>' + "".join(f"<td>{ctx.label(c)}</td>" for c in r["cells"][1:]) + "</tr>" for r in b["rows"]]
			return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
		case "decision-tree":
			return f'<ul class="tree"><li>{_node(ctx, b["root"])}</li></ul>'
		case "steps":
			return '<ol class="steps">' + "".join(f"<li>{ctx.span(s)}</li>" for s in b["steps"]) + "</ol>"
		case "timeline":
			return '<ul class="tl">' + "".join(f"<li><time>{ctx.label(e['when'])}</time><div>{ctx.span(e['sentence'])}</div></li>" for e in b["events"]) + "</ul>"
		case "cause-effect":
			parts = []
			for i, s in enumerate(b["chain"]):
				if i:
					parts.append('<span class="a" aria-hidden="true">&rarr;</span>')
				parts.append(f'<span class="n" role="listitem">{ctx.span(s)}</span>')
			return f'<div class="chain" role="list">{"".join(parts)}</div>'
		case "cheat-sheet":
			return '<div class="cheat">' + "".join(f"<div><b>{ctx.label(c['label'])}</b>{ctx.span(c['sentence'])}</div>" for c in b["cells"]) + "</div>"
		case "diagram":
			return _diagram(part, ctx)
		case _:
			raise ValueError(f"unknown layout {layout}")


def _glossary_terms(part):
	if part["layout"] != "glossary":
		return {}
	return {_text_of(e["term"]).lower(): slug(_text_of(e["term"])) for e in part["body"]["entries"]}


def render_lesson(lesson, claims_doc, sources_doc, *, asset_prefix, nav=None, record=None):
	"""One page from the lesson's parts, one for each chapter; the first part's answer opens it."""
	ctx = _Ctx(claims_doc, sources_doc)
	parts = lesson["parts"]
	head = f'<meta name="research-rigorously-mode" content="{esc(lesson["mode"])}">\n<meta name="research-rigorously-layout" content="{esc(parts[0]["layout"])}">\n'
	head += f'<meta name="subject" content="{esc(lesson["subject"])}">\n'
	head += record_meta(record, claims_doc)
	footer = ""
	if nav:
		footer = '<footer class="lesson-footer"><nav>' + "".join(_anchor_rel(href, label) for label, href in nav) + "</nav></footer>"
	body = [f'<h1>{esc(lesson["title"])}</h1>\n<p class="answer">{ctx.span(parts[0]["answer"])}</p>\n']
	for number, part in enumerate(parts):
		ctx.terms = _glossary_terms(part)
		if len(parts) > 1:
			body.append(f"<h2>{esc(part['title'])}</h2>\n")
			if number:
				body.append(f"<p>{ctx.span(part['answer'])}</p>\n")
		body.append(f'<section class="layout layout-{esc(part["layout"])}">{render_body(part, ctx)}</section>\n')
		body.append("".join(f"<details><summary>{ctx.label(x['heading'])}</summary>{ctx.paras(x['sentences'])}</details>" for x in part["extra"]))
		body.append(ctx.box("debate", "Debate", "disputed", part["debate"]))
		body.append(ctx.box("errata", "Errata", "untrue", part["errata"]))
	body.append(f"\n{_machine_note(lesson['machine'])}{ctx.notes.render()}\n{appendix(sources_doc)}\n{footer}")
	return page_shell(lesson["title"], "".join(body), asset_prefix=asset_prefix, head_extra=head)


def _count(claims_doc):
	counts = {s: 0 for s in STATUS_ORDER}
	for c in claims_doc["claims"]:
		counts[c["status"]] += 1
	return counts


def record_meta(record, claims_doc):
	"""The run's date and verdict counts as page-head meta tags."""
	counts = _count(claims_doc)
	head = [f'<meta name="research-rigorously-date" content="{esc((record or {}).get("date") or "")}">']
	head += [f'<meta name="research-rigorously-claims-{status}" content="{counts[status]}">' for status in STATUS_ORDER]
	return "\n".join(head) + "\n"


def _summary(counts):
	"""A fact-check's answer, from its final verdicts: no helper writes it, so no later claim can make it wrong."""
	checked = sum(counts.values())
	shares = [f"{counts[status]} {'is' if counts[status] == 1 else 'are'} {word}" for status, word in zip(STATUS_ORDER, ("true", "untrue", "disputed", "not settled")) if counts[status]]
	listed = " and ".join(filter(None, (", ".join(shares[:-1]), *shares[-1:])))
	return f"{checked} claim{' was' if checked == 1 else 's were'} checked{': ' if shares else ''}{listed}."


def render_verify(claims_doc, sources_doc, meta, parts, *, asset_prefix, record=None):
	"""The fact-check page: a card for each claim that is untrue or disputed, the rest counted or listed."""
	ctx = _Ctx(claims_doc, sources_doc)
	claims = [c for c in claims_doc["claims"] if c["claim"]]
	counts = _count({"claims": claims})
	stats = [
		("checked", len(claims)),
		("true (not listed)", counts["true"]),
		("untrue", counts["untrue"]),
		("disputed", counts["disputed"]),
		("not-found", counts["not-found"]),
		("skipped opinions and predictions", meta["skipped"]),
	]
	header = '<ul class="counts">' + "".join(f"<li><b>{n}</b>{esc(label)}</li>" for label, n in stats) + "</ul>"
	body = [f'<h1>{esc(meta["title"])}</h1>\n<p class="surtitle">{esc(meta["date"])} &middot; {esc(meta["input_ref"])}</p>\n{header}\n<p class="answer">{_summary(counts)}</p>\n']
	listed = 0
	for part in parts:
		if len(parts) > 1:
			body.append(f"<h2>{esc(part['title'])}</h2>\n")
		cards = [_card(ctx, ctx.claims[cid], part["body"].get(cid, [])) for cid in part["claims"] if ctx.claims[cid]["status"] in LISTED]
		listed += len(cards)
		if cards:
			body.append(f'<ul class="cards">{"".join(cards)}</ul>\n')
	if not listed:
		body.append("<p>No untrue or disputed claims.</p>\n")
	missing = "".join(f'<li>{esc(c["text"])} <span class="small">{esc(", ".join(c["anchors"]))}</span></li>' for c in claims if c["status"] == "not-found")
	missing_html = f'<h3>Claims not found</h3><ul class="claims-not-found">{missing}</ul>' if missing else ""
	body.append(f"{_machine_note(meta['machine'])}{ctx.notes.render()}\n{appendix(sources_doc, missing_html)}")
	return page_shell(meta["title"], "".join(body), asset_prefix=asset_prefix, head_extra='<meta name="robots" content="noindex">\n' + record_meta(record, {"claims": claims}))


def _card(ctx, claim, explanation):
	where = f' <span class="loc">{esc(", ".join(claim["anchors"]))}</span>' if claim["anchors"] else ""
	evidence = "".join(f'<p class="ev">{esc(ctx.sources[ev["source"]]["publisher"])} <span class="loc">{esc(ev["locator"])}</span> <span class="small">{esc(ev["stance"])}</span> <q>{esc(ev["quote"])}</q>{ctx.notes.cite(ev["source"], ev["locator"])}</p>' for ev in claim["evidence"])
	return f'<li class="card" id="{esc(claim["id"])}"><div class="claim-head">{_pill(claim["status"])}{where}</div><p class="claim-text">{esc(claim["text"])}</p>{evidence}{ctx.paras(explanation)}</li>'
