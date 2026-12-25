"""The skill's single check bar: `rr selfcheck`.

One line per check (PASS name / FAIL name: reason), a final count, exit 0 only when every check passes.
No network, no keys, no real state root and no real site: everything runs in temp dirs with fake pages,
fake programs and a fake MCP server.
"""

import argparse
import contextlib
import copy
import json
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

from . import chapter, domains, fetch, gate, plan

CHECKS = []


def check(name):
	def deco(fn):
		CHECKS.append((name, fn))
		return fn

	return deco


def raises(exc, fn):
	try:
		fn()
	except exc:
		return True
	return False


@contextlib.contextmanager
def removed(registry, name):
	"""Take one rule out of its dict for the body: the mutation a rule's bad sample must notice."""
	saved = dict(registry)
	del registry[name]
	try:
		yield
	finally:
		registry.clear()
		registry.update(saved)


# ---------------------------------------------------------------- gate: facts and quotes


def quote(url="https://a.test/p", publisher="Alpha", kind="official-data", stance="supports", words="the gate has three terminals", found=True, **extra):
	return {"quote": words, "url": url, "publisher": publisher, "kind": kind, "stance": stance, "found": found, **extra}


def press(n, **extra):
	return quote(**{"url": f"https://p{n}.test/x", "publisher": f"Paper {n}", "kind": "established-outlet", **extra})


def fact(*quotes, fid="f1", statement="A transistor has three terminals.", **extra):
	return {"id": fid, "statement": statement, "quotes": list(quotes), **extra}


GENERAL = gate.Context(mode="learn", rules="general", input="", question="how transistors work")


@check("gate.whole-word-match")
def _():
	page = "[00:12] The speed was 1.5 km, he said. Cats sat."
	assert gate.find_words(page, "speed was 1.5 km") and gate.find_words(page, "he said cats sat")
	assert not gate.find_words(page, "speed was 15 km")
	assert not gate.find_words(page, "cat sat"), "a part of a word is not the word"
	assert not gate.find_words(page, ""), "an empty quote is on no page"
	start, end = gate.find_words(page, "the speed was")
	assert page.split()[start:end] == ["The", "speed", "was"], (start, end)


@check("gate.normalize-keeps-sign-and-decimals")
def _():
	assert gate.normalize_text("-5 degrees") != gate.normalize_text("5 degrees")
	assert gate.claim_hash("-5 degrees") != gate.claim_hash("5 degrees")
	assert gate.normalize_text("1.5") != gate.normalize_text("15")
	assert gate.normalize_text("Semi-Conductor!") == "semi conductor"


@check("gate.verdict-comes-from-the-quotes")
def _():
	sup, con = quote(), quote(url="https://b.test/q", publisher="Beta", stance="contradicts")
	for quotes, want in (((sup,), "true"), ((con,), "untrue"), ((sup, con), "disputed"), ((), "not-found"), ((press(1),), "not-found"), ((press(1), press(2)), "true")):
		assert gate.verdict(fact(*quotes), GENERAL) == want, (quotes, want, gate.verdict(fact(*quotes), GENERAL))


# Each constraint of the source rule: the dict it sits in, a fact it alone rejects, and the context.
CLASSICAL = gate.Context(mode="learn", rules="music/classical", input="", question="")
VERIFY = gate.Context(mode="verify", rules="general", input="https://v.test/talk", question="")
SOURCE_RULES = {
	"unverified": (gate.EXCLUDED, fact(quote(found=False)), GENERAL),
	"proves-nothing": (gate.EXCLUDED, fact(quote(url="https://en.wikipedia.org/wiki/Transistor")), GENERAL),
	"banned-host": (gate.EXCLUDED, fact(quote(url="https://open.spotify.com/x")), CLASSICAL),
	"own-input": (gate.EXCLUDED, fact(quote(url="https://v.test/talk")), VERIFY),
	"weak-kind": (gate.WEAK, fact(press(1, kind="blog"), press(2, kind="forum")), GENERAL),
	"second-source": (gate.NEEDS, fact(press(1)), GENERAL),
	"publisher": (gate.LINKS, fact(press(1, publisher="Reuters"), press(2, publisher="Reuters")), GENERAL),
	"url": (gate.LINKS, fact(press(1, publisher="A"), press(1, publisher="B")), GENERAL),
	"link": (gate.LINKS, fact(press(1, publisher="Reuters"), press(2, link="reuters")), GENERAL),
	"length-needs-two": (gate.LENGTH, fact(quote(), statement="The symphony lasts 35:20."), CLASSICAL),
}


@check("gate.source-rule-mutation")
def _():
	registered = {*gate.EXCLUDED, *gate.WEAK, *gate.NEEDS, *gate.LINKS, *gate.LENGTH}
	assert set(SOURCE_RULES) == registered, set(SOURCE_RULES) ^ registered
	for name, (registry, bad, context) in SOURCE_RULES.items():
		assert gate.verdict(bad, context) == "not-found", name
		with removed(registry, name):
			assert gate.verdict(bad, context) == "true", f"{name}: the bad sample must pass without its rule"
	assert gate.verdict(fact(quote()), GENERAL) == "true"
	assert gate.verdict(fact(press(1), press(2), statement="The symphony lasts 35:20."), CLASSICAL) == "true"
	assert gate.verdict(fact(quote(), statement="The symphony lasts 35:20."), GENERAL) == "true", "the timing rule is a music rule"


@check("gate.quote-rules-mutation")
def _():
	good = {"quote": "a gate has three terminals", "url": "https://a.test/p", "publisher": "Alpha", "kind": "official-data", "stance": "supports"}
	bad = {
		"quote-length": {"quote": " ".join(["word"] * 26)},
		"quote-present": {"quote": "  "},
		"url-present": {"url": ""},
		"publisher-present": {"publisher": ""},
		"kind-known": {"kind": "newspaper"},
		"stance-known": {"stance": "maybe"},
	}
	assert set(bad) == set(gate.QUOTE_RULES), set(bad) ^ set(gate.QUOTE_RULES)
	assert gate.quote_problems(good) == []
	assert gate.quote_problems({**good, "quote": " ".join(["word"] * 25)}) == []
	for name, change in bad.items():
		assert gate.quote_problems({**good, **change}), name
		with removed(gate.QUOTE_RULES, name):
			assert gate.quote_problems({**good, **change}) == [], name


# ---------------------------------------------------------------- gate: items


def item(text="A gate has three terminals.", facts=("f1",), **extra):
	return gate.Item(text=text, facts=list(facts), **extra)


def judged(it, verdict="supported", words="three terminals", says_who=False):
	return {"verdict": verdict, "words": words, "says_who": says_who, "signature": gate.signature(it)}


def view(items, *, facts=None, verdicts=None, context=GENERAL, unexplained=None, picks=(), plan_words=("transistor", "basics")):
	facts = [fact(quote())] if facts is None else facts
	marks = {iid: judged(it, *(("supported",) if it.facts else ("no-fact", ""))) for iid, it in items.items()}
	for iid, change in (verdicts or {}).items():
		if change is None:
			del marks[iid]
		else:
			marks[iid] = {**marks[iid], **change}
	return gate.View(context=context, items=items, facts={f["id"]: f for f in facts}, judged=marks, unexplained=unexplained or {}, picks=[list(p) for p in picks], plan_words=set(plan_words))


def one(it, **kw):
	return view({"i1": it}, **kw)


UNTRUE = fact(quote(stance="contradicts", words="it never had three terminals"), fid="f2", statement="It had three terminals.")
PICKS = gate.Context(mode="recommend", rules="music/classical", input="", question="deep cuts")
# Each item rule: a view that passes every rule, and one that breaks this rule alone.
ITEM_RULES = {
	"fact-or-no-fact": (one(item("It is small.", ())), one(item("It is small.", ()), verdicts={"i1": {"verdict": "supported"}})),
	"factless-digit": (one(item("It has a few legs.", ())), one(item("It has 3 legs.", ()))),
	"factless-quotation": (one(item("It's called a switch.", ())), one(item('It is called a "switch".', ()))),
	"factless-capital": (one(item("So the Transistor switches.", ())), one(item("So the Shockley switches.", ()))),
	"label-names": (
		view({"i1": item("Terminals", (), label=True, section="a"), "i2": item(section="a")}),
		view({"i1": item("Life of Shockley", (), label=True, section="a"), "i2": item(section="a")}),
	),
	"facts-exist": (one(item()), one(item(facts=("f1", "f9")))),
	"source-rule": (one(item()), one(item(), facts=[fact(press(1))])),
	"attributed-source": (
		one(item("Alpha says it has three terminals.", attributed=True), facts=[fact(press(1))], verdicts={"i1": {"says_who": True}}),
		one(item("It has three terminals.", attributed=True), facts=[fact(press(1))]),
	),
	"checker-verdict": (one(item()), one(item(), verdicts={"i1": {"verdict": "wider"}})),
	"exact-text": (one(item()), one(item(), verdicts={"i1": {"signature": "of another text"}})),
	"words-in-quote": (one(item()), one(item(), verdicts={"i1": {"words": "four terminals"}})),
	"box-verdict": (
		view({"i1": item("It never had three.", ("f2",), box="errata")}, facts=[UNTRUE], verdicts={"i1": {"words": "never had three terminals"}}),
		view({"i1": item("It had three.", ("f2",))}, facts=[fact(quote(), quote(stance="contradicts", url="https://b.test/q", publisher="Beta"), fid="f2")]),
	),
	"unexplained-term": (one(item()), one(item(), unexplained={"i1": ["doping"]})),
	"ban": (
		view({"i1": item("Louis Glass: Symphony 5", (), label=True), "i2": item()}, context=PICKS, picks=[["i1", "i2"]], plan_words=("louis", "glass", "symphony", "5")),
		view({"i1": item("Johannes Brahms: Symphony 4", (), label=True), "i2": item()}, context=PICKS, picks=[["i1", "i2"]], plan_words=("johannes", "brahms", "symphony", "4")),
	),
}


@check("gate.item-rules-mutation")
def _():
	assert set(ITEM_RULES) == set(gate.RULES), set(ITEM_RULES) ^ set(gate.RULES)
	for name, (good, bad) in ITEM_RULES.items():
		assert gate.violations(good) == {}, (name, gate.violations(good))
		assert gate.violations(bad), name
		with removed(gate.RULES, name):
			assert gate.violations(bad) == {}, (name, "another rule also rejects the bad sample", gate.violations(bad))


@check("gate.unjudged-item-fails")
def _():
	assert gate.violations(one(item(), verdicts={"i1": None}))


@check("gate.errata-words-must-contradict")
def _():
	both = fact(quote(words="it has three terminals"), quote(url="https://b.test/q", publisher="Beta", stance="contradicts", words="it has two"))
	debate = one(item("Sources differ on the count.", box="debate"), facts=[both], verdicts={"i1": {"words": "it has two"}})
	assert gate.violations(debate) == {}, gate.violations(debate)
	plain = fact(quote(words="it has three terminals"), quote(url="https://b.test/q", kind="blog", stance="contradicts", words="it has two"))
	assert gate.violations(one(item(), facts=[plain], verdicts={"i1": {"words": "it has two"}})), "a plain item is carried by a supporting quote"


def whole(items=("i1", "i2", "i3"), *, terms=("gate",)):
	rows = {"i1": item("Basics", (), label=True), "i2": item(), "i3": item("A gate is one of the three terminals.", explains="gate")}
	return gate.Whole(mode="learn", items={i: rows[i] for i in items}, title="i1", answer="i2", terms=list(terms), content=["i3"])


CHAPTER_RULES = {
	"title-kept": (whole(), whole(("i2", "i3"))),
	"answer-kept": (whole(), whole(("i1", "i3"))),
	"term-kept": (whole(), whole(terms=("gate", "drain"))),
	"items-kept": (whole(), whole(("i1", "i2"), terms=())),
}


@check("gate.chapter-rules-mutation")
def _():
	assert set(CHAPTER_RULES) == set(gate.CHAPTER_RULES)
	for name, (good, bad) in CHAPTER_RULES.items():
		assert gate.losses(good) == [], (name, gate.losses(good))
		assert gate.losses(bad), name
		with removed(gate.CHAPTER_RULES, name):
			assert gate.losses(bad) == [], (name, gate.losses(bad))


PAGE_RULES = {
	"chapters-present": ({"planned": [1, 2], "finished": [1, 2]}, {"planned": [1, 2], "finished": [1]}),
	"quotes-on-page": ({"quotes": [{"url": "https://a.test", "quote": "x", "gone": ""}]}, {"quotes": [{"url": "https://a.test", "quote": "x", "gone": "the quote is gone"}]}),
	"doi-retracted": ({"dois": [{"url": "https://a.test", "doi": "10.1/x", "state": "clear"}]}, {"dois": [{"url": "https://a.test", "doi": "10.1/x", "state": "retracted"}]}),
}


@check("gate.page-rules-mutation")
def _():
	assert set(PAGE_RULES) == set(gate.PAGE_RULES)
	for name, (good, bad) in PAGE_RULES.items():
		assert gate.page_problems(good) == [], name
		assert gate.page_problems(bad), name
		with removed(gate.PAGE_RULES, name):
			assert gate.page_problems(bad) == [], name


@check("gate.banned-pick-fact-and-allow")
def _():
	brahms = fact(quote(), statement="Brahms wrote four symphonies.", pick="Brahms: Symphony 4")
	assert gate.banned_pick(brahms, PICKS)
	assert not gate.banned_pick(brahms, PICKS._replace(question="deep cuts, allow Brahms this once"))
	assert gate.banned_pick(fact(statement="A baroque suite.", pick="Anon: Suite"), PICKS)
	assert not gate.banned_pick(fact(statement="Glass wrote it.", pick="Louis Glass: Symphony 5"), PICKS)
	assert not gate.banned_pick(brahms, GENERAL), "picks exist in recommend mode only"


# ---------------------------------------------------------------- chapters and plan

S = {"text": "One.", "facts": ["f1"]}
BODIES = {
	"concept": {"sections": [{"heading": "H", "items": [S]}]},
	"glossary": {"entries": [{"term": "gate", "items": [S]}]},
	"qa": {"items": [{"question": "What?", "answer": [S]}]},
	"table": {"columns": ["Name", "Use"], "rows": [["Gate", S], ["Drain", S]]},
	"decision-tree": {"root": {"question": "On?", "branches": [{"label": "yes", "node": {"outcome": S}}, {"label": "no", "node": {"outcome": S}}]}},
	"steps": {"steps": [S, S]},
	"timeline": {"events": [{"when": "1947", "item": S}]},
	"cause-effect": {"chain": [S, S]},
	"cheat-sheet": {"cells": [{"label": "Gate", "item": S}]},
	"diagram": {"nodes": [{"id": "a", "label": "Gate"}, {"id": "b", "label": "Drain"}], "edges": [{"from": "a", "to": "b", "label": "drives"}], "caption": S},
}


def sample_chapter(layout="concept", body=None, **extra):
	return {"title": "Basics", "answer": {"text": "It switches.", "facts": ["f1"]}, "layout": layout, "body": BODIES[layout] if body is None else body, **extra}


def built_chapter(layout, body=None, **extra):
	mode = "learn" if layout in chapter.LAYOUTS["learn"] else "rules"
	built, problems = chapter.build(sample_chapter(layout, body, **extra), mode, titled=True)
	assert not problems, (layout, problems)
	return built


@check("chapter.every-layout-gives-every-visible-text-an-id")
def _():
	assert set(BODIES) == set(chapter.LAYOUTS["learn"]) | set(chapter.LAYOUTS["rules"])
	for layout in BODIES:
		built = built_chapter(layout)
		assert sorted(chapter.refs(built.tree)) == sorted(built.items), layout
		texts = [it.text for it in built.items.values()]
		assert "Basics" in texts and "It switches." in texts and "One." in texts, (layout, texts)
		assert built.items[built.tree["title"]].label and chapter.content(built)
		assert chapter.lesson_body(built.tree, built.items, "1")["body"], layout
	labels = lambda layout: sorted(it.text for it in built_chapter(layout).items.values() if it.label)
	assert labels("table") == ["Basics", "Drain", "Gate", "Name", "Use"], labels("table")
	assert labels("decision-tree") == ["Basics", "On?", "no", "yes"], labels("decision-tree")
	untitled, problems = chapter.build(sample_chapter(), "learn", titled=False)
	assert not problems and untitled.tree["title"] is None and "Basics" not in [i.text for i in untitled.items.values()]
	check_, problems = chapter.build({"title": "T", "explanations": {"c1": [S], "c9": [S]}}, "verify", titled=True, claims=("c1",))
	assert not problems and list(check_.tree["body"]) == ["c1"], (problems, check_.tree)


@check("chapter.shape-problems-are-named")
def _():
	for raw, mode, word in (
		({"answer": S, "layout": "concept", "body": BODIES["concept"]}, "learn", "title"),
		({"title": "T", "layout": "concept", "body": BODIES["concept"]}, "learn", "answer"),
		(sample_chapter("steps"), "learn", "layout"),
		(sample_chapter("table", {"columns": ["a", "b"], "rows": [["x"]]}), "learn", "row"),
		(sample_chapter("diagram", {"nodes": [{"id": "a", "label": "A"}], "edges": [{"from": "a", "to": "z"}], "caption": S}), "learn", "z"),
		(sample_chapter("concept", {"sections": []}), "learn", "section"),
	):
		_built, problems = chapter.build(raw, mode, titled=True)
		assert any(word in p for p in problems), (word, problems)


def pruned(layout, drop_text, body=None, **extra):
	built = built_chapter(layout, body, **extra)
	gone = {i for i, it in built.items.items() if it.text == drop_text}
	assert gone, drop_text
	tree, all_gone = chapter.prune(built.tree, gone)
	return sorted(built.items[i].text for i in all_gone), tree


@check("chapter.removal-takes-what-it-holds-up")
def _():
	a, b = {"text": "A.", "facts": ["f1"]}, {"text": "B.", "facts": ["f1"]}
	gone, _tree = pruned("table", "A.", {"columns": ["Name", "Use"], "rows": [["Gate", a], ["Drain", b]]})
	assert gone == ["A.", "Gate"], gone
	gone, tree = pruned("diagram", "Gate")
	assert gone == ["Gate", "drives"] and tree["body"]["edges"] == [], (gone, tree)
	gone, tree = pruned("decision-tree", "yes", {"root": {"question": "On?", "branches": [{"label": "yes", "node": {"outcome": a}}, {"label": "no", "node": {"outcome": b}}]}})
	assert gone == ["A.", "yes"] and len(tree["body"]["root"]["branches"]) == 1, (gone, tree)
	gone, tree = pruned("concept", "A.", {"sections": [{"heading": "H", "items": [a]}, {"heading": "K", "items": [b]}]})
	assert gone == ["A.", "H"] and len(tree["body"]["sections"]) == 1, (gone, tree)
	gone, _tree = pruned("concept", "H", {"sections": [{"heading": "H", "items": [a, b]}]})
	assert gone == ["A.", "B.", "H"], gone
	gone, tree = pruned("timeline", "A.", {"events": [{"when": "1947", "item": a}]})
	assert gone == ["1947", "A."] and tree["body"]["events"] == [], (gone, tree)
	gone, tree = pruned("concept", "A.", errata=[a], debate=[b])
	assert gone == ["A."] and tree["errata"] == [] and len(tree["debate"]) == 1, (gone, tree)


PLAN = {"topic": "transistors", "mode": "learn", "title": "Transistors", "rules": "general", "subject": "Electronics", "question": "teach me", "chapters": [{"title": "Parts", "covers": "the parts", "terms": ["gate"]}]}


@check("plan.validate")
def _():
	assert plan.problems(PLAN) == [], plan.problems(PLAN)
	for change, word in (
		({"topic": "../x"}, "slug"),
		({"mode": "teach"}, "mode"),
		({"rules": "music"}, "rules"),
		({"subject": ""}, "subject"),
		({"chapters": []}, "chapter"),
		({"mode": "verify"}, "input"),
		({"mode": "recommend"}, "music/classical"),
		({"chapters": [{"title": "Parts", "covers": "x"}]}, "terms"),
		({"chapters": [{"title": "Parts", "covers": "x", "terms": [], "lines": [5, 2]}]}, "lines"),
	):
		found = plan.problems({**copy.deepcopy(PLAN), **change})
		assert any(word in p for p in found), (change, found)
	two = {**PLAN, "mode": "recommend", "rules": "music/classical", "chapters": PLAN["chapters"] * 2}
	assert any("one chapter" in p for p in plan.problems(two))


@check("plan.fact-check-sections-cover-the-input")
def _():
	text = "one\ntwo\n\nthree"
	assert plan.uncovered(text, [{"lines": [1, 2]}, {"lines": [4, 4]}]) == []
	assert plan.uncovered(text, [{"lines": [1, 1]}, {"lines": [1, 1]}]) == [2, 4]
	assert plan.uncovered(text, [{}]) == [], "one chapter with no range reads the whole input"


@check("domains.rule-set-is-the-plans-not-a-keyword")
def _():
	general = domains.rules_block("general")
	assert "Streaming ban" not in general and "Composer ban list" not in general
	assert not hasattr(domains, "domain_for"), "no code picks a rule set from the words of a question"
	classical = domains.rules_block("music/classical")
	assert "Streaming ban" in classical and "Composer ban list" in classical
	assert domains.banned_host("https://open.spotify.com:443/x", "music/classical")
	assert not domains.banned_host("https://open.spotify.com/x", "general")
	ai = {**PLAN, "question": "explain classical AI and symbolic reasoning"}
	assert plan.problems(ai) == [] and "Composer ban list" not in domains.rules_block(ai["rules"])


# ---------------------------------------------------------------- reading

# A stand-in for `rotate.py run <vendor> --follow`: an MCP server that answers from answers.json and logs each call.
FAKE_LAUNCHER = """import json, sys
from pathlib import Path

here = Path(__file__).resolve().parent
vendor = sys.argv[2]
for line in sys.stdin:
	message = json.loads(line)
	if "id" not in message:
		continue
	result = {}
	if message["method"] == "tools/call":
		arguments = message["params"]["arguments"]
		url = arguments["urls"][0]
		with open(here / "calls.jsonl", "a", encoding="utf-8") as log:
			log.write(json.dumps([vendor, message["params"]["name"], url, arguments]) + "\\n")
		answers = json.loads((here / "answers.json").read_text(encoding="utf-8"))
		queue = answers.get(vendor, {}).get(url) or [[True, "Error fetching " + url]]
		failed, text = queue[0]
		if len(queue) > 1:
			answers[vendor][url] = queue[1:]
			(here / "answers.json").write_text(json.dumps(answers), encoding="utf-8")
		result = {"isError": failed, "content": [{"type": "text", "text": text}]}
	print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)
"""


def exa(url, body, title="A page"):
	return [False, f"# {title}\nURL: {url}\nAuthor: someone\n\n{body}"]


def tavily(url, body, title="A page"):
	return [False, f"Detailed Results:\n\nTitle: {title}\nURL: {url}\nContent: undefined\nRaw Content: {body}"]


FILLER = " ".join(["Further plain text about switching and current in small devices."] * 6)


def html(body):
	return f"<html><head><title>page</title></head><body><p>{body}</p><p>{FILLER}</p></body></html>"


class Web:
	"""Fake direct fetches and fake vendor readers. A page is HTML text, bytes, a status or a response."""

	def __init__(self, root, pages=None, answers=None):
		self.root = Path(root)
		self.pages = pages or {}
		self.fetched = []
		self.launcher = self.root / "rotate.py"
		self.launcher.write_text(FAKE_LAUNCHER, encoding="utf-8")
		self.answer(answers or {})

	def answer(self, answers):
		(self.root / "answers.json").write_text(json.dumps(answers), encoding="utf-8")

	def get(self, url, max_body=None):
		self.fetched.append(url)
		page = self.pages.get(url, 403)
		if isinstance(page, fetch.HttpResponse):
			return page
		if isinstance(page, int):
			return fetch.HttpResponse(page, final=url)
		kind = "application/pdf" if isinstance(page, bytes) and page.startswith(b"%PDF") else "text/html"
		return fetch.HttpResponse(200, page if isinstance(page, bytes) else page.encode("utf-8"), kind, final=url)

	def calls(self):
		log = self.root / "calls.jsonl"
		return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []

	@contextlib.contextmanager
	def reader(self, store="sources", **kw):
		reader = fetch.Reader(self.root / store, **{"launcher": self.launcher, "http_get": self.get, **kw})
		try:
			yield reader
		finally:
			reader.close()


@contextlib.contextmanager
def temp():
	with tempfile.TemporaryDirectory(prefix="rr-selfcheck-", ignore_cleanup_errors=True) as tmp:
		yield Path(tmp)


QUOTE = "the gate has three terminals"


@check("read.own-fetch-first-then-exa-then-tavily")
def _():
	a, b, c = "https://a.test/p", "https://b.test/p", "https://c.test/p"
	with temp() as tmp:
		web = Web(tmp, {a: html(f"Here {QUOTE} in all."), c: html("Nothing of the kind.")}, {"exa": {b: [exa(b, f"Here {QUOTE}.")], c: [exa(c, "Other words.")]}, "tavily": {c: [tavily(c, f"And {QUOTE} indeed.")]}})
		with web.reader() as reader:
			assert reader.read(a, [QUOTE]).locate(QUOTE) == ("direct", "")
			assert web.calls() == [], "a page the script reads itself needs no vendor"
			assert reader.read(b, [QUOTE]).locate(QUOTE)[0] == "exa"
			assert reader.read(c, [QUOTE]).locate(QUOTE)[0] == "tavily"
		calls = web.calls()
		assert [(v, t, u) for v, t, u, _ in calls] == [("exa", "web_fetch_exa", b), ("exa", "web_fetch_exa", c), ("tavily", "tavily_extract", c)], calls
		assert calls[0][3]["maxCharacters"] == fetch.LONG_TEXT and calls[2][3]["extract_depth"] == "advanced"
		page = fetch.Reader(tmp / "sources").page(b)
		assert page.locate(QUOTE) and page.record["routes"]["direct"] == {"ok": False, "error": "direct fetch: HTTP 403"}


@check("read.a-quote-matches-the-page-never-the-reader's-header")
def _():
	url, title = "https://a.test/p", "Seven Hidden Words Only In The Title"
	with temp() as tmp:
		web = Web(tmp, {}, {"exa": {url: [exa(url, FILLER, title)]}, "tavily": {url: [tavily(url, FILLER, title)]}})
		with web.reader() as reader:
			page = reader.read(url, [title, "someone", url])
		assert page.read and not any(page.locate(q) for q in (title, "someone", "Detailed Results", "Raw Content")), page.texts


@check("read.a-route-is-tried-once-until-retried")
def _():
	url = "https://a.test/p"
	with temp() as tmp:
		web = Web(tmp, {}, {"exa": {url: [exa(url, FILLER)]}, "tavily": {url: [[True, "Tavily API error: down"]]}})
		with web.reader() as reader:
			page = reader.read(url, [QUOTE])
			assert not page.locate(QUOTE) and "Tavily API error: down" in page.why() and "HTTP 403" in page.why(), page.why()
			reader.read(url, [QUOTE])
			assert len(web.calls()) == 2 and len(web.fetched) == 1, (web.calls(), web.fetched)
			web.answer({"tavily": {url: [tavily(url, f"Now {QUOTE}.")]}})
			reader.forget_failures()
			assert reader.read(url, [QUOTE]).locate(QUOTE)[0] == "tavily"


@check("read.rotated-key-retries-once-spent-moves-on")
def _():
	a, b, c = "https://a.test/p", "https://b.test/p", "https://c.test/p"
	spent = [True, "all exa keys spent; first resets unknown"]
	with temp() as tmp:
		web = Web(tmp, {}, {"exa": {a: [[True, "key rotated; retry once"], exa(a, f"So {QUOTE}.")], b: [spent]}, "tavily": {b: [tavily(b, f"So {QUOTE}.")], c: [tavily(c, f"So {QUOTE}.")]}})
		with web.reader() as reader:
			assert reader.read(a, [QUOTE]).locate(QUOTE)[0] == "exa"
			assert reader.read(b, [QUOTE]).locate(QUOTE)[0] == "tavily"
			assert "all exa keys spent" in reader.read(c, [QUOTE]).record["routes"]["exa"]["error"]
		assert [(v, u) for v, _t, u, _a in web.calls()] == [("exa", a), ("exa", a), ("exa", b), ("tavily", b), ("tavily", c)], web.calls()


@check("read.pdf-goes-to-the-readers-not-the-html-reader")
def _():
	named, typed = "https://a.test/paper.pdf", "https://a.test/pdf/1706"
	with temp() as tmp:
		web = Web(tmp, {named: b"%PDF-1.7 one", typed: b"%PDF-1.7 two"}, {"exa": {named: [exa(named, f"Here {QUOTE}.")], typed: [exa(typed, f"Here {QUOTE}.")]}})
		with web.reader() as reader:
			for url in (named, typed):
				page = reader.read(url, [QUOTE])
				assert page.locate(QUOTE)[0] == "exa" and page.record["kind"] == "pdf" and list(page.record["routes"]) == ["exa"], page.record
				assert page.record["digest"], "the file's hash says at publishing whether it changed"


# What both vendors returned for a scanned paper with a typed cover note: the note alone, and no error.
COVER_URL = "https://www.cs.utexas.edu/~EWD/ewd02xx/EWD215.PDF"
COVER_NOTE = "# Copyright Notice\n\nThe following manuscript EWD 215: A Case against the GO TO Statement was published as a letter entitled Go-to statement considered harmful in Commun. ACM 11 (1968), 3: 147-148. It is reproduced here by permission."
COVER_ANSWERS = {
	"exa": {COVER_URL: [[False, f"# Copyright Notice\nURL: {COVER_URL}\nAuthor: speed8\n\n## {COVER_NOTE[2:]}"]]},
	"tavily": {COVER_URL: [[False, f"Detailed Results:\n\nTitle: ewd215\nURL: {COVER_URL}\nContent: undefined\nRaw Content: {COVER_NOTE}"]]},
}


@check("read.a-silent-partial-read-of-a-scan-never-becomes-a-citation")
def _():
	wanted = "the go to statement should be abolished"
	with temp() as tmp:
		web = Web(tmp, {COVER_URL: b"%PDF-1.3 scan"}, COVER_ANSWERS)
		with web.reader() as reader:
			page = reader.read(COVER_URL, [wanted])
	assert list(page.record["routes"]) == ["exa", "tavily"] and page.read, "both answered without an error"
	assert page.locate(wanted) is None and "may be a scan" in page.why() and "cs.utexas.edu" in COVER_URL, page.why()
	claimed = fact(quote(url=COVER_URL, kind="original-document", words=wanted, found=bool(page.locate(wanted))))
	assert gate.verdict(claimed, GENERAL) == "not-found"
	with removed(gate.EXCLUDED, "unverified"):
		assert gate.verdict(claimed, GENERAL) == "true", "without the exact-quote check the cover note would pass for the paper"


@check("read.files-on-disk")
def _():
	with temp() as tmp:
		note, pdf, subs, other = tmp / "note.txt", tmp / "paper.pdf", tmp / "talk.vtt", tmp / "other.txt"
		note.write_text(f"Pasted: {QUOTE}.", encoding="utf-8")
		pdf.write_bytes(b"%PDF-1.7")
		subs.write_text("WEBVTT\n\n00:01:05.000 --> 00:01:09.000\n" + QUOTE + "\n", encoding="utf-8")
		other.write_text(QUOTE, encoding="utf-8")
		with Web(tmp).reader(local=[str(note), str(pdf), str(subs)]) as reader:
			assert reader.read(str(note), [QUOTE]).locate(QUOTE) == ("file", "")
			assert reader.read(str(subs), [QUOTE]).locate(QUOTE) == ("file", "01:05")
			refused = reader.read(str(pdf), [QUOTE])
			assert not refused.read and "web link" in refused.why(), refused.why()
			assert not reader.read(str(other), [QUOTE]).read, "only the owner's own input is read from disk"


class Programs:
	"""Fake yt-dlp and whisper-ctranslate2, recording each call."""

	def __init__(self, info, *, captions="", heard="", fail="", missing=()):
		self.info, self.captions, self.heard, self.fail, self.missing = info, captions, heard, fail, missing
		self.ran = []

	def which(self, name):
		return None if name in self.missing else f"/bin/{name}"

	def run(self, args, **kw):
		self.ran.append((args, kw))
		done = lambda out="", code=0, err="": subprocess.CompletedProcess(args, code, out, err)
		if self.fail:
			return done(code=1, err=self.fail)
		if "whisper" in args[0]:
			assert not any(Path(kw["cwd"]).iterdir()), "whisper reads a folder named like the model as the model"
			out = Path(args[args.index("--output_dir") + 1])
			assert out.name != fetch.MODEL
			(out / "audio.txt").write_text(self.heard, encoding="utf-8")
		elif "--dump-single-json" in args:
			return done(json.dumps(self.info))
		else:
			template = Path(args[args.index("-o") + 1])
			if "--skip-download" in args:
				lang = args[args.index("--sub-langs") + 1]
				(template.parent / f"subs.{lang}.vtt").write_text(self.captions, encoding="utf-8")
			else:
				(template.parent / "audio.webm").write_bytes(b"sound")
		return done()

	def reader(self, web, store="sources"):
		return web.reader(store, run_cmd=self.run, which=self.which)


VIDEO = "https://www.youtube.com/watch?v=abc"


@check("read.video-captions-in-its-own-language")
def _():
	programs = Programs({"language": "hi", "duration": 65, "automatic_captions": {"en": [], "hi-orig": []}, "subtitles": {}}, captions=f"WEBVTT\n\n00:00:05.000 --> 00:00:09.000\n{QUOTE}\n")
	with temp() as tmp, programs.reader(Web(tmp)) as reader:
		page = reader.read(VIDEO, [QUOTE])
		assert page.locate(QUOTE) == ("video", "00:05") and not page.record.get("machine") and page.record["duration"] == 65, page.record
	download = programs.ran[1][0]
	assert download[download.index("--sub-langs") + 1] == "hi-orig" and "--write-auto-subs" in download, download


@check("read.video-without-captions-is-a-machine-transcript")
def _():
	programs = Programs({"duration": 65}, heard=f"Well, {QUOTE}.")
	with temp() as tmp, programs.reader(Web(tmp)) as reader:
		page = reader.read(VIDEO, [QUOTE])
		assert page.locate(QUOTE) and page.record["machine"] is True, page.record
	whisper = programs.ran[-1][0]
	assert whisper[whisper.index("--model") + 1] == "small" and whisper[whisper.index("--compute_type") + 1] == "int8", whisper


@check("read.audio-file-by-link")
def _():
	url = "https://a.test/talk.mp3"
	programs = Programs({}, heard=f"Well, {QUOTE}.")
	with temp() as tmp:
		web = Web(tmp, {url: b"ID3 sound"})
		with programs.reader(web) as reader:
			page = reader.read(url, [QUOTE])
			assert page.locate(QUOTE) == ("media", "") and page.record["machine"] and page.record["digest"], page.record


@check("read.missing-program-setting-and-failed-video-are-named")
def _():
	with temp() as tmp:
		web = Web(tmp)
		for programs, name in ((Programs({}, missing=("yt-dlp",)), "yt-dlp"), (Programs({"duration": 1}, missing=("whisper-ctranslate2",)), "whisper-ctranslate2")):
			with programs.reader(web, name) as reader:
				try:
					reader.read(VIDEO, [QUOTE])
				except fetch.SetupError as exc:
					assert name in str(exc), exc
				else:
					raise AssertionError(f"a missing {name} must stop the run")
				assert reader.record(VIDEO) is None, "a missing program is not a failure of the page"
		with Programs({}, fail="ERROR: Private video").reader(web, "failed") as reader:
			assert "yt-dlp: ERROR: Private video" in reader.read(VIDEO, [QUOTE]).why()
		with web.reader("nolauncher", launcher=tmp / "absent.py") as reader:
			assert raises(fetch.SetupError, lambda: reader.read("https://a.test/p", [QUOTE]))
		with web.reader("none", launcher=None) as reader:
			assert "no launcher" in reader.read("https://a.test/p", [QUOTE]).why()


@check("read.empty-page-and-cut-off-download-are-named")
def _():
	empty, cut = "https://a.test/empty", "https://a.test/cut"
	with temp() as tmp:
		web = Web(tmp, {empty: "<html><body></body></html>", cut: fetch.HttpResponse(200, b"<html>half", "text/html", cut="got 10 of 900 bytes")}, {"exa": {empty: [exa(empty, "")]}})
		with web.reader() as reader:
			assert "direct fetch: empty page" in reader.read(empty, [QUOTE]).why() and "exa: empty page" in reader.read(empty).why()
			assert "cut off (got 10 of 900 bytes)" in reader.read(cut, [QUOTE]).why()

	class Short:
		status, headers = 200, {"Content-Length": "900", "Content-Type": "text/html"}

		def __enter__(self):
			return self

		def __exit__(self, *args):
			return False

		def read(self, amount=None):
			return b"0123456789"

		def geturl(self):
			return "https://a.test/cut"

	saved = urllib.request.urlopen
	urllib.request.urlopen = lambda *a, **kw: Short()
	try:
		assert fetch.default_http_get("https://a.test/cut").cut == "got 10 of 900 bytes"
		assert not fetch.http_fetch("https://a.test/cut", {}, max_body=10).cut, "a caller's own limit is not a cut download"
	finally:
		urllib.request.urlopen = saved
	assert fetch.http_fetch("file:///etc/hosts", {}).error == "UnsupportedScheme"


@check("read.refusal-pages-are-not-the-page")
def _():
	for text, why in (("Just a moment... Checking your browser before accessing.", "robot-check page"), ("Subscribe to continue reading.", "paywall"), ("404 Page not found", "soft 404"), (FILLER, None)):
		assert fetch.page_refusal(text) == why, (text, fetch.page_refusal(text))


@check("read.dois-and-retractions")
def _():
	assert fetch.dois_in("https://doi.org/10.1016/S0140-6736(97)11096-0") == ["10.1016/S0140-6736(97)11096-0"]
	assert fetch.dois_in("https://x.test/doi/10.1000/abc.pdf?x=1") == ["10.1000/abc"]
	assert fetch.meta_dois(b'<meta name="citation_doi" content="10.1000/xyz.1">') == ["10.1000/xyz.1"]
	url = "https://a.test/article"
	with temp() as tmp:
		web = Web(tmp, {url: html(f"So {QUOTE}.").replace("<head>", '<head><meta content="10.1000/meta.2" name="dc.identifier">')})
		with web.reader() as reader:
			assert reader.read(url, [QUOTE]).record["dois"] == ["10.1000/meta.2"]
	record = lambda updates: fetch.HttpResponse(200, json.dumps({"message": {"updated-by": updates}}).encode("utf-8"), "application/json")
	answers = (record([{"type": "correction"}, {"type": "retraction"}]), record([{"type": "correction"}]), fetch.HttpResponse(404), fetch.HttpResponse(503), fetch.HttpResponse(0, error="URLError"))
	assert [fetch.retraction("10.1/x", lambda u, a=a: a) for a in answers] == ["retracted", "clear", "not-covered", "unreachable", "unreachable"]


@check("read.the-reader-ends-what-it-started")
def _():
	url = "https://a.test/p"
	with temp() as tmp:
		web = Web(tmp, {}, {"exa": {url: [exa(url, QUOTE)]}})
		with web.reader() as reader:
			reader.read(url, [QUOTE])
			process = reader.clients["exa"].proc
			assert process.poll() is None
		assert process.poll() is not None


def main(argv=None):
	ap = argparse.ArgumentParser(prog="rr selfcheck", description=__doc__.splitlines()[0])
	ap.add_argument("--list", action="store_true")
	ap.add_argument("-k", dest="only", default="", help="run the checks whose name holds this")
	args = ap.parse_args(argv)
	rows = [(name, fn) for name, fn in CHECKS if args.only in name]
	if args.list:
		for name, _fn in rows:
			print(name)
		return 0
	failed = 0
	started = time.monotonic()
	for name, fn in rows:
		try:
			fn()
			print(f"PASS {name}")
		except Exception as exc:  # noqa: BLE001 - every failure is reported as a FAIL line
			failed += 1
			print(f"FAIL {name}: {type(exc).__name__}: {exc}")
	print(f"\n{len(rows) - failed}/{len(rows)} checks passed in {time.monotonic() - started:.2f}s")
	return 1 if failed or not rows else 0
