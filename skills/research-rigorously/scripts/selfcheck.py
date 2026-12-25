"""The skill's single check bar: `rr selfcheck`.

One line per check (PASS name / FAIL name: reason), a final count, exit 0 only when every check passes.
No network, no keys, no real state root and no real site: everything runs in temp dirs with fake pages,
fake programs and a fake MCP server.
"""

import argparse
import contextlib
import copy
import time

from . import chapter, domains, gate, plan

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
