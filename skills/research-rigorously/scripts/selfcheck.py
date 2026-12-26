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
import runpy
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import threading
import types
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import briefs, chapter, cli, domains, fetch, gate, live_test, mcp, plan, remove, render, replies, ship, site, workspace
from . import exa as exa_script
from . import hub as hub_script
from . import publish as publishing
from . import run as runs
from .locks import file_lock

CHECKS = []


def check(name):
	def deco(fn):
		CHECKS.append((name, fn))
		return fn

	return deco


def quiet(fn):
	"""Keep what the check's own reads tell on stderr out of the report."""

	@functools.wraps(fn)
	def run():
		with contextlib.redirect_stderr(io.StringIO()):
			fn()

	return run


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


def judged(it, facts, context, verdict="supported", words="has three terminals", says_who=False):
	return {"verdict": verdict, "words": words, "says_who": says_who, "signature": gate.signature(it, facts, context)}


def view(items, *, facts=None, verdicts=None, context=GENERAL, unexplained=None, plan_words=("transistor", "basics")):
	facts = [fact(quote())] if facts is None else facts
	by_id = {f["id"]: f for f in facts}
	marks = {iid: judged(it, by_id, context, *(("supported",) if it.facts else ("no-fact", ""))) for iid, it in items.items()}
	for iid, change in (verdicts or {}).items():
		if change is None:
			del marks[iid]
		else:
			marks[iid] = {**marks[iid], **change}
	return gate.View(context=context, items=items, facts={f["id"]: f for f in facts}, judged=marks, unexplained=unexplained or {}, plan_words=set(plan_words))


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
	"words-in-quote": (one(item()), one(item(), verdicts={"i1": {"words": "has four terminals"}})),
	"no-address": (one(item("It is a unit of km/h, i.e. a speed.", ())), one(item("see https://spam.test/buy", ()))),
	"box-verdict": (
		view({"i1": item("It never had three.", ("f2",), box="errata")}, facts=[UNTRUE], verdicts={"i1": {"words": "never had three terminals"}}),
		view({"i1": item("It had three.", ("f2",))}, facts=[fact(quote(), quote(stance="contradicts", url="https://b.test/q", publisher="Beta"), fid="f2")]),
	),
	"unexplained-term": (one(item()), one(item(), unexplained={"i1": ["doping"]})),
	"ban": (
		view({"i1": item("Louis Glass: Symphony 5", (), label=True), "i2": item()}, context=PICKS, plan_words=("louis", "glass", "symphony", "5")),
		view({"i1": item("Johannes Brahms: Symphony 4", (), label=True), "i2": item()}, context=PICKS, plan_words=("johannes", "brahms", "symphony", "4")),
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


@check("gate.every-number-in-a-label-is-in-a-fact")
def _():
	born = fact(quote(words="it was built in 1947"), statement="The device was built in 1947.")

	def labelled(text):
		return view({"i1": item(text, (), label=True, section="a"), "i2": item(section="a")}, facts=[born], verdicts={"i2": {"words": "was built in"}})

	for text in ("1947", "Since 1947", "mid-1947", "1947: the start"):
		assert gate.violations(labelled(text)) == {}, (text, gate.violations(labelled(text)))
	for text in ("1948", "mid-1948", "1948 and after", "Life of Shockley"):
		assert gate.violations(labelled(text)), text
		with removed(gate.RULES, "label-names"):
			assert gate.violations(labelled(text)) == {}, text


@check("gate.a-labels-number-keeps-its-sign-and-needs-no-separator")
def _():
	cold = fact(quote(words="it stayed cold"), statement="It was -5 degrees for 1000 days, and 2,500 nights.")

	def labelled(text):
		return gate.violations(view({"i1": item(text, (), label=True, section="a"), "i2": item(section="a")}, facts=[cold], verdicts={"i2": {"words": "it stayed cold"}}))

	for text in ("-5 degrees", "1,000 days", "2500 nights"):
		assert labelled(text) == {}, (text, labelled(text))
	for text in ("5 degrees", "-6 degrees", "100 days"):
		assert labelled(text), text


@check("gate.one-video-is-one-source")
def _():
	talk = VERIFY._replace(input="https://www.youtube.com/watch?v=aBc")
	for url in ("https://youtu.be/aBc", "https://youtu.be/aBc?si=xyz", "https://www.youtube.com/watch?v=aBc&t=130s", "https://m.youtube.com/watch?v=aBc", "https://youtube.com/shorts/aBc", "https://www.youtube.com/embed/aBc"):
		assert gate.verdict(fact(quote(url=url)), talk) == "not-found", url
	assert gate.verdict(fact(quote(url="https://youtu.be/other")), talk) == "true"
	story = VERIFY._replace(input="https://a.test/story")
	assert gate.verdict(fact(quote(url="https://a.test/story?utm_source=x&fbclid=1")), story) == "not-found"
	assert gate.verdict(fact(quote(url="https://a.test/story?id=2")), story) == "true"
	# Only on a video host do these say where to start: elsewhere they name the page.
	for name in ("t", "start", "ref"):
		assert not gate.same_page(f"https://a.test/viewtopic.php?{name}=1", f"https://a.test/viewtopic.php?{name}=2"), name
	assert gate.verdict(fact(press(1, url="https://youtu.be/q"), press(2, url="https://www.youtube.com/watch?v=q&t=5")), GENERAL) == "not-found"


SPLIT = fact(quote(), quote(url="https://b.test/q", publisher="Beta", stance="contradicts", words="it has two terminals"))


@check("gate.an-attributed-item-says-who")
def _():
	claimed = item("It has three terminals.", attributed=True)
	assert gate.violations(one(claimed, facts=[SPLIT])), "a disputed fact passed as a plain sentence"
	assert gate.violations(one(claimed, facts=[SPLIT], verdicts={"i1": {"says_who": True}})) == {}


@check("gate.no-fact-is-for-an-item-that-names-none")
def _():
	assert gate.violations(one(item("It has 99 terminals."), verdicts={"i1": {"verdict": "no-fact", "words": ""}}))


@check("gate.copied-words-are-more-than-a-word-or-two")
def _():
	for words in ("the", "three terminals"):
		assert gate.violations(one(item(), verdicts={"i1": {"words": words}})), words
	short = fact(quote(words="three terminals"))
	assert gate.violations(one(item(), facts=[short], verdicts={"i1": {"words": "three terminals"}})) == {}, "a short quote is copied whole"


@check("gate.the-ban-reaches-every-section")
def _():
	glass = item("Louis Glass: Symphony 5", (), label=True, section="sec1")
	words = ("louis", "glass", "johannes", "brahms", "symphony", "4", "5", "anchor")
	for sneaked in (item("Johannes Brahms: Symphony 4", (), label=True, section="extra1"), item("Johannes Brahms wrote a symphony.", (), section="extra1"), item("Johannes Brahms: Symphony 4", (), section="row1")):
		found = gate.violations(view({"i1": glass, "i3": sneaked}, context=PICKS, plan_words=words))
		assert any(why.startswith("ban:") for why in found.get("i3", [])), (sneaked.text, found)
	assert gate.violations(view({"i1": item("Anchor: Brahms, then deeper cuts.", ())}, context=PICKS, plan_words=words)) == {}, "the anchor line may name what was asked for"


@check("gate.an-item-holds-no-address-or-path")
def _():
	for text in ("see https://spam.test/buy", "see www.spam.test", "see spam.test/buy", "It is at C:\\Users\\me\\x.", "Read /home/me/notes.", "Read /c/Users/me/x", "See ~/.rigor today.", "It is on \\\\box\\share now."):
		found = gate.violations(one(item(text, ())))
		assert any(why.startswith("no-address:") for why in found.get("i1", [])), (text, found)
	for text in ("It is measured in km/h.", "Use TCP/IP, and/or a serial line.", "The news/home page changed."):
		assert not gate.ADDRESS.search(text), text
	# A fact-check prints a claim's statement, so it holds none either.
	stated = F("f1", "The file is at C:\\Users\\me\\notes.txt.", Q())
	assert any("file path" in p for p in replies.research({"facts": [stated]}, "learn"))


@check("gate.an-explanation-is-carried-by-the-side-that-won")
def _():
	lost = fact(quote(stance="contradicts", words="it never had three terminals"), quote(url="https://c.test/q", publisher="C", kind="blog", words="yes it had three"), fid="f2", statement="It had three terminals.")
	facts = [fact(quote()), lost]
	for words in ("never had three terminals", "the gate has three"):
		assert gate.violations(one(item("It has three.", ("f1", "f2"), box="explanation"), facts=facts, verdicts={"i1": {"words": words}})) == {}, words
	assert gate.violations(one(item("It had three.", ("f2",), box="explanation"), facts=facts, verdicts={"i1": {"words": "yes it had three"}}))


@check("gate.one-home-for-the-term-rule-and-the-course-kinds")
def _():
	assert gate.explained([item("A gate is a switch.", explains="gate"), item("It is small.", explains="drain")]) == {"gate"}
	assert plan.KINDS is site.KINDS


@check("chapter.a-fact-check-has-no-boxes")
def _():
	for box in ("debate", "errata", "extra"):
		_built, problems = chapter.build({"title": "T", "explanations": {}, box: [S]}, "verify")
		assert any(box in p for p in problems), (box, problems)


@check("render.every-item-that-names-a-fact-is-cited")
def _():
	claims = {"claims": [{"id": "1-f1", "claim": False, "status": "true", "text": "x", "anchors": [], "evidence": [{"source": "src1", "locator": "", "quote": "q", "stance": "supports"}]}]}
	sources = {"sources": [{"id": "src1", "url": "https://a.test/p", "publisher": "a.test", "tier": "T1", "status": "read"}]}
	for layout in BODIES:
		built = built_chapter(layout)
		items = {ref: it._replace(facts=["f1"]) for ref, it in built.items.items()}
		held = types.SimpleNamespace(shown=lambda items=items: items, tree=built.tree, number=1, entry={"title": "Basics"}, facts={"f1": fact(quote())}, run=types.SimpleNamespace(context=GENERAL))
		page = render.render_lesson({"topic": "t", "mode": "learn", "subject": "s", "title": "Basics", "parts": [ship._part(held)], "machine": False}, claims, sources, asset_prefix="")
		cited = len(list(chapter.refs(built.tree)))
		assert page.count('class="fn"') >= cited, (layout, page.count('class="fn"'), cited)


@check("render.a-fact-checks-answer-is-counted-from-its-verdicts")
def _():
	def page(*statuses):
		claims = [{"id": f"1-c{n}", "claim": True, "status": status, "text": "x", "anchors": [], "evidence": []} for n, status in enumerate(statuses)]
		part = {"title": "Claims", "claims": [], "body": {}, "answer": None}
		return render.render_verify({"claims": claims}, {"sources": []}, {"title": "Claims", "date": "2026-01-01", "input_ref": "x", "skipped": 0, "machine": False}, [part, part], asset_prefix="")

	said = page("true", "not-found", "untrue", "true")
	assert said.count('<p class="answer">') == 1 and '<p class="answer">4 claims were checked: 2 are true, 1 is untrue and 1 is not settled.</p>' in said, said
	assert '<p class="answer">1 claim was checked: 1 is disputed.</p>' in page("disputed")


@check("render.a-long-diagram-label-keeps-every-word")
def _():
	label = "It switches the current on and off again but only when the gate is charged"
	drawn = render.diagram_svg([{"id": "a", "label": label}], [], "t")
	assert all(f"{word}" in drawn for word in label.split()) and "charged</text>" in drawn, drawn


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
	rows = {"i2": item(), "i3": item("A gate is one of the three terminals.", explains="gate")}
	return gate.Whole(mode="learn", items={i: rows[i] for i in items if i in rows}, answer="i2", terms=list(terms), content=["i3"])


CHAPTER_RULES = {
	"answer-kept": (whole(), whole(("i3",))),
	"term-kept": (whole(), whole(terms=("gate", "drain"))),
	"items-kept": (whole(), whole(("i2",), terms=())),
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
		# The reply's own title takes the first id, as the replies on disk count, and the page never shows it.
		assert sorted(chapter.refs(built.tree)) == sorted(set(built.items) - {"i1"}) and built.items["i1"].text == "Basics", layout
		texts = [built.items[ref].text for ref in chapter.refs(built.tree)]
		assert "Basics" not in texts and "It switches." in texts and "One." in texts, (layout, texts)
		assert chapter.content(built)
		assert chapter.lesson_body(built.tree, built.items, "1", lambda _item: [])["body"], layout

	def labels(layout):
		built = built_chapter(layout)
		return sorted(built.items[ref].text for ref in chapter.refs(built.tree) if built.items[ref].label)

	assert labels("table") == ["Drain", "Gate", "Name", "Use"], labels("table")
	assert labels("decision-tree") == ["On?", "no", "yes"], labels("decision-tree")
	untitled, problems = chapter.build({"answer": S, "layout": "concept", "body": BODIES["concept"]}, "learn")
	assert not problems and untitled.tree["answer"] == "i1", "a chapter needs no title of its own"
	check_, problems = chapter.build({"title": "T", "explanations": {"c1": [S], "c9": [S]}}, "verify", claims=("c1",))
	assert not problems and list(check_.tree["body"]) == ["c1"], (problems, check_.tree)
	# A fact-check's answer is counted by the script: one in a reply only takes its id, as the replies on disk count.
	answered, problems = chapter.build({"title": "T", "answer": S, "explanations": {"c1": [S]}}, "verify", claims=("c1",))
	assert not problems and list(chapter.refs(answered.tree)) == ["i3"] and answered.items["i2"].text, (problems, answered.tree)


@check("chapter.shape-problems-are-named")
def _():
	for raw, mode, word in (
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
		result = {"isError": failed, "content": [{"type": "text", "text": block} for block in ([text] if isinstance(text, str) else text)]}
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

# No check reaches a Hub that runs on this PC: each one that needs a Hub starts a stand-in.
NO_HUB = "http://127.0.0.1:9"


@contextlib.contextmanager
def stand_in_hub(web, stream=False, down=None):
	"""A stand-in for the Hub at its own address while the block runs. A call goes on to the fake launcher, so
	answers.json and calls.jsonl serve both. `down` maps a vendor to the Hub line that refuses its connection;
	`seen` holds each request's path and headers; `plain` is what the plain route answers."""
	hub = types.SimpleNamespace(seen=[], plain=(200, {"answer": "yes"}))
	upstream, down = {}, down or {}

	class Handler(BaseHTTPRequestHandler):
		def log_message(self, *args):
			pass

		def send(self, status, body="", kind="application/json", session=None):
			data = body.encode("utf-8")
			self.send_response(status)
			self.send_header("Content-Type", kind)
			self.send_header("Content-Length", str(len(data)))
			if session:
				self.send_header("Mcp-Session-Id", session)
			self.end_headers()
			self.wfile.write(data)

		def do_GET(self):
			self.send(200, json.dumps({"name": "web-data-hub", "version": "1", "calls": 0, "faults": []}))

		def do_POST(self):
			message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
			hub.seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}))
			vendor, _, rest = self.path[1:].partition("/")
			if rest.startswith("api/"):
				return self.send(hub.plain[0], json.dumps(hub.plain[1]))
			if "id" not in message:
				return self.send(202)
			reply = {"jsonrpc": "2.0", "id": message["id"]}
			if message["method"] == "initialize":
				if vendor in down:
					reply["error"] = {"code": -32000, "message": down[vendor]}
				else:
					reply["result"] = {"protocolVersion": "2025-06-18"}
			elif self.headers.get("Mcp-Session-Id") != f"s-{vendor}":
				return self.send(404, "no session")
			else:
				if vendor not in upstream:
					upstream[vendor] = mcp.Client([sys.executable, "-I", str(web.launcher), "run", vendor])
				reply["result"] = upstream[vendor]._request(message["method"], message["params"], 30)["result"]
			body, session = json.dumps(reply), f"s-{vendor}" if message["method"] == "initialize" else None
			if stream:
				return self.send(200, f"event: message\ndata: {body}\n\n", "text/event-stream", session)
			self.send(200, body, session=session)

	server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
	threading.Thread(target=server.serve_forever, daemon=True).start()
	hub.address, saved = f"http://127.0.0.1:{server.server_address[1]}", hub_script.ADDRESS
	hub_script.ADDRESS = hub.address
	try:
		yield hub
	finally:
		hub_script.ADDRESS = saved
		server.shutdown()
		server.server_close()
		for client in upstream.values():
			client.close()


INVALID = "[Hub] exa key work is invalid. Replace it."
# The Hub's lines word for word, as its contract gives them.
RETRY_LINES = (
	"[Hub] exa key work is exhausted; now on home. This call may already have run: repeat it only if that is safe.",
	"[Hub] tavily key work is nearly empty; no other key has more. This call may already have run: repeat it only if that is safe.",
	"[Hub] apify key work is in doubt: a limit is reached although credit shows. Now on home. Retry once if that is safe.",
	"[Hub] zenrows key work is in doubt: no credit shows and a balance read is hidden. No other key has more. Retry once if that is safe.",
)
STOPPED_LINES = (
	"[Hub] no usable exa key: work exhausted, tried again 2027-01-02T00:00:00.000Z; home invalid.",
	"[Hub] no usable exa key: none is left to try.",
	"[Hub] exa is stopped: cannot read C:\\Users\\me\\.secrets\\exa.env.",
)
OTHER_LINES = (
	INVALID,
	"[Hub] the zenrows browser session ended with key work. Open a new one.",
	"[Hub] this exa job belongs to key work, which is exhausted.",
	"[Hub] exa tools cannot be listed: no key could be checked.",
)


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


@check("read.rotated-key-retries-once-exhausted-moves-on")
def _():
	a, b, c = "https://a.test/p", "https://b.test/p", "https://c.test/p"
	# The launcher's own words, which stay recognised until it is deleted.
	exhausted = [True, "all exa keys spent; first resets unknown"]
	with temp() as tmp:
		web = Web(tmp, {}, {"exa": {a: [[True, "key rotated; retry once"], exa(a, f"So {QUOTE}.")], b: [exhausted]}, "tavily": {b: [tavily(b, f"So {QUOTE}.")], c: [tavily(c, f"So {QUOTE}.")]}})
		with web.reader() as reader:
			assert reader.read(a, [QUOTE]).locate(QUOTE)[0] == "exa"
			assert reader.read(b, [QUOTE]).locate(QUOTE)[0] == "tavily"
			assert "all exa keys spent" in reader.read(c, [QUOTE]).record["routes"]["exa"]["error"]
		assert [(v, u) for v, _t, u, _a in web.calls()] == [("exa", a), ("exa", a), ("exa", b), ("tavily", b), ("tavily", c)], web.calls()


@check("hub.without-a-launcher-the-reads-go-through-the-hub")
def _():
	a, b = "https://a.test/p", "https://b.test/p"
	for stream in (False, True):
		with temp() as tmp:
			web = Web(tmp, {}, {"exa": {a: [exa(a, f"So {QUOTE}.")]}, "tavily": {b: [tavily(b, f"So {QUOTE}.")]}})
			with stand_in_hub(web, stream=stream) as hub, web.reader(launcher=None) as reader:
				assert reader.read(a, [QUOTE]).locate(QUOTE)[0] == "exa"
				assert reader.read(b, [QUOTE]).locate(QUOTE)[0] == "tavily"
				assert {path for path, _ in hub.seen} == {"/exa", "/tavily"}
				assert not any(name in headers for _, headers in hub.seen for name in ("origin", "authorization", "x-api-key"))
	with temp() as tmp:
		web = Web(tmp)
		with web.reader(launcher=None) as reader:
			assert "no launcher was given and the Hub does not answer" in reader.read(a, [QUOTE]).why()


@check("hub.its-lines-are-not-page-text-and-are-told")
def _():
	for line in (*RETRY_LINES, *STOPPED_LINES, *OTHER_LINES):
		a, b = "https://a.test/p", "https://b.test/p"
		with temp() as tmp:
			good = [False, [exa(a, f"So {QUOTE}.")[1], line]]
			web = Web(tmp, {}, {"exa": {a: [good], b: [[False, [exa(b, f"So {QUOTE}.")[1], line]]]}})
			out = io.StringIO()
			with contextlib.redirect_stderr(out), stand_in_hub(web), web.reader(launcher=None) as reader:
				page = reader.read(a, [QUOTE])
				reader.read(b, [QUOTE])
			assert page.texts["exa"].endswith(f"So {QUOTE}."), page.texts
			assert out.getvalue().count(line) == 1, out.getvalue()
	url = "https://a.test/q"
	with temp() as tmp:
		own = exa(url, f"[Hub] no usable exa key: none is left to try.\nSo {QUOTE}.")
		web = Web(tmp, {}, {"exa": {url: [own]}})
		with web.reader() as reader:
			assert "[Hub] no usable" in reader.read(url, [QUOTE]).texts["exa"], "a page may say what the Hub says"


@check("hub.a-call-that-may-have-run-or-is-in-doubt-is-made-once-more")
@quiet
def _():
	url = "https://a.test/p"
	for line in RETRY_LINES:
		with temp() as tmp:
			web = Web(tmp, {}, {"exa": {url: [[True, ["Request failed", line]], exa(url, f"So {QUOTE}.")]}})
			with stand_in_hub(web), web.reader(launcher=None) as reader:
				assert reader.read(url, [QUOTE]).locate(QUOTE)[0] == "exa", line
			assert len(web.calls()) == 2, (line, web.calls())


@check("hub.a-vendor-without-a-usable-key-is-skipped")
@quiet
def _():
	a, b = "https://a.test/p", "https://b.test/p"
	for line in STOPPED_LINES:
		with temp() as tmp:
			web = Web(tmp, {}, {"exa": {a: [[True, line]]}, "tavily": {a: [tavily(a, f"So {QUOTE}.")], b: [tavily(b, f"So {QUOTE}.")]}})
			with stand_in_hub(web), web.reader(launcher=None) as reader:
				assert reader.read(a, [QUOTE]).locate(QUOTE)[0] == "tavily"
				assert line in reader.read(b, [QUOTE]).record["routes"]["exa"]["error"]
			assert [v for v, *_ in web.calls()] == ["exa", "tavily", "tavily"], web.calls()
	with temp() as tmp:
		web = Web(tmp, {}, {"tavily": {a: [tavily(a, f"So {QUOTE}.")]}})
		with stand_in_hub(web, down={"exa": STOPPED_LINES[1]}), web.reader(launcher=None) as reader:
			page = reader.read(a, [QUOTE])
			assert page.locate(QUOTE)[0] == "tavily" and STOPPED_LINES[1] in page.record["routes"]["exa"]["error"], page.record
		# A service that is down fails its own route; a Hub that is gone stops the run.
		with web.reader("down", launcher=None) as reader:
			with stand_in_hub(web, down={"exa": "the service is down"}):
				page = reader.read(a, [QUOTE])
				assert page.locate(QUOTE)[0] == "tavily" and "the service is down" in page.record["routes"]["exa"]["error"], page.record
			assert raises(fetch.SetupError, lambda: reader.read(b, [QUOTE]))


@check("read.a-402-is-out-of-credit-only-from-the-service")
def _():
	a, b = "https://a.test/p", "https://b.test/p"
	refusals = (
		([True, "web_fetch_exa error (402): You have exceeded your credits limit."], ["exa", "tavily", "tavily"]),
		([True, "web_fetch_exa error (402): X402_PAYMENT_REQUIRED"], ["exa", "tavily", "exa"]),
		([True, "Error fetching URL(s): https://a.test/p: HTTP 402"], ["exa", "tavily", "exa"]),
	)
	for refusal, wanted in refusals:
		with temp() as tmp:
			web = Web(tmp, {a: 402, b: 402}, {"exa": {a: [refusal], b: [exa(b, f"So {QUOTE}.")]}, "tavily": {a: [tavily(a, f"So {QUOTE}.")], b: [tavily(b, f"So {QUOTE}.")]}})
			with web.reader() as reader:
				reader.read(a, [QUOTE])
				reader.read(b, [QUOTE])
			assert [v for v, *_ in web.calls()] == wanted, (refusal, web.calls())


@check("read.tavily-may-answer-in-json")
def _():
	url = "https://a.test/p"
	answered = [False, json.dumps({"results": [{"url": url, "title": "A page", "raw_content": f"So {QUOTE}."}], "failed_results": []})]
	refused = [False, json.dumps({"error": "Search failed", "status": 432, "detail": {"error": "over the limit"}})]
	with temp() as tmp:
		web = Web(tmp, {}, {"tavily": {url: [answered]}})
		with web.reader() as reader:
			assert reader.read(url, [QUOTE]).texts["tavily"] == f"So {QUOTE}."
		web.answer({"tavily": {url: [refused]}})
		with web.reader("refused") as reader:
			assert "over the limit" in reader.read(url, [QUOTE]).why()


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
	value, problems = replies.load(b'Here.\n```json\n{"facts": []}\n```')
	assert value == {"facts": []} and not problems
	assert replies.load(b"[1]")[1] and replies.load(b"nonsense")[1]
	for data in ('{"a": 1}'.encode("utf-16"), '{"a": 1}'.encode("utf-8-sig"), b"\xfe\xff" + '{"a": 1}'.encode("utf-16-be")):
		assert replies.load(data) == ({"a": 1}, []), data
	assert replies.load(b'{"a": "\xff"}')[1]
	found = lambda wanted, problems: any(wanted in p for p in problems)
	assert found("`facts`", replies.research({}, "learn"))
	assert found("`claims`", replies.research({"facts": []}, "verify"))
	assert found("used twice", replies.research({"facts": [F("f1", "A.", Q()), F("f1", "B.", Q())]}, "learn"))
	assert found("at most 25 words", replies.research({"facts": [F("f1", "A.", Q(words="word " * 26))]}, "learn"))
	assert found("needs `quotes`", replies.research({"facts": [F("f1", "A.")]}, "learn"))
	written = {"chapter": {"title": "Basics", "answer": I("Yes.", "f1"), "layout": "concept", "body": {"sections": [{"heading": "Parts", "items": [I("A gate.", "f1")]}]}}}
	assert replies.write(written, "learn", []) == [] and found("explains the term drain", replies.write(written, "learn", ["drain"]))
	asked = {"i1": item(), "i2": item("Small.", ())}
	held = {"f1": fact(quote())}
	wrong = replies.verdicts({"verdicts": [{"item": "i1", "verdict": "supported"}], "kinds": [{"url": "u"}], "terms": [{"term": "x"}], "missing": "none"}, asked, held, GENERAL)
	for wanted in ("needs `words`", "no verdict for item i2", "`kinds`", "`terms`", "`missing`"):
		assert found(wanted, wrong), (wanted, wrong)
	assert found("`verdict` is one of", replies.verdicts({"verdicts": [{"item": "i2", "verdict": "fine"}]}, asked, held, GENERAL))
	copied = {"verdicts": [{"item": "i1", "verdict": "supported", "words": "a gate has three terminals"}]}
	for claim, box, side in (("contradicts", "explanation", "a `contradicts` quote of f1"), ("contradicts", "errata", "a `contradicts` quote of f1"), ("supports", "", "a `supports` quote of f1"), ("supports", "debate", "a `supports` or `contradicts` quote of f1")):
		quotes = fact(quote(stance=claim, words="it never had three of them"))
		told = replies.verdicts(copied, {"i1": item(box=box)}, {"f1": quotes}, GENERAL)
		assert found(side, told) and found("no such quote carries the item, it is not `supported`", told), (box, told)
	bad = replies.repair({"items": {"i1": 5}, "explanations": []}, ["i1", "i2"], ["a claim"])
	for wanted in ("item i1 is a string", "item i2 is missing", "`claims`", "`explanations`"):
		assert found(wanted, bad), (wanted, bad)
	assert found("`items`", replies.repair({}, [], []))
	for wrong in (None, ["c2.1"], [{"id": "c9.1", "takes": "neither"}], [{"id": "c2.1", "takes": "denies"}]):
		told = replies.verdicts({"verdicts": [], **({} if wrong is None else {"wrong_sides": wrong})}, {}, held, GENERAL, ["c2.1"])
		assert found("`wrong_sides`", told), (wrong, told)
	assert replies.verdicts({"verdicts": [], "wrong_sides": [{"id": "c2.1", "takes": "supports"}]}, {}, held, GENERAL, ["c2.1"]) == []


@check("briefs.each-role-carries-its-rules")
def _():
	def brief(step, **change):
		return briefs.build({**PLAN, **change}, step, {"items": []}, "reply.json")

	banned = "Composer ban list"
	assert "Free search addresses" in brief("research") and "Rule set: general" in brief("research") and "Write your reply to: reply.json" in brief("research")
	checker = brief("check", rules="music/classical")
	assert "You are one helper" in checker and "Rule set" not in checker and "Free search addresses" not in checker, "the checker has no web and no rule set"
	writer = brief("write")
	assert "## Reader profile" in writer and "# Layout picker" in writer and "# Layout picker" not in brief("write", mode="verify")
	assert "Authority order for rules" in brief("research", mode="rules") and "Authority order for rules" not in writer
	assert "# Classical: recommend mode" in brief("research", mode="recommend", rules="music/classical")
	assert banned in brief("research", rules="music/classical")
	for step in ("research", "write", "check"):
		assert banned not in brief(step, question="explain classical AI and symbolic reasoning"), "a prompt about classical AI does not load the music rules"
	words = " ".join(f"w{n}" for n in range(200))
	around = briefs.passage(words, "w100 w101").split()
	assert around[0] == "w50" and around[-1] == "w151" and briefs.passage(words, "absent words") == ""


@check("briefs.every-rule-is-in-the-brief-of-the-helper-it-holds")
def _():
	for mode in plan.MODES:
		for step in ("research", "write", "check", "recheck", "reread1", "repair"):
			text = briefs.build({**PLAN, "mode": mode, "rules": "music/classical" if mode == "recommend" else "general"}, step, {"items": []}, "reply.json")
			where = (mode, step)

			def holds(*wanted, text=text, where=where):
				assert all(w in text for w in wanted), (where, [w for w in wanted if w not in text])

			holds("as UTF-8", *(f"`{kind}`" for kind in gate.KINDS))
			if briefs.role_of(step) == "checker":
				holds("`label`", "at least three words", "`words_from`", "each a string", *(f"`{verdict}`" for verdict in replies.VERDICTS))
				holds("`claims_to_confirm`", "`wrong_sides`", "`neither`", "Denying what people believed is not denying that they believed it")
				continue
			holds("holds no web address or file path")
			if step in ("write", "repair") and mode == "verify":
				holds('`chapter` is `{"explanations": {"c1": [item]}}`')
			if step == "repair":
				# A key named with no shape is filled by guessing: the whole reply is then refused.
				holds('"claims": [{"id": "c9", "text": "...", "at": "02:10", "quotes": [...]}]', "With no claim listed as missing, `claims` is `[]`")
			if step in ("write", "repair"):
				holds("A heading or label may hold a name or number", "No item holds a web address or a file path", '`"explains"`', "`not-found`", '"attributed": true')
				assert '"title": item' not in text, where
				assert ("`debate`" in text) is (mode != "verify") and ("first cell of each row" in text) is (mode != "verify"), where
				assert ("## Fact-check writer" in text) is (mode == "verify") and ("## Writer" in text) is (mode != "verify"), where
			if mode == "verify" and step == "research":
				holds("`at`", "`lines 12-15`", "`02:10-02:30`")


# ---------------------------------------------------------------- a whole run: a temporary site, fake pages, saved replies

SITE = "https://site.test"


def git(cwd, *args):
	return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, encoding="utf-8", check=True).stdout.strip()


# The site template the parent built, so that no worker builds its own.
_SHARED = []


def _share(template):
	_SHARED.append(Path(template))


# The site's generator, small. rr runs the clone's build.py and keeps no index code of its own.
BUILD = r"""import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent


def read(path):
	return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def heading(page):
	found = re.search(r"<h1[^>]*>(.*?)</h1>", read(page), re.S)
	if not found:
		sys.exit(f"no <h1>: {page.relative_to(ROOT).as_posix()}")
	return " ".join(html.unescape(found[1]).split())


def meta(page, name):
	found = re.search(rf'<meta\s+name="{name}"\s+content="([^"]*)"', read(page))
	return html.unescape(found[1]) if found else ""


def entry(page):
	return {"subject": meta(page, "subject") or "Other", "label": heading(page), "href": page.relative_to(ROOT).as_posix()}


found = [{**entry(p), "chapters": [entry(c) for c in sorted(p.parent.glob("lessons/*.html"))]} for p in sorted(ROOT.glob("[!.]*/index.html"))]
found += [entry(p) for p in sorted(ROOT.glob("answers/*.html")) if meta(p, "robots") != "noindex"]
rows = "".join(f'<p>{f["subject"]}: <a href="{f["href"]}">{html.escape(f["label"])}</a></p>\n' for f in found)
outputs = {"index.html": f"<h1>Index</h1>\n<!-- made by build.py -->\n{rows}", "assets/course-index.js": "window.COURSE_INDEX = " + json.dumps(found, indent=1) + ";\n"}
stale = [rel for rel, text in outputs.items() if not (ROOT / rel).is_file() or read(ROOT / rel) != text]
if "--check" in sys.argv:
	problems = [f"stale: {rel}" for rel in stale]
else:
	problems = []
	for rel in stale:
		(ROOT / rel).parent.mkdir(exist_ok=True)
		(ROOT / rel).write_bytes(outputs[rel].encode("utf-8"))
for page in ROOT.rglob("*.html"):
	top = page.relative_to(ROOT).parts[0]
	if top == "assets" or top.startswith("."):
		continue
	for link in re.findall(r'\s(?:href|src)="([^"#?]+)', read(page)):
		if not re.match(r"[a-z]+:|//", link) and not (page.parent / link).exists() and not link.endswith(".js"):
			problems.append(f"broken link: {page.relative_to(ROOT).as_posix()} -> {link}")
if problems:
	sys.exit("\n".join(problems))
"""

# What the checks replace, for the checks that run them as they are.
REAL_FIND, REAL_FORMAT, REAL_PYTHON = publishing.find_dprint, publishing.format_page, publishing.run_python


def build_here(cwd, script, *args):
	"""The clone's build.py run in this process: an interpreter for each build is most of a second in all."""
	argv, out = sys.argv, io.StringIO()
	sys.argv = [script, *args]
	try:
		with contextlib.redirect_stdout(out):
			runpy.run_path(str(Path(cwd) / script), run_name="__main__")
	except SystemExit as exc:
		return (1 if exc.code else 0), str(exc.code or "")
	finally:
		sys.argv = argv
	return 0, out.getvalue()


def stand_in(data, indent=b"\t"):
	"""The stand-in formatter: every line that opens a tag is indented once. The formatter's bot in
	these checks indents them further, which formatting puts back."""
	return re.sub(rb"(?m)^[ \t]*(?=<)", indent, data)


def ref(repo):
	return (repo / "refs" / "heads" / "master").read_text(encoding="utf-8").strip()


def _clone_of(e, name):
	tree = e.tmp / name
	if not tree.exists():
		git(e.tmp, "clone", "-q", "-c", "core.autocrlf=false", "-c", "user.name=bot", "-c", "user.email=bot@site.test", "-c", "maintenance.auto=false", str(e.remote), str(tree))
	else:
		git(tree, "pull", "-q", "origin", "master")
	return tree


def elsewhere(e, message, change):
	"""Someone else's commit on origin: `change(tree)` in another clone, pushed."""
	tree = _clone_of(e, "elsewhere")
	change(tree)
	git(tree, "add", "-A")
	git(tree, "commit", "-q", "-m", message)
	git(tree, "push", "-q", "origin", "master")


def bot(e):
	"""The site's workflow: it reformats what was pushed, the index files aside, and commits on top."""

	def reformat(tree):
		for page in tree.rglob("*.html"):
			if page != tree / "index.html":
				page.write_bytes(stand_in(page.read_bytes(), b"\t\t\t"))

	elsewhere(e, "style: dprint fmt", reformat)


def green(e):
	"""What the site's CI asks of master: the build is not stale, and formatting changes no page."""
	tree = _clone_of(e, "ci")
	code, said = build_here(tree, "build.py", "--check")
	assert code == 0, said
	for page in tree.rglob("*.html"):
		if page != tree / "index.html":
			assert stand_in(page.read_bytes()) == page.read_bytes(), page


@functools.cache
def _site_template():
	"""A bare remote and its clone on master, built once and copied for each run."""
	if _SHARED:
		return _SHARED[0]
	root = Path(tempfile.mkdtemp(prefix="rr-selfcheck-site-"))
	atexit.register(shutil.rmtree, root, onexc=_writable)
	git(root, "init", "-q", "--bare", "-b", "master", "remote.git")
	git(root, "init", "-q", "-b", "master", "site")
	clone = root / "site"
	# Upkeep is one more program after each commit, fetch and push, and starting programs is what takes the time.
	quiet = (("maintenance.auto", "false"), ("gc.auto", "0"), ("receive.autogc", "false"))
	for key, value in (("user.name", "rr"), ("user.email", "rr@site.test"), ("commit.gpgsign", "false"), ("core.autocrlf", "false"), ("core.hooksPath", "no-hooks"), *quiet):
		git(clone, "config", key, value)
	for key, value in quiet:
		git(root / "remote.git", "config", key, value)
	git(clone, "remote", "add", "origin", "../remote.git")
	(clone / "README.md").write_text("a site\n", encoding="utf-8")
	(clone / "build.py").write_text(BUILD, encoding="utf-8")
	(clone / "dprint.json").write_text("{}\n", encoding="utf-8")
	assert build_here(clone, "build.py")[0] == 0
	git(clone, "add", "-A")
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
	return {"verdicts": rows, **({"wrong_sides": []} if "claims_to_confirm" in job else {})}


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
		if not (self.tmp / "git").exists():
			shutil.copytree(_site_template(), self.tmp / "git")
		self.remote, self.clone = self.tmp / "git" / "remote.git", self.tmp / "git" / "site"
		self.plan = run_plan() if plan is None else plan
		self.replies = parts_replies() if replies is None else replies
		self.web = Web(self.tmp, pages() if web is None else web)
		self.programs = programs or Programs({})
		self.topic = self.plan["topic"]
		self.layout = workspace.Layout(self.tmp / "state", self.topic)
		self.out, self.live_status, self._served = "", None, {}

	@property
	def reader(self):
		return {"http_get": self.web.get, "run_cmd": self.programs.run, "which": self.programs.which}

	def live(self, url, sha=None):
		"""The remote's master, or the commit `sha`: one program for each state rather than for each page."""
		if self.live_status:
			return self.live_status, b""
		sha = sha or ref(self.remote)
		if sha not in self._served:
			done = subprocess.run(["git", "-C", str(self.remote), "-c", "core.autocrlf=false", "archive", "--format=tar", sha], capture_output=True, check=True)
			with tarfile.open(fileobj=io.BytesIO(done.stdout)) as tar:
				self._served[sha] = {m.name: tar.extractfile(m).read() for m in tar if m.isfile()}
		body = self._served[sha].get(url.removeprefix(f"{SITE}/"))
		return (404, b"") if body is None else (200, body)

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
		true = [int(re.search(r'claims-true"\s+content="(\d+)"', page).group(1)) for page in (index, first, second)]
		assert true[0] == true[1] + true[2] and min(true) > 0, f"the course's page counts every chapter: {true}"
		assert "transistors/index.html" in home and "Electronics" in home and "made by build.py" in home and e.page("assets/lesson.css")
		assert git(e.clone, "status", "--porcelain") == ""
		green(e)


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
		assert '<ol class="steps">' in page and "Deal the cards." in page and "<h1>Transistors</h1>" in page, "a page of one chapter carries the plan's title"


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


TOOL_ERROR = "ERROR: C:\\Users\\me\\AppData\\Local\\Temp\\audio.webm: unreadable"


def verify_sandbox(tmp):
	talk = Path(tmp) / "talk.txt"
	talk.write_bytes(TALK.encode("utf-8"))
	claims = [
		{"id": "c1", "text": "The gate controls the current.", "quotes": [Q()]},
		{"id": "c2", "text": "The device has two terminals.", "at": "02:10", "quotes": [Q(COUNT, COUNT_WORDS, stance="contradicts", publisher="Somebody's desktop")]},
		{"id": "c3", "text": "The moon is made of iron.", "at": "see C:\\Users\\me\\notes.txt", "quotes": []},
		{"id": "c4", "text": "A film shows it.", "quotes": [Q(VIDEO, COUNT_WORDS, publisher="Gamma")]},
	]
	saved = {
		(1, "research"): {"claims": claims, "facts": [], "skipped": 2},
		(1, "write"): {"chapter": {"title": "Claims checked", "answer": I("Some claims do not hold."), "explanations": {"c2": [I("The count is three terminals.", "c2")]}}},
	}
	return Sandbox(tmp, run_plan("verify", chapter_plan("Claims"), input=str(talk)), saved, programs=Programs({}, fail=TOOL_ERROR))


@check("run.verify-mode-publishes-unlisted-and-withholds-the-input")
def _():
	with temp() as tmp:
		e = verify_sandbox(tmp).ready()
		assert e.publish() == cli.DONE, e.out
		[name] = git(e.remote, "ls-tree", "--name-only", "master", "answers/").splitlines()
		assert re.fullmatch(r"answers/verify-transistors-\d{4}-\d\d-\d\d\.html", name), name
		page = e.page(name)
		for wanted in ('<meta name="robots" content="noindex">', "<h1>Transistors</h1>", "The device has two terminals.", "st-untrue", "02:10", COUNT_WORDS, "The count is three terminals.", "The moon is made of iron.", "4 claims were checked: 1 is true, 1 is untrue and 2 are not settled."):
			assert wanted in page, wanted
		assert "AppData" not in page and "Somebody" not in page and "notes.txt" not in page and "b.test" in page, "no tool error, helper's name for a source or free text in `at`"
		assert "the page could not be read" in page and "AppData" in e.out, e.out
		assert "<b>4</b>checked" in page and "<b>2</b>skipped" in page and "The gate controls the current." not in page, "a true claim is counted, not listed"
		assert "Some claims do not hold." not in page, "no helper writes a fact-check's answer"
		assert "private preamble" not in page and "talk.txt" not in page and hashlib.sha256(TALK.encode()).hexdigest()[:16] in page
		assert "verify-" not in e.page("index.html") + e.page("assets/course-index.js")


@check("run.killed-midway-resumes-without-redoing-a-step")
def _():
	with sandbox(*two_chapters()) as e:
		assert e.start() == cli.WAITING, e.out
		e.answer(e.held()[0])
		assert e.rr("resume") == cli.WAITING
		assert "chapter 1 (Parts) (step write): start a fresh Haiku second-looker" in e.out and "chapter 2 (History) (step research): start a fresh Haiku researcher" in e.out, e.out
		assert [(n.number, n.step) for n in e.held()] == [(1, "write"), (2, "research")]
		real = e.web.get

		def dies(url, max_body=None):
			if url == HISTORY:
				raise KeyboardInterrupt
			return real(url, max_body)

		asked = [(n.number, n.step) for n in e.held()]
		e.answer(e.held()[1])
		with patched(e.web, "get", dies):
			assert raises(KeyboardInterrupt, lambda: e.rr("resume")), "killed in the source check"
		assert asked == [(1, "write"), (2, "research")]
		e.drive()
		assert e.rr("resume") == cli.DONE and "Next: rr publish" in e.out, e.out
		assert e.web.fetched.count(PARTS) == 1, "a read page is not read again"
		with patched(e.web, "get", dies):
			assert raises(KeyboardInterrupt, lambda: e.publish()), "killed in the publish gate"
		assert e.commits() == ["A site"] and e.held() == []

		def killed(_url):
			raise KeyboardInterrupt

		assert raises(KeyboardInterrupt, lambda: e.publish(live=killed)), "killed after the push, before the live test"
		assert len(e.commits()) == 2
		fetched = list(e.web.fetched)
		assert e.rr("resume") == cli.DONE, e.out
		assert len(e.commits()) == 2 and e.web.fetched == fetched, "neither the pages nor the commit are made again"


@check("run.a-second-crash-sticks-and-retry-starts-at-that-step")
def _():
	with sandbox(*two_chapters()) as e:
		e.start()
		e.answer(e.held()[1])
		assert e.rr("resume", "--crashed", "1", "research") == cli.WAITING and "start a fresh Haiku researcher" in e.out, e.out
		assert e.rr("resume", "--crashed", "1", "research") == cli.WAITING and "stuck at research: its researcher failed twice" in e.out and "--retry 1" in e.out, e.out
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
		assert not (e.layout.chapter(1) / "reread1.brief.md").exists(), "no reread is asked for a chapter the repair left stuck"
		assert e.rr("resume", "--drop-term", "gate") == cli.WAITING, e.out
		needs = {o.number: o for o in e.held()}
		assert sorted(needs) == [1, 2] and [r["text"] for r in job_of(needs[2].brief.read_text(encoding="utf-8"))["items"]] == ["The gate was part of it."], "an item that uses the dropped term is judged again"
		e.drive()
		assert e.rr("resume") == cli.DONE, e.out
	saved = parts_replies()
	saved[1, "check"] = lambda job: agree(job, i5="unsupported")
	saved[1, "repair"] = {"items": {"i5": None}}
	saved[1, "reread1"] = lambda job: agree(job, i4="unsupported")
	with sandbox(replies=saved) as e:
		e.start()
		e.drive()
		assert e.rr("resume") == cli.WAITING and "it loses the term gate" in e.out, e.out
		assert (e.layout.chapter(1) / "reread1.brief.md").exists() and not (e.layout.chapter(1) / "reread2.brief.md").exists(), "stuck at the cut itself"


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


@check("run.an-unexplained-word-is-repaired-once-then-kept")
def _():
	def uses(job, terms, **verdicts):
		return {**agree(job, **verdicts), "terms": [{"term": term, "item": ref} for ref, term in terms.items()]}

	def old_title(job):
		# A reply on disk judges the writer's title too, as i1.
		reply = uses(job, {"i4": "terminal"}, i5="unsupported")
		reply["verdicts"].append({"item": "i1", "verdict": "wider", "words": "", "says_who": False})
		return reply

	gate_item = I("A gate controls the current.", "f1", explains="gate")
	saved = parts_replies()
	saved[1, "write"]["chapter"]["title"] = "A heading of the writer's own"
	saved[1, "check"] = old_title
	saved[1, "repair"] = {"items": {"i1": "Another of its own", "i4": gate_item, "i5": None}}
	saved[1, "recheck"] = lambda job: uses(job, {"i4": "terminal"})
	saved[1, "reread1"] = lambda job: uses(job, {"i6": "current"})
	with sandbox(replies=saved) as e:
		e.start()
		seen = []
		for _round in range(10):
			for need in e.held():
				seen.append(need.step)
				if need.role == "checker":
					rows = job_of(need.brief.read_text(encoding="utf-8"))["items"]
					assert need.step != "check" or [r["id"] for r in rows if r.get("label")] == ["i3"], "the checker is told which items are labels"
					assert "i1" not in [r["id"] for r in rows] and all(r["words_from"] == "a `supports` quote of " + r["facts"][0] for r in rows if r["facts"]), rows
				if need.step in ("check", "repair"):
					# As a run on disk holds it: the writer's title among what was asked.
					path = e.layout.chapter(1) / f"{need.step}.asked.json"
					asked = json.loads(path.read_text(encoding="utf-8"))
					path.write_text(json.dumps({**asked, "items": {**asked["items"], "i1": "0"}} if need.step == "check" else {**asked, "failed": ["i1", *asked["failed"]]}), encoding="utf-8")
				e.answer(need)
		assert seen == ["research", "write", "check", "repair", "recheck", "reread1"], seen
		assert e.publish() == cli.DONE, e.out
		page = e.page(LESSON)
		assert "A gate controls the current." in page and "The drain collects the current." in page and ">Parts</h1>" in page and "of the writer" not in page and "of its own" not in page, page
		assert "unexplained words: chapter 1 (Parts): current, terminal" in e.out and "removed: A gate" not in e.out and "removed: The drain" not in e.out, e.out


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
		assert f"{COUNT}: it was gone when the page was published" in e.page(LESSON), "the appendix says why"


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
		assert e.publish() == cli.FAILED and "reverted on master" in e.out and "rr resume --topic transistors" in e.out and "unchanged pages need no helper" in e.out, e.out
		e.live_status = None
		assert e.page(LESSON) is None and len(e.commits()) == 3 and e.commits()[0].startswith('Revert "Publish learn transistors')
		assert e.rr("resume", "--crashed", "1", "research") == cli.FAILED and "waits for no helper" in e.out, "an action on a reverted run is not a republish"
		assert e.rr("resume") == cli.DONE, e.out
		assert "A gate controls the current." in e.page(LESSON) and len(e.commits()) == 4 and not e.layout.root.exists()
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


# ---------------------------------------------------------------- what the review found


@contextlib.contextmanager
def patched(owner, name, value):
	saved = owner.__dict__.get(name)
	setattr(owner, name, value)
	try:
		yield
	finally:
		if saved is None:
			delattr(owner, name)
		else:
			setattr(owner, name, saved)


def kill(*_args, **_kw):
	raise KeyboardInterrupt


def status(e):
	return git(e.clone, "status", "--porcelain")


@check("ship.an-item-is-read-again-when-its-evidence-changes")
def _():
	saved = parts_replies()
	saved[1, "research"]["facts"][1]["quotes"].append(Q(HISTORY, LAB_WORDS, publisher="Gamma"))
	saved[1, "reread1"] = lambda job: agree(job, i5="unsupported")
	with sandbox(replies=saved) as e:
		e.ready()
		e.web.pages[HISTORY] = html("That page was rewritten.")
		assert e.publish() == cli.WAITING and "reread1" in e.out, "the copied words still stand, and the second quote is gone: " + e.out
		[need] = e.held()
		assert [row["id"] for row in job_of(need.brief.read_text(encoding="utf-8"))["items"]] == ["i5"]
		assert settle(e) == cli.DONE and "It has three terminals." not in e.page(LESSON), e.out


def confirming(need):
	"""claim id -> the (quote id, stance) pairs its checker is asked to confirm."""
	rows = job_of(need.brief.read_text(encoding="utf-8")).get("claims_to_confirm", {})
	return {cid: [(q["id"], q["stance"]) for q in row["quotes"]] for cid, row in rows.items()}


def wrong_sides(*wrong, **reply):
	return lambda job: {**agree(job), "wrong_sides": [{"id": qid, "takes": takes} for qid, takes in wrong], **reply}


@check("run.a-fact-checks-quotes-are-confirmed-on-their-side")
def _():
	with temp() as tmp:
		e = verify_sandbox(tmp)
		# c2 starts disputed: one quote each way.
		e.replies[1, "research"]["claims"][1]["quotes"].append(Q())
		e.replies[1, "check"] = wrong_sides(("c2.2", "neither"), missing=["The device glows."])
		e.replies[1, "repair"] = {"facts": [], "claims": [{"id": "c5", "text": "The device glows.", "quotes": [Q(HISTORY, LAB_WORDS, stance="contradicts", publisher="Gamma")]}], "items": {}, "explanations": {"c5": [I("A lab built it.", "c5")]}}
		e.replies[1, "recheck"] = wrong_sides(("c5.1", "supports"))
		e.start()
		asked = {}
		for _round in range(8):
			for need in e.held():
				if need.role == "checker":
					asked[need.step] = (confirming(need), [r["id"] for r in job_of(need.brief.read_text(encoding="utf-8"))["items"]])
				e.answer(need)
		assert list(asked) == ["check", "recheck"], asked
		assert asked["check"][0] == {"c2": [("c2.1", "contradicts"), ("c2.2", "supports")]}, asked
		assert asked["recheck"] == ({"c5": [("c5.1", "contradicts")]}, ["i3", "i4"]), "a new claim is asked about, a confirmed one is not, and an item whose quotes changed is judged again"
		assert e.publish() == cli.DONE, e.out
		[name] = git(e.remote, "ls-tree", "--name-only", "master", "answers/").splitlines()
		page = e.page(name)
		assert "5 claims were checked: 2 are true, 1 is untrue and 2 are not settled." in page and "The count is three terminals." in page, page
		assert "A lab built it." not in page and GATE_WORDS not in page, "a claim that is true after all loses its explanation, and a quote that takes no side is no evidence"


@check("run.a-fact-check-on-disk-is-confirmed-before-it-publishes")
def _():
	with temp() as tmp:
		e = verify_sandbox(tmp)
		e.replies[1, "reread1"] = lambda job: {"verdicts": [], "wrong_sides": [{"id": "c2.1", "takes": "neither"}]}
		e.start()
		e.answer(e.held()[0])
		e.answer(e.held()[0])
		[need] = e.held()
		# As a finished run on disk holds it: its checker was asked about no claim's quotes.
		path = e.layout.chapter(1) / "check.asked.json"
		asked = json.loads(path.read_text(encoding="utf-8"))
		asked.pop("confirm", None)
		path.write_text(json.dumps(asked), encoding="utf-8")
		e.answer(need)
		assert e.publish() == cli.WAITING and "reread1" in e.out and e.commits() == ["A site"], e.out
		[need] = e.held()
		assert confirming(need) == {"c2": [("c2.1", "contradicts")]} and job_of(need.brief.read_text(encoding="utf-8"))["items"] == [], need.step
		e.answer(need)
		assert e.rr("resume") == cli.DONE, e.out
		run = runs.Run(e.layout, **e.reader)
		try:
			[(_entry, ch)] = run.evaluate()
			assert gate.verdict(ch.facts["c2"], run.context) == "not-found" and ch.tree["body"] == {}, "no longer untrue: no card and no explanation"
		finally:
			run.close()


@check("run.an-explanation-has-its-own-box")
def _():
	with temp() as tmp:
		e = verify_sandbox(tmp)
		e.start()
		e.answer(e.held()[0])
		e.answer(e.held()[0])
		[need] = e.held()
		brief = need.brief.read_text(encoding="utf-8")
		assert {row.get("box") for row in job_of(brief)["items"]} == {"explanation"} and "In an `explanation` item" in brief, brief
		assert [(row["id"], row.get("label", False)) for row in job_of(brief)["items"]] == [("i3", False)], "only the explanation is judged: the title and the answer are the script's"


@check("run.a-reused-id-keeps-its-statement")
def _():
	saved = parts_replies()
	saved[1, "write"]["facts"] = [F("f1", "The gate is made of cheese.", Q())]
	with sandbox(replies=saved) as e:
		e.start()
		e.answer(e.held()[0])
		e.answer(e.held()[0])
		assert e.rr("resume") == cli.WAITING and "send its second-looker the list" in e.out, e.out
		assert "already names another statement" in (e.layout.chapter(1) / "write.fix.md").read_text(encoding="utf-8")


@check("run.a-reply-in-another-encoding-or-shape-is-a-bad-reply")
def _():
	good = parts_replies()
	stray = [{"id": "c9", "text": "x", "quotes": [{}]}]
	written = good[1, "write"]
	diagram = {"chapter": {**written["chapter"], "layout": "diagram", "body": {"nodes": [{"id": "a", "label": "Gate"}], "edges": 5, "caption": "x"}}}
	for step, reply in (
		("research", b'{"facts": "\xff"}'),
		("research", json.dumps({**good[1, "research"], "unsettled": 5}).encode()),
		("research", json.dumps({**good[1, "research"], "claims": stray}).encode()),
		("write", json.dumps({**written, "claims": stray}).encode()),
		("write", json.dumps(diagram).encode()),
	):
		with sandbox() as e:
			e.start()
			if step == "write":
				e.answer(e.held()[0])
			[need] = e.held()
			need.reply.write_bytes(reply)
			assert e.rr("resume") == cli.WAITING and "the list at" in e.out, (step, reply[:60], e.out)


@check("replies.a-checker-is-asked-to-complete-a-short-copy")
def _():
	asked, held = {"i1": item()}, {"f1": fact(quote())}

	def told(**row):
		return replies.verdicts({"verdicts": [{"item": "i1", "verdict": "supported", **row}]}, asked, held, GENERAL)

	for words in ("", "three terminals", "has four terminals"):
		assert any("at least three words" in p for p in told(words=words)), words
	assert any("names no fact" in p for p in told(verdict="no-fact"))
	assert told(words="has three terminals") == [] and told(verdict="unsupported") == []
	with sandbox() as e:
		e.start()
		e.answer(e.held()[0])
		e.answer(e.held()[0])
		[need] = e.held()
		job = job_of(need.brief.read_text(encoding="utf-8"))
		short = agree(job)
		for row in short["verdicts"]:
			row["words"] = " ".join(row["words"].split()[:2])
		need.reply.write_text(json.dumps(short), encoding="utf-8")
		assert e.rr("resume") == cli.WAITING and "send its checker the list at" in e.out, e.out


@check("replies.a-time-range-keeps-its-start")
def _():
	for at, start in (("02:10-02:30", "02:10"), ("1:02:10 - 1:03:00", "1:02:10"), ("[02:10]-[02:30]", "[02:10]"), ("02:10", "02:10"), ("lines 12-15", "lines 12-15"), ("see notes.txt", None)):
		assert replies.place(at) == start, (at, replies.place(at))


@check("replies.wrong-types-are-named")
def _():
	asked = {"i1": item()}
	good = {"item": "i1", "verdict": "supported", "words": "has three terminals"}
	for reply in (
		{"verdicts": [{**good, "item": ["i1"]}]},
		{"verdicts": [good], "terms": [{"term": "x", "item": ["i1"]}]},
		{"verdicts": [good], "kinds": [{"url": ["u"], "kind": "blog"}]},
	):
		assert replies.verdicts(reply, asked, {"f1": fact(quote())}, GENERAL), reply
	assert replies.repair({"items": {"i1": {"text": "x", "facts": [{}]}}}, ["i1"], [])


@check("run.a-crash-is-counted-only-against-the-step-it-names")
def _():
	with sandbox() as e:
		e.start()
		e.answer(e.held()[0])
		assert e.rr("resume", "--crashed", "1", "research") == cli.FAILED and "waits for write" in e.out, e.out
		assert not (e.layout.chapter(1) / "counts.json").exists()
		assert e.rr("resume") == cli.WAITING and "(step write)" in e.out, e.out


@check("run.a-dropped-chapter-keeps-the-terms-others-explain")
def _():
	with sandbox(run_plan("learn", chapter_plan("Parts", ["gate"]), chapter_plan("History", ["gate", "drain"])), {}) as e:
		e.start()
		assert e.rr("resume", "--drop-chapter", "2") == cli.WAITING, e.out
		assert workspace.read_json(e.layout.plan)["dropped_terms"] == ["drain"]


@check("cli.a-name-the-site-keeps-is-refused")
def _():
	with sandbox() as e:
		(e.clone / "notes").mkdir()
		(e.clone / "notes" / "mine.txt").write_text("mine", encoding="utf-8")
		plan_file = e.tmp / "plan.json"
		for topic in ("answers", "assets", "node-modules", "notes"):
			plan_file.write_text(json.dumps({**e.plan, "topic": topic}), encoding="utf-8")
			code = e.rr("start", "--plan", str(plan_file), "--launcher", str(e.web.launcher), "--site-root", str(e.clone), "--site-url", SITE)
			assert (code == cli.FAILED) is (topic != "node-modules"), (topic, e.out)
		(e.clone / "answers").mkdir()
		(e.clone / "answers" / "rules-chess.html").write_text("<h1>Chess</h1>", encoding="utf-8")
		assert e.main("remove", "--state-root", str(e.tmp / "state"), "--site-root", str(e.clone), "--topic", "answers", "--site-url", SITE) == cli.FAILED and (e.clone / "answers" / "rules-chess.html").exists(), e.out
	with sandbox() as e:
		e.ready()
		(e.clone / "transistors").mkdir()
		(e.clone / "transistors" / "mine.txt").write_text("mine", encoding="utf-8")
		assert e.publish() == cli.FAILED and "not a course" in e.out and (e.clone / "transistors" / "mine.txt").exists(), e.out


@check("ship.a-kill-during-the-copy-is-undone")
def _():
	with sandbox() as e:
		e.ready()
		(e.clone / "draft.txt").write_text("mine", encoding="utf-8")
		with patched(publishing.GitPublisher, "_commit_push", kill):
			assert raises(KeyboardInterrupt, e.publish)
		assert status(e) != "?? draft.txt", "killed with the pages copied"
		assert e.rr("resume") == cli.DONE, e.out
		assert status(e) == "?? draft.txt" and len(e.commits()) == 2 and e.page(LESSON), (status(e), e.out)
	with sandbox() as e:
		e.ready()
		with patched(publishing.GitPublisher, "_commit_push", kill):
			assert raises(KeyboardInterrupt, e.publish)
		(e.clone / "index.html").write_text("edited by hand since", encoding="utf-8")
		assert e.rr("resume") == cli.FAILED and "uncommitted" in e.out, e.out
		assert (e.clone / "index.html").read_text(encoding="utf-8") == "edited by hand since", "the owner's change is not touched"


@check("ship.a-kill-during-the-revert-is-undone")
def _():
	with sandbox() as e:
		e.ready()
		real, calls = publishing.GitPublisher._commit_push, []

		def second(self, *args, **kw):
			calls.append(1)
			if len(calls) == 2:
				raise KeyboardInterrupt
			return real(self, *args, **kw)

		e.live_status = 500
		with patched(publishing.GitPublisher, "_commit_push", second):
			assert raises(KeyboardInterrupt, e.publish)
		e.live_status = None
		assert e.rr("resume") == cli.DONE and status(e) == "" and len(e.commits()) == 2, (status(e), e.out)


@check("ship.the-owners-unpushed-commits-stay-at-home")
def _():
	with sandbox() as e:
		e.ready()
		(e.clone / "wip.txt").write_text("draft", encoding="utf-8")
		git(e.clone, "add", "wip.txt")
		git(e.clone, "commit", "-q", "-m", "WIP draft")
		assert e.publish() == cli.FAILED and "not on origin" in e.out and "WIP draft" in e.out, e.out
		assert e.commits() == ["A site"]
		git(e.clone, "reset", "-q", "--hard", "HEAD~1")
		real = publishing.GitPublisher._g

		def no_push(self, *args, **kw):
			if args[0] == "push":
				raise KeyboardInterrupt
			return real(self, *args, **kw)

		with patched(publishing.GitPublisher, "_g", no_push):
			assert raises(KeyboardInterrupt, e.publish)
		assert e.rr("resume") == cli.DONE and len(e.commits()) == 2, "the publisher's own unpushed commit is recovered: " + e.out


@check("ship.one-publish-of-a-topic-at-a-time")
def _():
	with sandbox() as e:
		e.ready()
		with file_lock(e.layout.lock):
			assert e.publish() == cli.FAILED and "already being published" in e.out, e.out
		assert e.commits() == ["A site"] and e.publish() == cli.DONE, e.out


@check("ship.another-runs-publish-does-not-revert-this-one")
def _():
	with sandbox() as e:
		e.ready()
		others = []

		def busy(url):
			if not others:
				others.append(url)
				(e.clone / "answers").mkdir(exist_ok=True)
				(e.clone / "answers" / "answer-other.html").write_text("<h1>Other</h1>", encoding="utf-8")
				assert build_here(e.clone, "build.py")[0] == 0
				git(e.clone, "add", "--", "answers/answer-other.html", "index.html", "assets/course-index.js")
				git(e.clone, "commit", "-q", "-m", "Publish answer other")
				git(e.clone, "push", "-q", "origin", "master")
			return e.live(url)

		assert e.publish(live=busy) == cli.DONE, e.out
		assert not any(subject.startswith("Revert") for subject in e.commits()) and e.page(LESSON)


@check("ship.an-untracked-file-stops-publishing-and-deletions-are-named")
def _():
	with sandbox(run_plan("answer")) as e:
		e.ready()
		assert e.publish() == cli.DONE, e.out
		# A topic's pages of every mode are replaced, and each is named.
		old = ("answers/rules-transistors.html", "answers/verify-transistors-2020-01-01.html")
		for rel in old:
			(e.clone / rel).write_text("<h1>Old</h1>", encoding="utf-8")
		git(e.clone, "add", "--", *old)
		git(e.clone, "commit", "-q", "-m", "Older pages")
		git(e.clone, "push", "-q", "origin", "master")
		e.plan = run_plan()
		e.ready()
		assert e.publish() == cli.DONE, e.out
		for rel in ("answers/answer-transistors.html", *old):
			assert f"deleted from the site: {rel}" in e.out and e.page(rel) is None, (rel, e.out)
		# A course's own files are replaced too, and no hand-made link outlives its page.
		index = e.clone / "transistors" / "index.html"
		index.write_text(index.read_text(encoding="utf-8").replace("</table>", '</table><p class="index-extras"><a href="reference/glossary.html">Glossary</a></p>'), encoding="utf-8")
		(e.clone / "transistors" / "reference").mkdir()
		(e.clone / "transistors" / "reference" / "glossary.html").write_text("<h1>Glossary</h1>", encoding="utf-8")
		git(e.clone, "add", "--", "transistors")
		git(e.clone, "commit", "-q", "-m", "A glossary")
		git(e.clone, "push", "-q", "origin", "master")
		e.ready()
		assert e.publish() == cli.DONE and "deleted from the site: transistors/reference/glossary.html" in e.out, e.out
		assert "index-extras" not in e.page("transistors/index.html")
		(e.clone / "transistors" / "notes.txt").write_text("mine", encoding="utf-8")
		e.ready()
		assert e.publish() == cli.FAILED and "notes.txt" in e.out and (e.clone / "transistors" / "notes.txt").exists(), e.out


@check("ship.a-published-run-deletes-its-state")
def _():
	with sandbox() as e:
		e.ready()
		(e.layout.root / "mine.txt").write_text("not the run's", encoding="utf-8")
		assert e.publish() == cli.DONE and f"{SITE}/{LESSON}" in e.out, e.out
		assert [p.name for p in e.layout.root.iterdir()] == ["mine.txt"], list(e.layout.root.iterdir())
		(e.layout.root / "mine.txt").unlink()
		e.ready()

		def half(layout):
			layout.plan.unlink()
			raise KeyboardInterrupt

		with patched(ship, "clear_state", half):
			assert raises(KeyboardInterrupt, e.publish)
		assert e.rr("resume") == cli.DONE and "is published" in e.out and not e.layout.root.exists(), e.out
		assert e.rr("resume") == cli.FAILED and "no run for transistors" in e.out, e.out
		e.ready()
		with patched(ship, "clear_state", half):
			assert raises(KeyboardInterrupt, e.publish)
		assert e.start() == cli.WAITING and "run started" in e.out, e.out


@check("ship.a-link-that-does-not-answer-is-reported")
def _():
	with sandbox() as e:
		e.ready()
		e.web.answer({"exa": {COUNT: [exa(COUNT, f"Note that {COUNT_WORDS}. {FILLER}")]}})
		e.web.pages[COUNT] = fetch.HttpResponse(0, error="URLError")
		assert e.publish() == cli.DONE and f"link did not answer a plain fetch: {COUNT}" in e.out, e.out


@check("ship.a-refused-revert-says-the-page-is-still-up")
def _():
	with sandbox() as e:
		e.ready()

		def breaks(_url):
			if not (e.clone / "wip.txt").exists():
				(e.clone / "wip.txt").write_text("draft", encoding="utf-8")
				git(e.clone, "add", "wip.txt")
				git(e.clone, "commit", "-q", "-m", "WIP draft")
			return 500, b""

		for run in (lambda: e.publish(live=breaks), lambda: e.rr("resume", live=breaks)):
			assert run() == cli.FAILED, e.out
			assert "HTTP 500" in e.out and "the pages are still up" in e.out and "WIP draft" in e.out and f"{SITE}/{LESSON}" in e.out, e.out
		assert e.rr("resume") == cli.DONE and e.page(LESSON), "a page on origin that passes is done, whatever else the owner holds: " + e.out
		assert "WIP draft" not in e.commits()


@check("ship.a-lost-publish-record-is-read-from-the-commit")
def _():
	with sandbox() as e:
		e.ready()

		def killed(_url):
			raise KeyboardInterrupt

		assert raises(KeyboardInterrupt, lambda: e.publish(live=killed))
		e.layout.published.unlink()
		assert e.publish() == cli.DONE and f"{SITE}/{LESSON}" in e.out and len(e.commits()) == 2, e.out


@check("ship.dropping-a-commit-leaves-the-owners-index")
def _():
	with temp() as tmp:
		e = Sandbox(tmp)
		(e.clone / "README.md").write_text("a site\nstaged\n", encoding="utf-8")
		git(e.clone, "add", "README.md")
		(e.clone / "README.md").write_text("a site\nstaged\nnot staged\n", encoding="utf-8")
		staged = git(e.clone, "diff", "--cached")
		real = publishing.GitPublisher._g

		def refuses(self, *args, **kw):
			if args[0] == "push":
				raise publishing.PublishError("push refused")
			return real(self, *args, **kw)

		publisher = publisher_of(tmp)
		with patched(publishing.GitPublisher, "_g", refuses):
			assert raises(publishing.PublishError, lambda: publisher.apply("Publish x", lambda: {"answers/answer-x.html": b"<h1>X</h1>\n"}))
		assert git(e.clone, "diff", "--cached") == staged and git(e.clone, "log", "--format=%s") == "A site"
		assert status(e) == "MM README.md", status(e)


# ---- a kill at every step

# The git commands that change the clone; with each file write, the steps a kill can fall between.
CHANGES = ("add", "commit", "push", "reset", "restore", "clean", "revert")
ANSWER, RULES_PAGE, OTHER = "answers/answer-transistors.html", "answers/rules-transistors.html", "answers/answer-other.html"
OLD = {ANSWER: b"\t<h1>Old</h1>\n", RULES_PAGE: b"\t<h1>Rules</h1>\n"}
NEW = {ANSWER: b"\t<h1>New</h1>\n", RULES_PAGE: None}


def publisher_of(tmp):
	return publishing.GitPublisher(Path(tmp) / "git" / "site", state_root=Path(tmp) / "state")


@contextlib.contextmanager
def before_each_change(seen, within=None):
	"""Call `seen` before each change the publisher makes to the clone, counted from its method `within`."""
	real_git, real_write = publishing.GitPublisher._g, workspace._atomic_write
	armed = [within is None]

	def change():
		if armed[0]:
			seen()

	def git_(self, *args, **kw):
		if args[0] in CHANGES:
			change()
		done = real_git(self, *args, **kw)
		if args[0] == "push":
			# The one step nothing follows in the clone: what the publisher does next is its own.
			change()
		return done

	def write(path, data):
		change()
		real_write(path, data)

	real_build = publishing.run_build

	def built(root):
		# Before it, the clone is as the last write left it; a kill inside it has its own check.
		real_build(root)
		change()

	with patched(publishing.GitPublisher, "_g", git_), patched(workspace, "_atomic_write", write), patched(publishing, "run_build", built):
		if within is None:
			yield
			return
		real = getattr(publishing.GitPublisher, within)

		def entered(*args, **kw):
			armed[0] = True
			return real(*args, **kw)

		with patched(publishing.GitPublisher, within, entered):
			yield


def every_kill(base, operation, within=None):
	"""The site as a kill before each step of `operation` would leave it: the operation runs once, on a
	copy of `base`, and the disk is kept as each step begins. Yields them in turn, at the path it ran at."""
	with temp() as tmp:
		work, kept = Path(tmp) / "work", []
		shutil.copytree(base, work)

		def keep():
			kept.append(Path(tmp) / f"at-{len(kept) + 1}")
			shutil.copytree(work, kept[-1], ignore=shutil.ignore_patterns("*.lock"))

		with before_each_change(keep, within):
			operation(work)
		assert len(kept) > 4, f"only {len(kept)} steps"
		for step, snapshot in enumerate(kept, 1):
			shutil.rmtree(work, onexc=_writable)
			shutil.copytree(snapshot, work)
			yield step, Sandbox(work)


def whole(e, *states):
	"""The clone is clean and level with its remote, and the topic's pages are all of one state."""
	assert status(e) == "", status(e)
	assert ref(e.clone / ".git") == ref(e.remote), "not level with origin"
	found = {rel: (e.clone / rel).read_bytes() if (e.clone / rel).exists() else None for rel in states[0]}
	assert found in states, found


def owner_commits(e):
	(e.clone / "owner.txt").write_text("mine", encoding="utf-8")
	git(e.clone, "add", "owner.txt")
	git(e.clone, "commit", "-q", "-m", "Mine", "--", "owner.txt")
	git(e.clone, "push", "-q", "origin", "master")


def recovers(operation, meanwhile, before, after):
	"""A kill at each step is undone or finished; `meanwhile` is what the owner does before the next run."""
	for step, e in every_kill(before, operation):
		try:
			if meanwhile:
				meanwhile(e)
			publisher_of(e.tmp).recover()
			whole(e, *after)
		except Exception as exc:
			raise AssertionError(f"killed at step {step}: {exc}") from exc


def publish_kills(meanwhile=None):
	with temp() as base:
		Sandbox(base)
		publisher_of(base).apply("Publish old", lambda: dict(OLD))
		recovers(lambda tmp: publisher_of(tmp).apply("Publish new", lambda: dict(NEW)), meanwhile, base, (OLD, NEW))


def revert_kills(meanwhile=None):
	with temp() as base:
		Sandbox(base)
		publisher_of(base).apply("Publish old", lambda: dict(OLD))
		published = publisher_of(base).apply("Publish new", lambda: dict(NEW))
		# Another run publishes meanwhile: the home index is no longer what the revert would find.
		publisher_of(base).apply("Publish other", lambda: {OTHER: b"<h1>Other</h1>\n"})
		recovers(lambda tmp: publisher_of(tmp).revert(published), meanwhile, base, (NEW, OLD))


@check("ship.a-kill-at-any-step-of-a-publish-is-recovered")
def _():
	publish_kills()


@check("ship.a-kill-during-a-publish-is-recovered-after-the-owners-commit")
def _():
	publish_kills(owner_commits)


@check("ship.a-kill-at-any-step-of-a-revert-is-recovered")
def _():
	revert_kills()


@check("ship.a-kill-during-a-revert-is-recovered-after-the-owners-commit")
def _():
	revert_kills(owner_commits)


def removal(tmp, **kw):
	e = Sandbox(tmp)
	return e.main("remove", "--state-root", str(e.tmp / "state"), "--site-root", str(e.clone), "--topic", "transistors", "--site-url", SITE, **kw)


def removed_at_last(e, step):
	code = removal(e.tmp)
	assert code == cli.DONE, f"killed at step {step}: {code}"
	whole(e, {ANSWER: None, RULES_PAGE: None})
	assert not list((e.tmp / "state").glob("*.removing")), f"killed at step {step}"


@check("remove.a-kill-at-any-step-is-recovered")
def _():
	def killed(_url):
		raise KeyboardInterrupt

	with temp() as base:
		Sandbox(base)
		publisher_of(base).apply("Publish old", lambda: dict(OLD))
		for step, e in every_kill(base, removal):
			removed_at_last(e, step)
		with temp() as tmp:
			shutil.copytree(base, tmp, dirs_exist_ok=True)
			assert raises(KeyboardInterrupt, lambda: removal(tmp, live=killed))
			removed_at_last(Sandbox(tmp), "live")


@check("remove.a-kill-at-any-step-of-its-revert-is-recovered")
def _():
	with temp() as base:
		Sandbox(base)
		publisher_of(base).apply("Publish old", lambda: dict(OLD))
		for step, e in every_kill(base, lambda tmp: removal(tmp, live=lambda _url: (500, b"")), within="revert"):
			removed_at_last(e, step)


@check("ship.a-kill-during-the-build-is-recovered")
def _():
	def half(root):
		(root / "index.html").write_text("half", encoding="utf-8")
		raise KeyboardInterrupt

	with temp() as tmp:
		e = Sandbox(tmp)
		publisher_of(tmp).apply("Publish old", lambda: dict(OLD))
		with patched(publishing, "run_build", half):
			assert raises(KeyboardInterrupt, lambda: publisher_of(tmp).apply("Publish new", lambda: dict(NEW)))
		publisher_of(tmp).recover()
		whole(e, OLD)


# ---------------------------------------------------------------- the site's own build and formatter


@check("ship.the-clones-build-runs-under-this-interpreter")
def _():
	with temp() as tmp:
		script = Path(tmp) / "build.py"
		script.write_text("import sys\nif '--check' in sys.argv:\n\tsys.exit('stale: index.html \\u2014 ' + sys.executable)\n", encoding="utf-8")
		with patched(publishing, "run_python", REAL_PYTHON):
			try:
				publishing.run_build(Path(tmp))
			except publishing.PublishError as exc:
				assert "build.py refused the pages" in str(exc) and f"stale: index.html \u2014 {sys.executable}" in str(exc), exc
			else:
				raise AssertionError("a build whose check fails is refused")
			script.write_text("pass\n", encoding="utf-8")
			publishing.run_build(Path(tmp))


@check("ship.a-build-that-fails-is-refused-and-restored")
def _():
	def publish(tmp):
		publisher_of(tmp).apply("Publish x", lambda: dict(OLD))

	def refusal(tmp):
		try:
			publish(tmp)
		except publishing.PublishError as exc:
			return str(exc)
		raise AssertionError("published")

	with temp() as tmp:
		e = Sandbox(tmp)
		draft = e.clone / "answers" / "answer-draft.html"
		draft.parent.mkdir()
		draft.write_text("<h1>Draft</h1>", encoding="utf-8")
		why = refusal(tmp)
		assert "uncommitted" in why and "answer-draft.html" in why, "the index would list the owner's draft: " + why
		draft.unlink()
		(e.clone / "build.py").write_text("import sys\nsys.exit('broken link: kant.html -> gone.html')\n", encoding="utf-8")
		git(e.clone, "commit", "-q", "-m", "A broken build", "--", "build.py")
		git(e.clone, "push", "-q", "origin", "master")
		why = refusal(tmp)
		assert "broken link: kant.html -> gone.html" in why and "build.py" in why, why
		assert status(e) == "" and e.commits()[0] == "A broken build", (status(e), e.commits())


@check("ship.a-site-without-its-build-or-formatter-is-refused")
def _():
	def refused(e, wanted):
		assert e.start() == cli.FAILED and wanted in e.out and not e.layout.plan.exists(), e.out
		try:
			publisher_of(e.tmp).apply("Publish x", lambda: dict(OLD))
		except publishing.PublishError as exc:
			assert wanted in str(exc), exc
		else:
			raise AssertionError("published")
		assert e.commits() == ["A site"]

	with sandbox() as e:
		with patched(publishing, "find_dprint", lambda: None):
			refused(e, "dprint is not on PATH")
		for name in ("build.py", "dprint.json"):
			kept = (e.clone / name).read_bytes()
			(e.clone / name).unlink()
			refused(e, name)
			(e.clone / name).write_bytes(kept)


@check("ship.start-and-publish-fast-forward-a-clone-behind")
def _():
	with sandbox() as e:
		elsewhere(e, "One", lambda tree: (tree / "one.txt").write_text("1", encoding="utf-8"))
		assert e.start() == cli.WAITING and ref(e.clone / ".git") == ref(e.remote), e.out
		e.drive()
		assert e.rr("resume") == cli.DONE, e.out
		elsewhere(e, "Two", lambda tree: (tree / "two.txt").write_text("2", encoding="utf-8"))
		assert e.publish() == cli.DONE and (e.clone / "two.txt").exists() and ref(e.clone / ".git") == ref(e.remote), e.out


@check("ship.a-formatters-commit-on-top-does-not-revert")
def _():
	with sandbox() as e:
		e.ready()
		pushed = []

		def live(url):
			if not pushed:
				pushed.append(bot(e))
			return e.live(url)

		assert e.publish(live=live) == cli.DONE and e.commits()[0] == "style: dprint fmt", e.out
	# The site may still serve our commit when origin already holds the formatter's.
	with temp() as tmp:
		e = Sandbox(tmp)
		publisher = publisher_of(tmp)
		done = publisher.apply("Publish x", lambda: dict(OLD))
		bot(e)
		for sha in (done.sha, ref(e.remote)):
			problems, _ = publisher.live(done.sha, list(OLD), [], lambda url, sha=sha: e.live(url, sha), SITE, lambda _s: None)
			assert problems == [], (sha, problems)


@check("ship.revert-replace-and-remove-work-on-reformatted-pages")
def _():
	with temp() as tmp:
		e = Sandbox(tmp)
		publisher = publisher_of(tmp)
		publisher.apply("Publish old", lambda: dict(OLD))
		bot(e)
		# A picture of the owner's in a course: no formatter's business, going out or coming back.
		picture, png = "transistors/dot.png", b"\x89PNG\r\n\x1a\n\x00\xff"

		def add(tree):
			(tree / "transistors").mkdir()
			(tree / picture).write_bytes(png)

		elsewhere(e, "Add a picture", add)
		replaced = publisher.apply("Publish new", lambda: {**NEW, picture: None})
		bot(e)
		publisher.revert(replaced)
		assert e.page(ANSWER) == OLD[ANSWER].decode() and e.page(RULES_PAGE), "the revert goes through reformatted pages"
		assert (e.clone / picture).read_bytes() == png, "a file the formatter does not shape comes back byte for byte"
		bot(e)
		publisher.apply("Remove transistors", lambda: dict.fromkeys(OLD))
		assert e.page(ANSWER) is None and e.page(RULES_PAGE) is None
		green(e)


# A dprint to put on PATH: it takes only what the real one does, and writes the line ends Windows would.
DPRINT = r"""import os
import sys

# A name alone, as for a page in a folder not made yet: dprint refuses a path there.
assert sys.argv[1:] == ["fmt", "--stdin", "page.html"] and os.path.isfile("dprint.json"), sys.argv
data = sys.stdin.buffer.read()
if b"bad" in data:
	sys.exit("cannot parse")
sys.stdout.buffer.write(data.replace(b"<p>", b"\t<p>").replace(b"\n", b"\r\n"))
"""


@check("ship.a-page-is-formatted-by-the-dprint-on-path")
def _():
	with temp() as tmp:
		tmp = Path(tmp)
		(tmp / "site").mkdir()
		(tmp / "site" / "dprint.json").write_text("{}", encoding="utf-8")
		(tmp / "bin").mkdir()
		script = tmp / "bin" / "fmt.py"
		script.write_text(DPRINT, encoding="utf-8")
		if os.name == "nt":
			(tmp / "bin" / "dprint.cmd").write_text(f'@"{sys.executable}" "{script}" %*\n', encoding="utf-8")
		else:
			(tmp / "bin" / "dprint").write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
			(tmp / "bin" / "dprint").chmod(0o755)
		path = os.environ["PATH"]
		os.environ["PATH"] = f"{tmp / 'bin'}{os.pathsep}{path}"
		try:
			with patched(publishing, "find_dprint", REAL_FIND):
				assert REAL_FORMAT(tmp / "site", "answers/page.html", b"<p>x</p>\n") == b"\t<p>x</p>\n", "formatted, with LF ends"
				try:
					REAL_FORMAT(tmp / "site", "answers/page.html", b"bad\n")
				except publishing.PublishError as exc:
					assert "cannot parse" in str(exc) and "answers/page.html" in str(exc)
				else:
					raise AssertionError("a page dprint refuses is refused")
		finally:
			os.environ["PATH"] = path


@check("site.the-course-kind-is-read-from-a-reformatted-page")
def _():
	with temp() as tmp:
		(Path(tmp) / "index.html").write_text('<meta\n\t\t\tname="course-kind"\n\t\t\tcontent="narrative"\n\t\t>\n', encoding="utf-8")
		assert site.read_course_kind(Path(tmp)) == "narrative"


# ---------------------------------------------------------------- remove


@check("remove.another-topics-fact-check-stays")
def _():
	with temp() as tmp:
		answers = Path(tmp) / "answers"
		answers.mkdir()
		for name in ("verify-debate-2026-01-01.html", "verify-debate-2024-09-10-2026-12-26.html"):
			(answers / name).write_text("x", encoding="utf-8")
		assert [p.name for p in remove.resolve_footprint(Path(tmp), "debate")] == ["verify-debate-2026-01-01.html"]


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
		assert not e.layout.root.exists()
		assert e.start() == cli.WAITING, e.out
		e.live_status = 500
		assert e.rr("remove", *args) == cli.FAILED and "reverted" in e.out, e.out
		e.live_status = None
		assert e.page(LESSON) and e.layout.root.exists()
		assert e.rr("remove", *args) == cli.DONE, e.out
		assert e.page(LESSON) is None and "transistors" not in e.page("index.html") and not e.layout.root.exists()
		green(e)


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


@check("cli.a-run-starts-on-the-hub-without-a-launcher")
def _():
	with sandbox() as e:
		path = e.tmp / "plan.json"
		path.write_text(json.dumps(e.plan), encoding="utf-8")
		start = lambda: e.rr("start", "--plan", str(path), "--site-root", str(e.clone), "--site-url", SITE)
		assert start() == cli.FAILED and "no Hub answers" in e.out and "--launcher" in e.out, e.out
		assert not e.layout.root.exists()
		with stand_in_hub(e.web):
			assert start() == cli.WAITING, e.out


@check("exa.goes-through-the-hub-without-a-key")
def _():
	saved_key = os.environ.pop(exa_script.KEY_ENV, None)
	try:
		with temp() as tmp:

			def run():
				out = io.StringIO()
				with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
					return cli.main(["exa", "answer", "is it"]), out.getvalue()

			code, out = run()
			assert code == 1 and "no Hub answers" in out and "mcp-key-rotation launcher" in out, out
			with stand_in_hub(Web(tmp)) as hub:
				code, out = run()
				assert code == 0 and '"answer": "yes"' in out, out
				path, headers = hub.seen[-1]
				assert path == "/exa/api/answer" and "x-api-key" not in headers, hub.seen
				for status, body, wanted in (
					(503, {"hub": STOPPED_LINES[1]}, f"exa answer error (503): {STOPPED_LINES[1]}"),
					(402, {"error": "no credit", "hub": RETRY_LINES[0]}, f"exa answer error (402): no credit {RETRY_LINES[0]}"),
				):
					hub.plain = (status, body)
					code, out = run()
					assert code == 1 and out.strip() == wanted, out
	finally:
		if saved_key is not None:
			os.environ[exa_script.KEY_ENV] = saved_key


@check("live-test.reports-each-reader-by-name")
def _():
	(refused, words), (pdf, paper), (video, spoken) = live_test.REFUSED, live_test.PDF, live_test.VIDEO
	with temp() as tmp:
		programs = Programs({"duration": 19, "language": "en", "automatic_captions": {"en": [{}]}}, heard=f"Here are the {spoken}.")
		e = Sandbox(tmp, web={pdf: b"%PDF-1.7"}, programs=programs)
		e.web.answer({"exa": {refused: [exa(refused, f"{words} {FILLER}")], pdf: [exa(pdf, f"{paper} {FILLER}")]}})
		assert e.main("live-test", "--launcher", str(e.web.launcher)) == cli.DONE, e.out
		for name in ("PASS a refused page", "PASS a PDF", "PASS a video by its sound"):
			assert name in e.out, (name, e.out)
		assert video in e.out
		programs.heard = "Other words."
		assert e.main("live-test", "--launcher", str(e.web.launcher)) == cli.FAILED and "FAIL a video by its sound" in e.out, e.out
		e.web.pages[refused] = html(words)
		programs.missing = ("whisper-ctranslate2",)
		assert e.main("live-test", "--launcher", str(e.web.launcher)) == cli.FAILED, e.out
		assert "FAIL a refused page" in e.out and "not refused" in e.out and "FAIL a video by its sound" in e.out and "whisper-ctranslate2 is not on PATH" in e.out, e.out


# The publish checks spend their time waiting on git, so they run side by side.
WORKERS = 8


def _run(name):
	# A CI runner has no dprint: every check formats with the stand-in unless it brings its own.
	hub_script.ADDRESS = NO_HUB
	publishing.find_dprint = lambda: "dprint"
	publishing.format_page = lambda _root, _rel, data: stand_in(data)
	publishing.run_python = build_here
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
	with ProcessPoolExecutor(min(WORKERS, os.cpu_count() or 1), mp_context=multiprocessing.get_context("spawn"), initializer=_share, initargs=(str(_site_template()),)) as pool:
		# The kill-point checks are the longest: started first, none is left running alone at the end.
		started_as = {name: pool.submit(_run, name) for name in sorted(rows, key=lambda name: "kill" not in name)}
		for name in rows:
			line = started_as[name].result()
			failed += line.startswith("FAIL")
			print(line)
	print(f"\n{len(rows) - failed}/{len(rows)} checks passed in {time.monotonic() - started:.2f}s")
	return 1 if failed or not rows else 0
