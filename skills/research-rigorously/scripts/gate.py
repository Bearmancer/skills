"""The gate: every rule a fact, an item, a chapter or a page must meet, each a small named function.

The same rules run before the repair, after it, and at publishing. Each rule sits in a dict under its
name, so a check can take one out and see that its bad sample then passes.
"""

import hashlib
import re
import unicodedata
from functools import lru_cache
from typing import NamedTuple
from urllib.parse import urlparse

from . import domains

MAX_QUOTE_WORDS = 25
# The kinds of source. The kind decides what is primary: one quoted T1 source settles a fact, T2 needs
# a second, T3 never settles anything.
T1 = ("rulebook", "official-data", "original-document", "peer-reviewed", "designer-post", "publisher-post", "direct-record")
T2 = ("established-outlet", "reference-work", "quality-journalism")
T3 = ("forum", "blog", "social", "unknown")
KINDS = T1 + T2 + T3
STANCES = ("supports", "contradicts")
_EXCLUSIONS = (domains.DOMAINS_DIR / "general" / "exclusions.md").read_text(encoding="utf-8")
LEAD_ONLY = tuple("." + host for line in _EXCLUSIONS.splitlines() if line.startswith("- Proof bans") for host in re.findall(r"`([^`]+)`", line))
TIMING = re.compile(r"\b\d{1,3}:\d\d\b|\b\d+\s*(?:min|mins|minutes)\b", re.IGNORECASE)
TIMESTAMP = re.compile(r"\[\d{1,2}(?::\d\d)+\]")


class Context(NamedTuple):
	mode: str
	rules: str
	input: str
	question: str


# ---------------------------------------------------------------- text


def normalize_text(text):
	text = unicodedata.normalize("NFKC", str(text)).lower()
	text = re.sub(r"(?<=\d)[.,](?=\d)", "_", text)
	text = re.sub(r"(?<![\w.])[-\u2212](?=\d)", "neg", text)
	text = re.sub(r"[^\w\s]", " ", text)
	return re.sub(r"\s+", " ", text).strip()


@lru_cache(maxsize=64)
def _tokens(page):
	"""The page's words, normalized and joined, and for each the index of the word of the page it came from."""
	tokens, source = [], []
	for index, word in enumerate(page.split()):
		if TIMESTAMP.fullmatch(word):
			continue
		for token in normalize_text(word).split():
			tokens.append(token)
			source.append(index)
	return f" {' '.join(tokens)} ", source


def find_words(page, quote):
	"""Where `quote` stands on `page` as whole words: (first, past last) index into page.split(), or None."""
	wanted = normalize_text(quote)
	if not wanted:
		return None
	text, source = _tokens(page)
	at = text.find(f" {wanted} ")
	if at < 0:
		return None
	first = text.count(" ", 0, at)
	return source[first], source[first + len(wanted.split()) - 1] + 1


def lead_only(url):
	return ("." + (urlparse(url).hostname or "").rstrip(".")).endswith(LEAD_ONLY)


def same_page(a, b):
	strip = lambda url: re.sub(r"^https?://(www\.)?", "", str(url).strip().split("#")[0]).rstrip("/").lower()
	return strip(a) == strip(b)


# ---------------------------------------------------------------- a quote as a helper returns it

QUOTE_RULES = {
	"quote-present": lambda q: "" if str(q.get("quote") or "").strip() else "a quote needs its words in `quote`",
	"quote-length": lambda q: "" if len(str(q.get("quote") or "").split()) <= MAX_QUOTE_WORDS else f"a quote holds at most {MAX_QUOTE_WORDS} words",
	"url-present": lambda q: "" if str(q.get("url") or "").strip() else "a quote needs its `url`",
	"publisher-present": lambda q: "" if str(q.get("publisher") or "").strip() else "a quote needs its `publisher`",
	"kind-known": lambda q: "" if q.get("kind") in KINDS else f"`kind` is one of {', '.join(KINDS)}",
	"stance-known": lambda q: "" if q.get("stance") in STANCES else f"`stance` is one of {', '.join(STANCES)}",
}


def quote_problems(q):
	return [message for rule in QUOTE_RULES.values() if (message := rule(q))]


# ---------------------------------------------------------------- the source rule

# A quote that counts for nothing.
EXCLUDED = {
	"unverified": lambda q, context: not q.get("found"),
	"proves-nothing": lambda q, context: lead_only(q["url"]),
	"banned-host": lambda q, context: domains.banned_host(q["url"], context.rules),
	"own-input": lambda q, context: context.mode == "verify" and bool(context.input) and same_page(q["url"], context.input),
}
# A counting quote too weak to settle anything.
WEAK = {"weak-kind": lambda q: q["kind"] in T3}
# What two quotes share when they are one source: the publisher, the page, or a known link to either.
LINKS = {
	"publisher": lambda q: normalize_text(q["publisher"]),
	"url": lambda q: normalize_text(q["url"]),
	"link": lambda q: normalize_text(q.get("link") or ""),
}


def independent(quotes):
	"""How many groups of quotes share no publisher, page or link."""
	parent = {}

	def root(key):
		while parent.setdefault(key, key) != key:
			key = parent[key]
		return key

	heads = []
	for index, q in enumerate(quotes):
		node = ("quote", index)
		for key in filter(None, (rule(q) for rule in LINKS.values())):
			parent[root(node)] = root(key)
		heads.append(node)
	return len({root(node) for node in heads})


# What quotes without a primary source among them still have to be.
NEEDS = {"second-source": lambda strong: independent(strong) >= 2}


def _length_needs_two(fact, strong, context):
	"""A recording's length is settled by two independent sources, primary or not."""
	timed = context.rules.startswith("music/") and (fact.get("length") or TIMING.search(fact["statement"]))
	return not timed or independent(strong) >= 2


LENGTH = {"length-needs-two": _length_needs_two}


def counting(fact, stance, context):
	return [q for q in fact["quotes"] if q["stance"] == stance and not any(rule(q, context) for rule in EXCLUDED.values())]


def _meets(fact, stance, context):
	strong = [q for q in counting(fact, stance, context) if not any(rule(q) for rule in WEAK.values())]
	if not strong or not all(rule(fact, strong, context) for rule in LENGTH.values()):
		return False
	return any(q["kind"] in T1 for q in strong) or all(rule(strong) for rule in NEEDS.values())


def verdict(fact, context):
	"""true, untrue, disputed or not-found, from the quotes alone."""
	return {(True, False): "true", (False, True): "untrue", (True, True): "disputed", (False, False): "not-found"}[(_meets(fact, "supports", context), _meets(fact, "contradicts", context))]


def banned_pick(fact, context):
	"""The ban a recommend-mode pick's fact hits, or empty."""
	if context.mode != "recommend" or not fact.get("pick"):
		return ""
	composer = domains.banned_composer(fact["pick"], context.question)
	era = domains.banned_era(f"{fact['pick']} {fact['statement']}")
	return f"banned composer {composer}" if composer else f"banned era {era}" if era else ""


# ---------------------------------------------------------------- items


class Item(NamedTuple):
	"""One visible text the script did not write."""

	text: str
	facts: list
	label: bool = False
	attributed: bool = False
	explains: str = ""
	box: str = ""
	section: str = ""


def stances(item):
	"""Whose quotes carry an item: both sides for an attributed or Debate item, the contradicting one for Errata."""
	return STANCES if item.attributed or item.box == "debate" else ("contradicts",) if item.box == "errata" else ("supports",)


def signature(item):
	"""The exact text and claim of an item: a verdict holds for this and nothing else."""
	return hashlib.sha256(repr((item.text, sorted(item.facts), item.attributed)).encode("utf-8")).hexdigest()[:16]


class View(NamedTuple):
	"""What the item rules read."""

	context: Context
	items: dict  # id -> Item
	facts: dict  # fact id -> fact
	judged: dict  # id -> {verdict, words, says_who, signature}
	unexplained: dict  # id -> [term]
	picks: list  # recommend mode: one list of item ids for each pick, its heading first
	plan_words: set


def _factless(view):
	return ((iid, item) for iid, item in view.items.items() if not item.facts)


def _named(view, item):
	return [view.facts[fid] for fid in item.facts if fid in view.facts]


def _fact_or_no_fact(view):
	return {iid: "names no fact, and the checker did not find that it states none" for iid, item in _factless(view) if view.judged.get(iid, {}).get("verdict", "no-fact") != "no-fact"}


def _factless_digit(view):
	return {iid: "holds a digit and names no fact" for iid, item in _factless(view) if not item.label and re.search(r"\d", item.text)}


QUOTATION = re.compile(r"""["\u201c\u201d\u00ab\u00bb\u201e]|(?<!\w)['\u2018](?=\w)[^'\u2019]*\w[.,!?]?['\u2019](?!\w)""")


def _factless_quotation(view):
	return {iid: "holds a quotation mark and names no fact" for iid, item in _factless(view) if QUOTATION.search(item.text)}


def _names(text):
	"""The capitalised words and numbers after the first word."""
	words = re.findall(r"\w[\w'\u2019.,:-]*", text)[1:]
	return [word.rstrip(".,:'\u2019-") for word in words if word[0].isupper() or word[0].isdigit()]


def _unknown(word, known):
	return word != "I" and any(token not in known for token in normalize_text(re.sub(r"['\u2019]s$", "", word)).split())


def _factless_capital(view):
	out = {}
	for iid, item in _factless(view):
		strange = [w for w in _names(item.text) if not w[0].isdigit() and _unknown(w, view.plan_words)]
		if strange and not item.label:
			out[iid] = f"names {', '.join(strange)} and names no fact"
	return out


def _label_names(view):
	out = {}
	for iid, item in _factless(view):
		if not item.label:
			continue
		pool = set(view.plan_words)
		for other in view.items.values():
			if item.section in ("", other.section):
				for fact in _named(view, other):
					text = " ".join([fact["statement"], fact.get("pick", ""), *(q["quote"] for q in fact["quotes"])])
					pool |= set(normalize_text(text).split())
		strange = [w for w in _names(item.text) if _unknown(w, pool)]
		if strange:
			out[iid] = f"holds {', '.join(strange)}, which is in no fact of its section"
	return out


def _facts_exist(view):
	return {iid: f"names unknown fact {', '.join(f for f in item.facts if f not in view.facts)}" for iid, item in view.items.items() if any(f not in view.facts for f in item.facts)}


def _source_rule(view):
	out = {}
	for iid, item in view.items.items():
		weak = [f["id"] for f in _named(view, item) if verdict(f, view.context) == "not-found"]
		if weak and not item.attributed:
			out[iid] = f"fact {', '.join(weak)} has neither a primary source nor two independent ones"
	return out


def _attributed_source(view):
	out = {}
	for iid, item in view.items.items():
		if not item.attributed:
			continue
		for fact in _named(view, item):
			if verdict(fact, view.context) != "not-found":
				continue
			quoted = any(counting(fact, stance, view.context) for stance in STANCES)
			if not quoted or not view.judged.get(iid, {}).get("says_who"):
				out[iid] = f"fact {fact['id']} is not settled, and the item does not say who claims it"
	return out


def _checker_verdict(view):
	return {iid: f"the checker's verdict is {view.judged.get(iid, {}).get('verdict', 'missing')}" for iid in view.items if view.judged.get(iid, {}).get("verdict") not in ("supported", "no-fact")}


def _exact_text(view):
	return {iid: "the verdict was given on another text" for iid, item in view.items.items() if iid in view.judged and view.judged[iid]["signature"] != signature(item)}


def _words_in_quote(view):
	out = {}
	for iid, item in view.items.items():
		mark = view.judged.get(iid, {})
		if mark.get("verdict") != "supported" or not item.facts:
			continue
		quotes = [q for fact in _named(view, item) for stance in stances(item) for q in counting(fact, stance, view.context)]
		if not any(find_words(q["quote"], mark.get("words", "")) for q in quotes):
			out[iid] = "the words the checker copied are in none of its quotes"
	return out


BOX_VERDICT = {"": "true", "debate": "disputed", "errata": "untrue"}


def _box_verdict(view):
	out = {}
	for iid, item in view.items.items():
		if item.attributed:
			continue
		wrong = [f["id"] for f in _named(view, item) if verdict(f, view.context) not in (BOX_VERDICT[item.box], "not-found")]
		if wrong:
			out[iid] = f"a {item.box or 'plain'} item names only {BOX_VERDICT[item.box]} facts, and {', '.join(wrong)} is not"
	return out


def _unexplained_term(view):
	return {iid: f"uses {', '.join(terms)} before it is explained" for iid, terms in view.unexplained.items() if iid in view.items and terms}


def _ban(view):
	out = {}
	if view.context.mode != "recommend":
		return out
	for pick in view.picks:
		rows = [(iid, view.items[iid]) for iid in pick if iid in view.items]
		for iid, item in rows:
			facts = _named(view, item)
			names = [f.get("pick", "") for f in facts] + ([item.text] if item.label else [])
			composer = next(filter(None, (domains.banned_composer(n, view.context.question) for n in names)), None)
			era = domains.banned_era(" ".join([item.text, *(f["statement"] for f in facts)]))
			if composer or era:
				out[iid] = f"hits the ban on {composer or era}"
	return out


RULES = {
	"fact-or-no-fact": _fact_or_no_fact,
	"factless-digit": _factless_digit,
	"factless-quotation": _factless_quotation,
	"factless-capital": _factless_capital,
	"label-names": _label_names,
	"facts-exist": _facts_exist,
	"source-rule": _source_rule,
	"attributed-source": _attributed_source,
	"checker-verdict": _checker_verdict,
	"exact-text": _exact_text,
	"words-in-quote": _words_in_quote,
	"box-verdict": _box_verdict,
	"unexplained-term": _unexplained_term,
	"ban": _ban,
}


def violations(view):
	"""item id -> what it breaks."""
	out = {}
	for name, rule in RULES.items():
		for iid, message in rule(view).items():
			out.setdefault(iid, []).append(f"{name}: {message}")
	return out


# ---------------------------------------------------------------- a chapter after removals


class Whole(NamedTuple):
	mode: str
	items: dict  # the surviving items
	title: str | None  # item id, None where the page shows no chapter title
	answer: str | None
	terms: list  # the terms the plan has it explain
	content: list  # ids of the body items it was written with


def _title_kept(whole):
	return ["its title"] if whole.title is not None and whole.title not in whole.items else []


def _answer_kept(whole):
	return ["its answer"] if whole.mode != "verify" and whole.answer not in whole.items else []


def _term_kept(whole):
	explained = {normalize_text(i.explains) for i in whole.items.values() if i.explains and normalize_text(i.explains) in normalize_text(i.text)}
	return [f"the term {term}" for term in whole.terms if normalize_text(term) not in explained]


def _items_kept(whole):
	return [] if not whole.content or any(iid in whole.items for iid in whole.content) else ["all its items"]


CHAPTER_RULES = {"title-kept": _title_kept, "answer-kept": _answer_kept, "term-kept": _term_kept, "items-kept": _items_kept}


def losses(whole):
	"""What a chapter has lost that makes it stuck."""
	return [lost for rule in CHAPTER_RULES.values() for lost in rule(whole)]


# ---------------------------------------------------------------- the page at publishing

PAGE_RULES = {
	"chapters-present": lambda page: [f"chapter {n} is planned and not in the page" for n in page.get("planned", []) if n not in page.get("finished", [])],
	"quotes-on-page": lambda page: [f"{q['url']}: {q['gone']}: {q['quote']!r}" for q in page.get("quotes", []) if q["gone"]],
	"doi-retracted": lambda page: [f"{d['url']}: DOI {d['doi']} is retracted" for d in page.get("dois", []) if d["state"] == "retracted"],
}


def page_problems(page):
	return [problem for rule in PAGE_RULES.values() for problem in rule(page)]
