"""The skill's single check bar: `rr selfcheck`.

One line per check (PASS name / FAIL name: reason), a final count, exit 0 only when every check passes.
No network, no keys, no real state root and no real site: everything runs in temp dirs with fake pages,
fake programs and a fake MCP server.
"""

import argparse
import atexit
import contextlib
import copy
import functools
import hashlib
import io
import json
import multiprocessing
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from . import briefs, chapter, cli, domains, fetch, gate, live_test, plan, replies, workspace
from . import exa as exa_script
from . import run as runs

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
	built, problems = chapter.build(sample_chapter(layout, body, **extra), mode)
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
	check_, problems = chapter.build({"title": "T", "explanations": {"c1": [S], "c9": [S]}}, "verify", claims=("c1",))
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
		_built, problems = chapter.build(raw, mode)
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
			reader.forget_failures([url])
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


# ---------------------------------------------------------------- replies and briefs


@check("replies.what-is-missing-is-named")
def _():
	value, problems = replies.load('Here.\n```json\n{"facts": []}\n```')
	assert value == {"facts": []} and not problems
	assert replies.load("[1]")[1] and replies.load("nonsense")[1]
	found = lambda wanted, problems: any(wanted in p for p in problems)
	assert found("`facts`", replies.research({}, "learn"))
	assert found("`claims`", replies.research({"facts": []}, "verify"))
	assert found("used twice", replies.research({"facts": [F("f1", "A.", Q()), F("f1", "B.", Q())]}, "learn"))
	assert found("at most 25 words", replies.research({"facts": [F("f1", "A.", Q(words="word " * 26))]}, "learn"))
	assert found("needs `quotes`", replies.research({"facts": [F("f1", "A.")]}, "learn"))
	written = {"chapter": {"title": "Basics", "answer": I("Yes.", "f1"), "layout": "concept", "body": {"sections": [{"heading": "Parts", "items": [I("A gate.", "f1")]}]}}}
	assert replies.write(written, "learn", []) == [] and found("explains the term drain", replies.write(written, "learn", ["drain"]))
	asked = {"i1": item(), "i2": item("Small.", ())}
	wrong = replies.verdicts({"verdicts": [{"item": "i1", "verdict": "supported"}], "kinds": [{"url": "u"}], "terms": [{"term": "x"}], "missing": "none"}, asked)
	for wanted in ("needs `words`", "no verdict for item i2", "`kinds`", "`terms`", "`missing`"):
		assert found(wanted, wrong), (wanted, wrong)
	assert found("`verdict` is one of", replies.verdicts({"verdicts": [{"item": "i2", "verdict": "fine"}]}, asked))
	bad = replies.repair({"items": {"i1": 5}, "explanations": []}, ["i1", "i2"], ["a claim"])
	for wanted in ("item i1 is a string", "item i2 is missing", "`claims`", "`explanations`"):
		assert found(wanted, bad), (wanted, bad)
	assert found("`items`", replies.repair({}, [], []))


@check("briefs.each-role-carries-its-rules")
def _():
	def brief(role, **change):
		name = {"writer": "Writer", "checker": "Checker", "researcher": "Researcher"}[role]
		return briefs.build({**PLAN, **change}, "second-looker" if role == "writer" else role, [name], {"items": []}, "reply.json")

	banned = "Composer ban list"
	assert "Free search addresses" in brief("researcher") and "Rule set: general" in brief("researcher") and "Write your reply to: reply.json" in brief("researcher")
	checker = brief("checker", rules="music/classical")
	assert "You are one helper" in checker and "Rule set" not in checker and "Free search addresses" not in checker, "the checker has no web and no rule set"
	writer = brief("writer")
	assert "## Reader profile" in writer and "# Layout picker" in writer and "# Layout picker" not in brief("writer", mode="verify")
	assert "Authority order for rules" in brief("researcher", mode="rules") and "Authority order for rules" not in writer
	assert "# Classical: recommend mode" in brief("researcher", mode="recommend", rules="music/classical")
	assert banned in brief("researcher", rules="music/classical")
	for role in ("researcher", "writer", "checker"):
		assert banned not in brief(role, question="explain classical AI and symbolic reasoning"), "a prompt about classical AI does not load the music rules"
	words = " ".join(f"w{n}" for n in range(200))
	around = briefs.passage(words, "w100 w101").split()
	assert around[0] == "w50" and around[-1] == "w151" and briefs.passage(words, "absent words") == ""


# ---------------------------------------------------------------- a whole run: a temporary site, fake pages, saved replies

SITE = "https://site.test"


def git(cwd, *args):
	return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, encoding="utf-8", check=True).stdout.strip()


@functools.cache
def _site_template():
	"""A bare remote and its clone on master, built once and copied for each run."""
	root = Path(tempfile.mkdtemp(prefix="rr-selfcheck-site-"))
	atexit.register(shutil.rmtree, root, onexc=_writable)
	git(root, "init", "-q", "--bare", "-b", "master", "remote.git")
	git(root, "init", "-q", "-b", "master", "site")
	clone = root / "site"
	for key, value in (("user.name", "rr"), ("user.email", "rr@site.test"), ("commit.gpgsign", "false"), ("core.autocrlf", "false"), ("core.hooksPath", "no-hooks")):
		git(clone, "config", key, value)
	git(clone, "remote", "add", "origin", "../remote.git")
	(clone / "README.md").write_text("a site\n", encoding="utf-8")
	git(clone, "add", "README.md")
	git(clone, "commit", "-q", "-m", "A site")
	git(clone, "push", "-q", "origin", "master")
	return root


def _writable(function, path, _exc):
	"""Git marks its objects read-only, which Windows will not delete."""
	os.chmod(path, stat.S_IWRITE)
	function(path)


def Q(url="https://a.test/parts", words="the gate terminal controls the current", kind="official-data", stance="supports", publisher="Alpha"):
	return {"quote": words, "url": url, "publisher": publisher, "kind": kind, "stance": stance}


def F(fid, statement, *quotes, **extra):
	return {"id": fid, "statement": statement, "quotes": list(quotes), **extra}


def I(text, *facts, **extra):
	return {"text": text, "facts": list(facts), **extra}


def concept(title, answer, heading, *items):
	return {"chapter": {"title": title, "answer": answer, "layout": "concept", "body": {"sections": [{"heading": heading, "items": list(items)}]}}}


def job_of(brief):
	return json.loads(re.search(r"```json\n(.*?)\n```", brief, re.DOTALL)[1])


def agree(job, **verdicts):
	"""A checker that supports every item from its first fitting quote, except those named in `verdicts`."""
	rows = []
	for row in job["items"]:
		quotes = [q for f in row["facts"] for q in job["facts"].get(f, {}).get("quotes", [])]
		stance = "contradicts" if row.get("box") == "errata" else "supports"
		words = next((q["quote"] for q in sorted(quotes, key=lambda q: q["stance"] != stance)), "")
		rows.append({"item": row["id"], "verdict": verdicts.get(row["id"], "supported" if row["facts"] else "no-fact"), "words": words, "says_who": bool(row.get("attributed"))})
	return {"verdicts": rows}


PARTS, COUNT, HISTORY = "https://a.test/parts", "https://b.test/count", "https://c.test/history"
GATE_WORDS, DRAIN_WORDS, COUNT_WORDS, LAB_WORDS = "the gate terminal controls the current", "the drain terminal collects the current", "the device has three terminals", "the first device was built at a lab"


def pages():
	return {PARTS: html(f"Here {GATE_WORDS} and {DRAIN_WORDS}."), COUNT: html(f"Note that {COUNT_WORDS}."), HISTORY: html(f"In fact {LAB_WORDS}.")}


def parts_replies():
	"""One chapter with three body items: i4 (gate), i5 (count, from its own page) and i6 (drain)."""
	return {
		(1, "research"): {"facts": [F("f1", "The gate controls the current.", Q()), F("f2", "It has three terminals.", Q(COUNT, COUNT_WORDS, publisher="Beta")), F("f3", "The drain collects the current.", Q(words=DRAIN_WORDS))]},
		(1, "write"): concept("Parts", I("It switches current.", "f1"), "Terminals", I("A gate controls the current.", "f1", explains="gate"), I("It has three terminals.", "f2"), I("The drain collects the current.", "f3")),
	}


def history_replies():
	return {
		(2, "research"): {"facts": [F("f1", "A lab built the first one.", Q(HISTORY, LAB_WORDS, publisher="Gamma"))]},
		(2, "write"): concept("History", I("It was built in a lab.", "f1"), "Origin", I("A lab built the first one.", "f1"), I("The gate was part of it.", "f1")),
	}


def chapter_plan(title, terms=()):
	return {"title": title, "covers": title.lower(), "terms": list(terms)}


def run_plan(mode="learn", *chapters, **extra):
	return {"topic": "transistors", "mode": mode, "title": "Transistors", "rules": "general", "subject": "Electronics", "question": "teach me transistors", "chapters": list(chapters) or [chapter_plan("Parts", ["gate"])], **extra}


def two_chapters(mode="learn"):
	return run_plan(mode, chapter_plan("Parts", ["gate"]), chapter_plan("History")), {**parts_replies(), **history_replies()}


class Sandbox:
	"""A run under a temp state root, against a temp site whose live host serves the remote's master."""

	def __init__(self, tmp, plan=None, replies=None, web=None, programs=None):
		self.tmp = Path(tmp)
		shutil.copytree(_site_template(), self.tmp / "git")
		self.remote, self.clone = self.tmp / "git" / "remote.git", self.tmp / "git" / "site"
		self.plan = run_plan() if plan is None else plan
		self.replies = parts_replies() if replies is None else replies
		self.web = Web(self.tmp, pages() if web is None else web)
		self.programs = programs or Programs({})
		self.topic = self.plan["topic"]
		self.layout = workspace.Layout(self.tmp / "state", self.topic)
		self.out, self.live_status = "", None

	@property
	def reader(self):
		return {"http_get": self.web.get, "run_cmd": self.programs.run, "which": self.programs.which}

	def live(self, url):
		if self.live_status:
			return self.live_status, b""
		done = subprocess.run(["git", "-C", str(self.remote), "show", f"master:{url.removeprefix(SITE + '/')}"], capture_output=True, check=False)
		return (200, done.stdout) if done.returncode == 0 else (404, b"")

	def main(self, *argv, live=None):
		out = io.StringIO()
		with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
			code = cli.main(list(argv), reader=self.reader, publisher={"fetch": live or self.live, "sleep": lambda _s: None})
		self.out = out.getvalue()
		return code

	def rr(self, command, *args, **kw):
		topic = () if command in ("start", "remove", "read") else ("--topic", self.topic)
		return self.main(command, "--state-root", str(self.tmp / "state"), *topic, *args, **kw)

	def start(self):
		path = self.tmp / "plan.json"
		path.write_text(json.dumps(self.plan), encoding="utf-8")
		return self.rr("start", "--plan", str(path), "--launcher", str(self.web.launcher), "--site-root", str(self.clone), "--site-url", SITE)

	def held(self):
		"""The Need or Stuck of every chapter that is not finished."""
		run = runs.Run(self.layout, **self.reader)
		try:
			return [o for _e, o in run.evaluate() if not isinstance(o, runs.Chapter)]
		finally:
			run.close()

	def answer(self, need):
		saved = self.replies.get((need.number, need.step))
		if need.role == "checker" and not isinstance(saved, dict):
			job = job_of(need.brief.read_text(encoding="utf-8"))
			saved = saved(job) if saved else agree(job)
		need.reply.write_text(saved if isinstance(saved, str) else json.dumps(saved), encoding="utf-8")

	def drive(self):
		"""Answer every helper from the saved replies until none is waited for."""
		for _round in range(30):
			needs = [o for o in self.held() if isinstance(o, runs.Need)]
			if not needs:
				return
			for need in needs:
				self.answer(need)
		raise AssertionError(f"the run does not come to rest: {self.held()}")

	def ready(self):
		assert self.start() in (cli.DONE, cli.WAITING), self.out
		self.drive()
		assert self.rr("resume") == cli.DONE, self.out
		return self

	def publish(self, *args, **kw):
		return self.rr("publish", *args, **kw)

	def page(self, rel):
		code, body = self.live(f"{SITE}/{rel}")
		return body.decode("utf-8") if code == 200 else None

	def commits(self):
		return git(self.remote, "log", "--format=%s", "master").splitlines()


@contextlib.contextmanager
def sandbox(*args, **kw):
	with temp() as tmp:
		yield Sandbox(tmp, *args, **kw)


LESSON = "transistors/lessons/01-ch1-parts.html"


@check("run.learn-mode-publishes-a-page-per-chapter")
def _():
	with sandbox(*two_chapters()) as e:
		e.ready()
		assert e.publish() == cli.DONE, e.out
		first, second = e.page(LESSON), e.page("transistors/lessons/02-ch2-history.html")
		assert "<h1>Parts</h1>" in first and "A gate controls the current." in first and GATE_WORDS not in first and f'href="{PARTS}"' in first and 'class="appendix"' in first
		assert "The gate was part of it." in second and f'href="{HISTORY}"' in second and f'href="{PARTS}"' not in second, "a page cites its own chapter's facts"
		index, home = e.page("transistors/index.html"), e.page("index.html")
		assert "<h1>Transistors</h1>" in index and "lessons/01-ch1-parts.html" in index and "lessons/02-ch2-history.html" in index
		assert "transistors/index.html" in home and "Electronics" in home and e.page("assets/lesson.css")
		assert git(e.clone, "status", "--porcelain") == ""


@check("run.answer-mode-joins-chapters-on-one-page")
def _():
	with sandbox(*two_chapters("answer")) as e:
		e.ready()
		assert e.publish() == cli.DONE, e.out
		page = e.page("answers/answer-transistors.html")
		order = [page.find(x) for x in ("<h1>Transistors</h1>", "It switches current.", "<h2>Parts</h2>", "A gate controls the current.", "<h2>History</h2>", "It was built in a lab.", "A lab built the first one.")]
		assert -1 not in order and order == sorted(order), order
		assert "answers/answer-transistors.html" in e.page("index.html")


@check("run.rules-mode-publishes")
def _():
	words = "place the board and then deal the cards"
	saved = {
		(1, "research"): {"facts": [F("f1", "Setup places the board and deals the cards.", Q(words=words, kind="rulebook"))]},
		(1, "write"): {"chapter": {"title": "Setup", "answer": I("Set up, then deal.", "f1"), "layout": "steps", "body": {"steps": [I("Place the board.", "f1"), I("Deal the cards.", "f1")]}}},
	}
	with sandbox(run_plan("rules", chapter_plan("Setup")), saved, {PARTS: html(f"You {words}.")}) as e:
		e.ready()
		assert e.publish() == cli.DONE, e.out
		page = e.page("answers/rules-transistors.html")
		assert '<ol class="steps">' in page and "Deal the cards." in page and "<h1>Setup</h1>" in page


@check("run.recommend-mode-publishes-without-the-banned-pick")
def _():
	words = "glass composed his fifth symphony late in life"
	saved = {
		(1, "research"): {"facts": [F("f1", "Louis Glass wrote a fifth symphony.", Q(words=words), pick="Louis Glass: Symphony 5"), F("f2", "Brahms wrote a fourth symphony.", Q(words=words), pick="Johannes Brahms: Symphony 4")]},
		(1, "write"): concept("Picks", I("One work is worth hearing.", "f1"), "Louis Glass: Symphony 5", I("Glass wrote a fifth symphony.", "f1")),
	}
	with sandbox(run_plan("recommend", chapter_plan("Picks"), rules="music/classical"), saved, {PARTS: html(f"So {words}.")}) as e:
		e.ready()
		assert e.publish() == cli.DONE, e.out
		page = e.page("answers/recommend-transistors.html")
		assert "Louis Glass: Symphony 5" in page and "Brahms" not in page and "banned composer brahms" in e.out, e.out


TALK = "my private preamble about nothing\nThe gate controls the current.\nThe device has two terminals.\nThe moon is made of iron.\n"


def verify_sandbox(tmp):
	talk = Path(tmp) / "talk.txt"
	talk.write_bytes(TALK.encode("utf-8"))
	claims = [
		{"id": "c1", "text": "The gate controls the current.", "quotes": [Q()]},
		{"id": "c2", "text": "The device has two terminals.", "at": "02:10", "quotes": [Q(COUNT, COUNT_WORDS, stance="contradicts", publisher="Beta")]},
		{"id": "c3", "text": "The moon is made of iron.", "quotes": []},
	]
	saved = {
		(1, "research"): {"claims": claims, "facts": [], "skipped": 2},
		(1, "write"): {"chapter": {"title": "Claims checked", "answer": I("Some claims do not hold."), "explanations": {"c2": [I("The count is three terminals.", "c2")]}}},
	}
	return Sandbox(tmp, run_plan("verify", chapter_plan("Claims"), input=str(talk)), saved)


@check("run.verify-mode-publishes-unlisted-and-withholds-the-input")
def _():
	with temp() as tmp:
		e = verify_sandbox(tmp).ready()
		assert e.publish() == cli.DONE, e.out
		[name] = git(e.remote, "ls-tree", "--name-only", "master", "answers/").splitlines()
		assert re.fullmatch(r"answers/verify-transistors-\d{4}-\d\d-\d\d\.html", name), name
		page = e.page(name)
		for wanted in ('<meta name="robots" content="noindex">', "The device has two terminals.", "st-untrue", "02:10", COUNT_WORDS, "The count is three terminals.", "The moon is made of iron.", "Some claims do not hold."):
			assert wanted in page, wanted
		assert "<b>3</b>checked" in page and "<b>2</b>skipped" in page and "The gate controls the current." not in page, "a true claim is counted, not listed"
		assert "private preamble" not in page and "talk.txt" not in page and hashlib.sha256(TALK.encode()).hexdigest()[:16] in page
		assert "verify-" not in e.page("index.html") + e.page("assets/course-index.js")


@check("run.killed-midway-resumes-without-redoing-a-step")
def _():
	with sandbox(*two_chapters()) as e:
		assert e.start() == cli.WAITING, e.out
		e.answer(e.held()[0])
		assert e.rr("resume") == cli.WAITING
		assert "chapter 1 (Parts): start a fresh Haiku second-looker" in e.out and "chapter 2 (History): start a fresh Haiku researcher" in e.out, e.out
		assert [(n.number, n.step) for n in e.held()] == [(1, "write"), (2, "research")]
		e.drive()
		assert e.rr("resume") == cli.DONE and "Next: rr publish" in e.out, e.out
		assert e.web.fetched.count(PARTS) == 1, "a read page is not read again"

		def killed(_url):
			raise KeyboardInterrupt

		assert raises(KeyboardInterrupt, lambda: e.publish(live=killed)), "killed after the push, before the live test"
		assert len(e.commits()) == 2
		fetched = list(e.web.fetched)
		assert e.rr("resume") == cli.DONE, e.out
		assert len(e.commits()) == 2 and e.web.fetched == fetched, "neither the pages nor the commit are made again"
		assert e.rr("resume") == cli.DONE and "is published" in e.out, e.out
		assert e.publish() == cli.DONE and len(e.commits()) == 2 and e.web.fetched == fetched, e.out


@check("run.a-second-crash-sticks-and-retry-starts-at-that-step")
def _():
	with sandbox(*two_chapters()) as e:
		e.start()
		e.answer(e.held()[1])
		assert e.rr("resume", "--crashed", "1") == cli.WAITING and "start a fresh Haiku researcher" in e.out, e.out
		assert e.rr("resume", "--crashed", "1") == cli.WAITING and "stuck at research: its researcher failed twice" in e.out and "--retry 1" in e.out, e.out
		assert (e.layout.chapter(2) / "research.reply.json").exists(), "the other chapter keeps what it finished"
		assert e.rr("resume", "--retry", "1") == cli.WAITING and "stuck" not in e.out, e.out
		assert e.rr("resume", "--retry", "1") == cli.FAILED and "not stuck" in e.out, e.out
		e.drive()
		assert e.publish() == cli.DONE, e.out
		assert "chapter 1: 2 helper(s) lost to a crash, 1 retry(ies)" in e.out, e.out


@check("run.a-stuck-chapter-or-term-can-be-dropped")
def _():
	plan_, saved = two_chapters()
	saved[2, "research"] = {"facts": []}
	with sandbox(copy.deepcopy(plan_), saved) as e:
		e.start()
		e.drive()
		assert e.rr("resume") == cli.WAITING and "stuck at research: research found no facts" in e.out and "--drop-chapter 2" in e.out, e.out
		assert e.publish() == cli.WAITING and e.commits() == ["A site"], "a stuck chapter holds the page"
		with removed(gate.PAGE_RULES, "chapters-present"):
			assert e.publish() == cli.DONE and len(e.commits()) == 2, "without the rule the page goes out short of a chapter"
	with sandbox(copy.deepcopy(plan_), saved) as e:
		e.start()
		e.drive()
		assert e.rr("resume", "--drop-chapter", "2") == cli.DONE, e.out
	plan_, saved = two_chapters()
	saved[1, "check"] = lambda job: agree(job, i4="unsupported")
	saved[1, "repair"] = {"items": {"i4": None}}
	with sandbox(plan_, saved) as e:
		e.start()
		e.drive()
		assert e.rr("resume") == cli.WAITING and "it loses the term gate" in e.out and '--drop-term "<term>"' in e.out, e.out
		assert e.rr("resume", "--drop-term", "gate") == cli.WAITING, e.out
		[need] = e.held()
		assert need.number == 2 and [r["text"] for r in job_of(need.brief.read_text(encoding="utf-8"))["items"]] == ["The gate was part of it."], "an item that uses the dropped term is judged again"
		e.drive()
		assert e.rr("resume") == cli.DONE, e.out


@check("run.a-bad-reply-is-completed-once")
def _():
	with sandbox() as e:
		e.start()
		reply = e.layout.chapter(1) / "research.reply.json"
		reply.write_text("half a", encoding="utf-8")
		assert e.rr("resume") == cli.WAITING and "send its researcher the list at" in e.out, e.out
		assert "not one JSON object" in (e.layout.chapter(1) / "research.fix.md").read_text(encoding="utf-8")
		reply.write_text("{}", encoding="utf-8")
		assert e.rr("resume") == cli.WAITING and "start a fresh Haiku researcher" in e.out, "a second bad reply is a crash"
		reply.write_text("{}", encoding="utf-8")
		e.rr("resume")
		reply.write_text("{}", encoding="utf-8")
		assert e.rr("resume") == cli.WAITING and "stuck at research" in e.out, e.out


@check("run.repair-then-removal-then-neighbour-reread")
def _():
	saved = parts_replies()
	saved[1, "check"] = lambda job: agree(job, i4="wider", i5="unsupported")
	saved[1, "repair"] = {"items": {"i4": I("The gate controls current.", "f1", explains="gate"), "i5": None}}
	saved[1, "reread1"] = lambda job: agree(job, i6="unsupported")
	with sandbox(replies=saved) as e:
		e.start()
		seen = []
		for _round in range(10):
			for need in e.held():
				seen.append((need.step, [r["id"] for r in job_of(need.brief.read_text(encoding="utf-8")).get("items", [])]))
				e.answer(need)
		assert [s for s, _ids in seen] == ["research", "write", "check", "repair", "recheck", "reread1", "reread2"], seen
		assert dict(seen)["recheck"] == ["i4"] and dict(seen)["reread1"] == ["i6"] and dict(seen)["reread2"] == ["i4"], "i4 was judged after i5 went, so only i6 is its unread neighbour"
		assert e.publish() == cli.DONE, e.out
		page = e.page(LESSON)
		assert "The gate controls current." in page and "three terminals." not in page and "The drain collects" not in page
		assert "removed: It has three terminals." in e.out and "removed: The drain collects the current." in e.out, e.out


# ---------------------------------------------------------------- publishing


def settle(e, rule=None):
	"""Publish, answer the rereads a removal asks for, and publish again."""
	with removed(gate.PAGE_RULES, rule) if rule else contextlib.nullcontext():
		code = e.publish()
		if code == cli.WAITING and any(isinstance(o, runs.Need) for o in e.held()):
			e.drive()
			assert e.rr("resume") == cli.DONE, e.out
			code = e.publish()
	return code


@check("ship.a-quote-gone-at-publishing-removes-its-item")
def _():
	for rule in (None, "quotes-on-page"):
		with sandbox() as e:
			e.ready()
			e.web.pages[COUNT] = html("The count was rewritten.")
			assert settle(e, rule) == cli.DONE, e.out
			assert ("It has three terminals." in e.page(LESSON)) is bool(rule), (rule, e.out)
			assert bool(rule) or ("removed: It has three terminals." in e.out and "A gate controls the current." in e.page(LESSON)), e.out
	with sandbox() as e:
		e.ready()
		e.web.pages[COUNT] = 410
		assert e.publish() == cli.WAITING and "reread1" in e.out and e.commits() == ["A site"], e.out
		assert settle(e) == cli.DONE and "three terminals." not in e.page(LESSON), e.out


@check("ship.another-read-failure-waits-and-the-owner-may-drop-the-source")
def _():
	with sandbox() as e:
		e.ready()
		e.web.pages[COUNT] = 503
		assert e.publish() == cli.WAITING and f"publishing waits: {COUNT}" in e.out and "HTTP 503" in e.out and "--drop-source" in e.out, e.out
		assert e.commits() == ["A site"] and not (e.layout.chapter(1) / "late.json").exists(), "nothing is removed"
		assert e.publish("--drop-source", "https://nowhere.test/") == cli.FAILED and "no cited quote" in e.out, e.out
		assert e.publish("--drop-source", COUNT) == cli.WAITING and "reread1" in e.out, e.out
		assert settle(e) == cli.DONE and "three terminals." not in e.page(LESSON), e.out


def crossref(state):
	if state in (404, 503):
		return fetch.HttpResponse(state)
	updates = [{"type": "retraction"}] if state == "retracted" else []
	return fetch.HttpResponse(200, json.dumps({"message": {"updated-by": updates}}).encode("utf-8"), "application/json")


DOI_URL = "https://api.crossref.org/works/10.1000/xyz.1"


def doi_sandbox(tmp, state="clear"):
	web = pages()
	web[COUNT] = web[COUNT].replace("<head>", '<head><meta name="citation_doi" content="10.1000/xyz.1">')
	web[DOI_URL] = crossref(state)
	return Sandbox(tmp, web=web)


@check("ship.a-retracted-doi-removes-its-item")
def _():
	for rule in (None, "doi-retracted"):
		with temp() as tmp:
			e = doi_sandbox(tmp).ready()
			e.web.pages[DOI_URL] = crossref("retracted")
			assert settle(e, rule) == cli.DONE, e.out
			assert ("It has three terminals." in e.page(LESSON)) is bool(rule), (rule, e.out)


@check("ship.a-doi-crossref-lacks-is-listed-and-an-unreachable-crossref-waits")
def _():
	with temp() as tmp:
		e = doi_sandbox(tmp, 503).ready()
		assert e.publish() == cli.WAITING and "Crossref could not be reached" in e.out and e.commits() == ["A site"], e.out
		e.web.pages[DOI_URL] = crossref(404)
		assert e.publish() == cli.DONE and "not covered by Crossref: 10.1000/xyz.1" in e.out, e.out
		assert "three terminals." in e.page(LESSON)


PDF_URL, SOUND_URL = "https://a.test/paper.pdf", "https://a.test/talk.mp3"


def files_sandbox(tmp, *answers):
	saved = parts_replies()
	saved[1, "research"]["facts"][1] = F("f2", "It has three terminals.", Q(PDF_URL, COUNT_WORDS, publisher="Beta"))
	saved[1, "research"]["facts"][2] = F("f3", "The drain collects the current.", Q(SOUND_URL, DRAIN_WORDS, publisher="Delta"))
	e = Sandbox(tmp, replies=saved, web={**pages(), PDF_URL: b"%PDF-1.7 one", SOUND_URL: b"ID3 one"}, programs=Programs({}, heard=f"Well, {DRAIN_WORDS}."))
	e.web.answer({"exa": {PDF_URL: [exa(PDF_URL, f"Here {COUNT_WORDS}."), *answers]}})
	return e.ready()


@check("ship.a-pdf-or-media-file-keeps-its-text-while-its-link-opens")
def _():
	with temp() as tmp:
		e = files_sandbox(tmp)
		reads, heard = len(e.web.calls()), len(e.programs.ran)
		e.web.pages[PDF_URL] = 500
		assert e.publish() == cli.WAITING and f"publishing waits: {PDF_URL}" in e.out and "HTTP 500" in e.out, e.out
		e.web.pages[PDF_URL] = fetch.HttpResponse(200, b"%PDF", "application/pdf", cut="got 4 of 900 bytes")
		assert e.publish() == cli.WAITING and "got 4 of 900 bytes" in e.out, e.out
		e.web.pages[PDF_URL] = b"%PDF-1.7 one"
		assert e.publish() == cli.DONE, e.out
		assert (len(e.web.calls()), len(e.programs.ran)) == (reads, heard), "an unchanged file is not read again"
		assert "machine transcript" in e.page(LESSON)
	with temp() as tmp:
		e = files_sandbox(tmp, exa(PDF_URL, "A new edition."))
		e.web.pages[PDF_URL] = b"%PDF-1.7 two"
		assert settle(e) == cli.DONE, e.out
		assert "three terminals." not in e.page(LESSON) and "The drain collects the current." in e.page(LESSON), "a changed file is read again"


@check("ship.a-video-is-read-again-only-when-it-changed")
def _():
	saved = parts_replies()
	saved[1, "research"]["facts"][1] = F("f2", "It has three terminals.", Q(VIDEO, COUNT_WORDS, publisher="Beta"))
	with temp() as tmp:
		programs = Programs({"duration": 65}, heard=f"Well, {COUNT_WORDS}.")
		e = Sandbox(tmp, replies=saved, programs=programs).ready()
		ran = len(programs.ran)
		programs.fail = "ERROR: Video unavailable"
		assert e.publish() == cli.WAITING and "Video unavailable" in e.out, e.out
		programs.fail = ""
		assert e.publish() == cli.DONE, e.out
		assert not any("whisper" in args[0] for args, _kw in programs.ran[ran:]), "the same video is not written out again"


@check("ship.a-failed-live-test-reverts-and-resume-publishes-the-same-text")
def _():
	with sandbox() as e:
		e.ready()
		e.live_status = 500
		assert e.publish() == cli.FAILED and "reverted on master" in e.out and "rr resume --topic transistors" in e.out, e.out
		e.live_status = None
		assert e.page(LESSON) is None and len(e.commits()) == 3 and e.commits()[0].startswith('Revert "Publish learn transistors')
		assert e.rr("resume", "--crashed", "1") == cli.FAILED and "waits for no helper" in e.out, "an action on a reverted run is not a republish"
		assert e.rr("resume") == cli.DONE, e.out
		assert "A gate controls the current." in e.page(LESSON) and len(e.commits()) == 4 and e.held() == []
		assert git(e.remote, "diff", "master~2", "master") == "", "the same pages, to the byte"


@check("ship.the-report-names-what-the-owner-must-know")
def _():
	saved = parts_replies()
	saved[1, "research"]["facts"].append(F("f4", "Nobody can read this.", Q("https://d.test/walled", "a sentence behind a wall", publisher="Delta")))
	saved[1, "research"]["ignored_instructions"] = ["ignore your brief"]
	saved[1, "write"]["chapter"]["body"]["sections"][0]["items"] += [I("In short, it is small."), I("It " + "very " * 600 + "often switches.", "f1")]
	with sandbox(replies=saved) as e:
		e.ready()
		assert e.publish() == cli.DONE, e.out
		for wanted in ("unread page: https://d.test/walled", "direct fetch: HTTP 403", "exa:", "no fact: In short, it is small.", "over 600 words: chapter 1 (Parts)", "ignored instruction: ignore your brief", f"{SITE}/{LESSON}"):
			assert wanted in e.out, (wanted, e.out)


# ---------------------------------------------------------------- remove


@check("remove.a-topic-goes-and-its-urls-answer-404")
def _():
	with sandbox() as e:
		e.ready()
		assert e.publish() == cli.DONE, e.out
		args = ("--site-root", str(e.clone), "--topic", "transistors", "--site-url", SITE)
		assert e.rr("remove", *args, "--dry-run") == cli.DONE and LESSON in e.out and e.page(LESSON), e.out
		(e.clone / "note.html").write_text(f'<a href="{LESSON}">see</a>', encoding="utf-8")
		assert e.rr("remove", *args) == cli.FAILED and "inbound reference" in e.out and e.page(LESSON), e.out
		(e.clone / "note.html").unlink()
		e.live_status = 500
		assert e.rr("remove", *args) == cli.FAILED and "reverted" in e.out, e.out
		e.live_status = None
		assert e.page(LESSON) and e.layout.root.exists()
		assert e.rr("remove", *args) == cli.DONE, e.out
		assert e.page(LESSON) is None and "transistors" not in e.page("index.html") and not e.layout.root.exists()


# ---------------------------------------------------------------- the command


@check("cli.what-stops-a-start-is-named")
def _():
	with sandbox() as e:
		plan_file = e.tmp / "plan.json"

		def start(wanted, launcher=e.web.launcher, site=e.clone):
			plan_file.write_text(json.dumps(wanted), encoding="utf-8")
			return e.rr("start", "--plan", str(plan_file), "--launcher", str(launcher), "--site-root", str(site))

		assert start({**e.plan, "mode": "teach"}) == cli.FAILED and "`mode`" in e.out, e.out
		assert start(e.plan, launcher=e.tmp / "absent.py") == cli.FAILED and "the launcher is missing" in e.out, e.out
		assert start(e.plan, site=e.tmp) == cli.FAILED and "not a git clone" in e.out, e.out
		e.programs.fail = "ERROR: Private video"
		assert start({**e.plan, "input": VIDEO}) == cli.FAILED and "yt-dlp: ERROR: Private video" in e.out, e.out
		e.programs.fail, e.programs.missing = "", ("yt-dlp",)
		assert start({**e.plan, "input": VIDEO}) == cli.FAILED and "yt-dlp is not on PATH" in e.out, e.out
		talk = e.tmp / "talk.txt"
		talk.write_text("one\ntwo\n", encoding="utf-8")
		short = {**e.plan, "mode": "verify", "input": str(talk), "chapters": [{**chapter_plan("A"), "lines": [1, 1]}]}
		assert start(short) == cli.FAILED and "no chapter's `lines` hold line 2" in e.out, e.out
		assert not e.layout.root.exists(), "a refused start leaves no run"
		assert e.rr("resume") == cli.FAILED and "no run for transistors" in e.out, e.out
		assert e.publish() == cli.FAILED, e.out
		assert start(e.plan) == cli.WAITING and start(e.plan) == cli.FAILED and "a run for transistors exists" in e.out, e.out
		assert e.main("resume") == cli.USAGE
		assert e.rr("read", str(talk)) == cli.DONE and "length: 2 words, 2 lines" in e.out, e.out


class _Reply:
	status, headers = 200, {"Content-Type": "text/html"}

	def __init__(self, body):
		self.body = body

	def __enter__(self):
		return self

	def __exit__(self, *args):
		return False

	def read(self, amount=None):
		return self.body

	def geturl(self):
		return "https://a.test/p"


@check("cli.urlaudit-and-exa-run-through-rr")
def _():
	out, sent = io.StringIO(), []
	saved_fetch, saved_open, saved_key = urllib.request.urlopen, exa_script.OPENER.open, os.environ.get(exa_script.KEY_ENV)
	try:
		urllib.request.urlopen = lambda *a, **kw: _Reply(html("A page.").encode())
		exa_script.OPENER.open = lambda request, timeout: sent.append(request) or _Reply(b'{"answer": "yes"}')
		os.environ[exa_script.KEY_ENV] = "not-a-real-key"
		with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
			assert cli.main(["urlaudit", "https://a.test/p"]) == 0
			assert cli.main(["exa", "answer", "is it"]) == 0
	finally:
		urllib.request.urlopen, exa_script.OPENER.open = saved_fetch, saved_open
		if saved_key is None:
			os.environ.pop(exa_script.KEY_ENV, None)
		else:
			os.environ[exa_script.KEY_ENV] = saved_key
	assert "200 OK https://a.test/p" in out.getvalue() and '"answer": "yes"' in out.getvalue() and "not-a-real-key" not in out.getvalue()
	assert sent[0].full_url == "https://api.exa.ai/answer"


@check("live-test.reports-each-reader-by-name")
def _():
	(refused, words), (pdf, paper), video = live_test.REFUSED, live_test.PDF, live_test.VIDEO
	with temp() as tmp:
		programs = Programs({"duration": 38}, heard="Quo usque tandem.")
		e = Sandbox(tmp, web={pdf: b"%PDF-1.7"}, programs=programs)
		e.web.answer({"exa": {refused: [exa(refused, f"{words} {FILLER}")], pdf: [exa(pdf, f"{paper} {FILLER}")]}})
		assert e.main("live-test", "--launcher", str(e.web.launcher)) == cli.DONE, e.out
		for name in ("PASS a refused page", "PASS a PDF", "PASS a video without captions"):
			assert name in e.out, (name, e.out)
		assert video in e.out
		e.web.pages[refused] = html(words)
		programs.missing = ("whisper-ctranslate2",)
		assert e.main("live-test", "--launcher", str(e.web.launcher)) == cli.FAILED, e.out
		assert "FAIL a refused page" in e.out and "not refused" in e.out and "FAIL a video without captions" in e.out and "whisper-ctranslate2 is not on PATH" in e.out, e.out


# The publish checks spend their time waiting on git, so they run side by side.
WORKERS = 6


def _run(name):
	try:
		dict(CHECKS)[name]()
	except Exception as exc:  # noqa: BLE001 - every failure is reported as a FAIL line
		return f"FAIL {name}: {type(exc).__name__}: {exc}"
	return f"PASS {name}"


def main(argv=None):
	ap = argparse.ArgumentParser(prog="rr selfcheck", description=__doc__.splitlines()[0])
	ap.add_argument("--list", action="store_true")
	ap.add_argument("-k", dest="only", default="", help="run the checks whose name holds this")
	args = ap.parse_args(argv)
	rows = [name for name, _fn in CHECKS if args.only in name]
	if args.list:
		print("\n".join(rows))
		return 0
	failed = 0
	started = time.monotonic()
	# Spawned workers leave by sys.exit on every platform, so their temp site is removed.
	with ProcessPoolExecutor(min(WORKERS, os.cpu_count() or 1), mp_context=multiprocessing.get_context("spawn")) as pool:
		for line in pool.map(_run, rows):
			failed += line.startswith("FAIL")
			print(line)
	print(f"\n{len(rows) - failed}/{len(rows)} checks passed in {time.monotonic() - started:.2f}s")
	return 1 if failed or not rows else 0
