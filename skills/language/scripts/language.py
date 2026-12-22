"""Prints synonym candidates (Datamuse), English etymologies (Wiktionary) and dated passages (Open Library); the agent judges.

SKILL.md and selfcheck.py quote the output markers: change all three together. Exit 1: a source was not read. Exit 2: usage.
"""

import asyncio
import re
import sys
import unicodedata
from collections import Counter
from html.parser import HTMLParser

import httpx

USAGE = """usage: language.py "<word or phrase>"            the word and its Datamuse candidates
       language.py "<word>, <word>, ..."         only those words
       language.py --attest "<word or phrase>"   passages that use it"""
AGENT = {"User-Agent": "language-skill/1.0"}
WIKTIONARY = "https://en.wiktionary.org/w/api.php"
BATCH, CANDIDATE_CUT = 21, 600
GAP, CUT = "[not rendered]", "[…]"
BAD_ANSWER = (httpx.HTTPError, LookupError, TypeError, AttributeError, ValueError)


class ApiError(ValueError):
	pass


def why(e):
	return f"HTTP {e.response.status_code}" if isinstance(e, httpx.HTTPStatusError) else f"API error {e}" if isinstance(e, ApiError) else type(e).__name__


async def read(c, method, url, **kwargs):
	r = await c.request(method, url, headers=AGENT, **kwargs)
	r.raise_for_status()
	body = r.json()
	# MediaWiki sends its errors with HTTP 200.
	if isinstance(body, dict) and (error := body.get("error")):
		raise ApiError(error.get("code", "unnamed") if isinstance(error, dict) else error)
	return body, r.url


def clean(term):
	return " ".join(unicodedata.normalize("NFC", term).replace("’", "'").replace("_", " ").strip(' "“”').split())


def sections(wikitext):
	"""The English etymology sections as (number or "", wikitext)."""
	wikitext = re.sub(r"<!--.*?-->", "", wikitext, flags=re.DOTALL)
	english = re.search(r"^==[ \t]*English[ \t]*==[ \t]*$(.*?)(?=^==[^=]|\Z)", wikitext, re.MULTILINE | re.DOTALL)
	found = re.findall(r"^===+[ \t]*Etymology[ \t]*(\d*)[ \t]*===+[ \t]*$(.*?)(?=^==|\Z)", english[1] if english else "", re.MULTILINE | re.DOTALL)
	# Parsed away from its page, a sense link has nothing to point at.
	return [(n, re.sub(r"\{\{(?:senseno|sno)\|[^{}]*\}\}", "This sense", part)) for n, part in found]


class Prose(HTMLParser):
	"""All text of a rendered section. What it leaves out on purpose is references and styles; a box or a failed template leaves a marker."""

	SILENT, BOX, ERROR = r"\b(?:mw-references-wrap|references|reference)\b", r"\b(?:NavFrame|etytree)\b", r"(?:^|\s)error\b|scribunto-error"
	INLINE = {"a", "abbr", "b", "bdi", "cite", "i", "em", "small", "span", "strong", "sub", "sup"}
	VOID = {"br", "img", "hr", "link", "meta", "wbr", "input", "source"}

	def __init__(self, html):
		super().__init__()
		self.text, self.skipping, self.depth = [], None, 0
		self.feed(html)
		self.close()

	def handle_starttag(self, tag, attrs):
		attrs = dict(attrs)
		css = attrs.get("class") or ""
		if self.skipping:
			self.depth += tag == self.skipping
			return
		self.text.append("" if tag in self.INLINE else " ")
		failed = re.search(self.ERROR, css) or (attrs.get("title") or "").startswith("Template:")
		box = tag == "figure" or re.search(self.BOX, css)
		if tag not in self.VOID and (failed or box or tag in {"style", "script"} or re.search(self.SILENT, css)):
			self.skipping, self.depth = tag, 1
			self.text.append(GAP if failed else f" {CUT} " if box and tag != "figure" else "")

	def handle_endtag(self, tag):
		if self.skipping:
			self.depth -= tag == self.skipping
			if not self.depth:
				self.skipping = None
		else:
			self.text.append("" if tag in self.INLINE else " ")

	def handle_data(self, data):
		if not self.skipping:
			self.text.append(data)


def prose(html):
	return " ".join("".join(Prose(html).text).split())


def note(parts, cut):
	"""One word's (number, prose) sections on one line; `cut` characters are shared evenly between them."""
	if not any(re.search(r"\w", text.replace(GAP, "")) for _, text in parts):
		return "READ FAILED (Wiktionary render error)" if any(GAP in text for _, text in parts) else "no etymology prose on its Wiktionary page"
	share = cut // len(parts) if cut else None
	return " ".join((f"[Etymology {n}] " if n else "") + (text if not share or len(text) <= share else f"{text[:share].rstrip()} {CUT}") for n, text in parts)


async def etymologies(c, words, whole):
	form = {"format": "json", "formatversion": 2}
	text, wanted, reason = {}, {}, "no content"
	try:
		body, _ = await read(c, "GET", WIKTIONARY, params=form | {"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main", "redirects": 1, "titles": "|".join(words)})
		query = body["query"]
		pages = {p["title"]: p for p in query["pages"]}
		hops = {h["from"]: h["to"] for h in query.get("normalized", []) + query.get("redirects", [])}
		moved = {}
		for i, word in enumerate(words):
			title = word
			for _ in hops:
				title = hops.get(title, title)
			moved[word] = f"(redirects to {title}) " if title != word else ""
			page = pages.get(title, {})
			if page.get("missing"):
				text[word] = "no Wiktionary entry"
			elif "revisions" in page:
				if parts := sections(page["revisions"][0]["slots"]["main"]["content"]):
					wanted[i] = parts
				else:
					text[word] = moved[word] + "no English etymology on its Wiktionary page"
		if wanted:
			blob = "\n\n".join(f"<div>@@{i}.{j}@@</div>\n{part}" for i, parts in wanted.items() for j, (_, part) in enumerate(parts))
			body, _ = await read(c, "POST", WIKTIONARY, data=form | {"action": "parse", "contentmodel": "wikitext", "prop": "text", "text": blob})
			chunks = re.split(r"@@(\d+\.\d+)@@", body["parse"]["text"])
			html = dict(zip(chunks[1::2], chunks[2::2], strict=True))
			for i, parts in wanted.items():
				rendered = [(n, prose(html[key]) if (key := f"{i}.{j}") in html else GAP) for j, (n, _) in enumerate(parts)]
				text[words[i]] = moved[words[i]] + note(rendered, None if words[i] in whole else CANDIDATE_CUT)
	except BAD_ANSWER as e:
		reason = why(e)
	return {word: text.get(word, f"READ FAILED ({reason})") for word in words}


async def candidates(c, term):
	body, _ = await read(c, "GET", "https://api.datamuse.com/words", params={"ml": term, "max": 40, "md": "pf"})
	return {w["word"]: w.get("tags", []) for w in body if w["word"].lower() != term.lower()}


async def words(c, terms):
	tags, failed = {t: [] for t in terms}, False
	if len(tags) == 1:
		try:
			tags |= (more := await candidates(c, terms[0]))
			if not more:
				print("Datamuse: read, no candidates.")
		except BAD_ANSWER as e:
			failed = True
			print(f"DATAMUSE FAILED: {why(e)}. Typed word only.")
	names = list(tags)
	batches = await asyncio.gather(*(etymologies(c, names[i : i + BATCH], terms) for i in range(0, len(names), BATCH)))
	text = {word: line for batch in batches for word, line in batch.items()}
	print("Source: Wiktionary")
	for word in names:
		print(f"{word} {tags[word]} | {text[word]}")
	return int(failed or any("READ FAILED" in line for line in text.values()))


async def attest(c, term):
	literal = re.compile(rf"(?<![\w-]){re.escape(term)}(?![\w-])", re.IGNORECASE)
	found, skipped = [], Counter()
	try:
		body, url = await read(c, "GET", "https://openlibrary.org/search/inside.json", params={"q": f'"{term}"'}, timeout=60)
		hits, total = body["hits"]["hits"], body["hits"]["total"]
		for hit in hits:
			field = {key: value[0] for key, value in hit["fields"].items() if value}
			title = field.get("meta_title", "untitled")
			passages = (" ".join(re.sub(r"\{\{\{|\}\}\}", "", unicodedata.normalize("NFC", t)).split()) for t in hit.get("highlight", {}).get("text", []))
			passage = next((p for p in passages if literal.search(p.replace("’", "'"))), None)
			if not passage:
				skipped["without the form as typed"] += 1
			elif re.search(r"dictionar|thesaurus|glossar|vocabular|lexic|spelling|crossword|wordsmanship|\bwords?\b", title, re.IGNORECASE):
				skipped["titled like a word book"] += 1
			elif "meta_year" not in field:
				skipped["undated"] += 1
			elif "identifier" not in field:
				skipped["without a link"] += 1
			else:
				link = httpx.URL(f"https://archive.org/details/{field['identifier']}", params={"q": term})
				found.append(f"Work: {title} | {field.get('meta_creator', 'author not given')} | language: {field.get('meta_languageSorter', 'not given')}\nDate: {field['meta_year']} (year of this scanned edition per its Internet Archive record; not first publication)\nLink: {link}\nPassage (OCR): {passage}")
		partial = body.get("timed_out") or body.get("_shards", {}).get("failed")
		if partial and not found:
			raise ApiError("partial search")
	except BAD_ANSWER as e:
		print(f"READ FAILED ({why(e)}): Open Library full-text search was not read")
		return 1
	print(f"Source: {url} (Open Library full-text search of Internet Archive scans; relevance order, not date order{'; partial search' if partial else ''})")
	left_out = f" (skipped: {', '.join(f'{n} {reason}' for reason, n in skipped.items())})" if skipped else ""
	print(f"{f'{min(len(found), 5)} of {len(found)} qualifying passages' if found else 'No qualifying passage'} in the first {len(hits)} of {total} hits{left_out}")
	print(*(f"\n{passage}" for passage in found[:5]), sep="\n", end="")
	return 0


async def main(args):
	attesting = args[:1] == ["--attest"]
	args = args[attesting:]
	text = " ".join(args)
	terms = list(filter(None, map(clean, [text] if attesting else text.split(","))))
	if not terms or any(a.startswith("--") for a in args):
		print(USAGE, file=sys.stderr)
		return 2
	async with httpx.AsyncClient(timeout=20) as c:
		return await (attest(c, terms[0]) if attesting else words(c, terms))


sys.stdout.reconfigure(encoding="utf-8")
raise SystemExit(asyncio.run(main(sys.argv[1:])))
