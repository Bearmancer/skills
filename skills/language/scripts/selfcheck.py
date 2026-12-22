"""The check bar of language.py: `uv run selfcheck.py [name part]`.

Each case runs the script against made-up answers of the three sites, shaped as their docs describe them, and compares what it
prints. No case touches the network. Needs httpx. Exit 0 only when every case passes.
"""

from pathlib import Path
import contextlib, io, re, runpy, sys, unicodedata

import httpx

SCRIPT = Path(__file__).with_name("language.py")
LUA_ERROR = '<strong class="error"><span class="scribunto-error" id="mw-scribunto-error-0">Lua error in Module:x at line 1: no page.</span></strong>'
CITE_ERROR = '<span class="error mw-ext-cite-error" lang="en" dir="ltr">Cite error: no text</span>'
RED_LINK = '<a href="/w/index.php?title=Template:der&amp;action=edit&amp;redlink=1" class="new" title="Template:der (page does not exist)">Template:der</a>'
CASES = []


def case(fn):
	CASES.append((fn.__name__, fn))
	return fn


def same(got, want):
	assert got == want, f"got {got!r}, want {want!r}"


def has(text, *parts):
	for part in parts:
		assert part in text, f"{part!r} not in {text[:700]!r}"


def lacks(text, *parts):
	for part in parts:
		assert part not in text, f"{part!r} in {text[:700]!r}"


def english(*etymologies):
	heads = ["Etymology"] if len(etymologies) == 1 else [f"Etymology {n}" for n in range(1, len(etymologies) + 1)]
	return "==English==\n\n" + "\n".join(f"==={h}===\n{e}\n\n====Verb====\n# To do.\n" for h, e in zip(heads, etymologies, strict=True)) + "\n==French==\n\n===Etymology===\nFrom Old French.\n"


def html(wikitext):
	"""What MediaWiki makes of plain lines, list items, references and ready-made HTML."""
	notes, out = [], []
	wikitext = re.sub(r"<ref>(.*?)</ref>", lambda m: notes.append(m[1]) or f'<sup class="reference">[{len(notes)}]</sup>', wikitext)
	for line in filter(None, wikitext.splitlines()):
		line = re.sub(r"<ref:.*?>(?=\}\})", "", line)  # an inline modifier, which the template itself consumes
		out.append(line if line.startswith("<div") else f"<ul><li>{line[1:].strip()}</li></ul>" if line[0] == "*" else f"<p>{line}\n</p>")
	return '<div class="mw-content-ltr mw-parser-output" lang="en" dir="ltr">' + "\n".join(out) + '<div class="mw-references-wrap"><ol class="references">' * bool(notes) + "".join(f"<li>{n}</li>" for n in notes) + "</div>"


def wiktionary(pages, moves):
	"""The two calls of its API. `moves` maps a redirect to its target."""

	def answer(request):
		if request.method == "POST":
			return {"parse": {"text": html(dict(httpx.QueryParams(request.content.decode()))["text"])}}
		found, normalized, redirects = {}, [], []
		for asked in request.url.params["titles"].split("|"):
			title = " ".join(unicodedata.normalize("NFC", asked).replace("_", " ").split())
			if title != asked:
				normalized.append({"fromencoded": False, "from": asked, "to": title})
			if title in moves and "redirects" in request.url.params:
				redirects.append({"from": title, "to": moves[title]})
				title = moves[title]
			text = f"#REDIRECT [[{moves[title]}]]" if title in moves else pages.get(title)
			found[title] = {"title": title} | ({"missing": True} if text is None else {"revisions": [{"slots": {"main": {"content": text}}}]} if text else {})
		return {"query": {k: v for k, v in (("normalized", normalized), ("redirects", redirects)) if v} | {"pages": list(found.values())}}

	return answer


def run(*argv, pages=None, moves=None, **sites):
	"""Exit code and output; `sites` overrides the answer of datamuse, wiktionary or openlibrary: a body, a status, or a function of the request."""
	answers = {"datamuse": [], "wiktionary": wiktionary(pages or {}, moves or {}), "openlibrary": 500} | sites

	def handler(request):
		answer = answers[request.url.host.split(".")[-2]]
		answer = answer(request) if callable(answer) else answer
		if isinstance(answer, Exception):
			raise answer
		return httpx.Response(answer, text="<html>") if isinstance(answer, int) else httpx.Response(200, json=answer)

	out, err, code = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", newline="\n"), io.StringIO(), 0
	client, argv_before = httpx.AsyncClient, sys.argv
	httpx.AsyncClient = lambda **kwargs: client(transport=httpx.MockTransport(handler), **kwargs)
	sys.argv = [str(SCRIPT), *argv]
	try:
		with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
			runpy.run_path(str(SCRIPT), run_name="__main__")
	except SystemExit as e:
		code = e.code if isinstance(e.code, int) else int(e.code is not None)
		err.write(e.code if isinstance(e.code, str) else "")
	finally:
		httpx.AsyncClient, sys.argv = client, argv_before
	out.flush()
	return code, out.buffer.getvalue().decode("utf-8") + err.getvalue()


def entry(etymology, word="urge"):
	"""The line of one typed word whose page holds this etymology."""
	return run(f"{word}, zzz", pages={word: etymology if etymology.startswith("=") else english(etymology)})[1].splitlines()[1]


def book(title="A Novel", text="the {{{urge}}} was", year="1851", **fields):
	field = {"identifier": ["novel00"], "meta_title": [title], "meta_year": [year] if year else []} | {k: [v] for k, v in fields.items()}
	return {"fields": field} | ({"highlight": {"text": [text]}} if text else {})


def shelf(*hits, **extra):
	return {"hits": {"total": 900, "hits": list(hits)}} | extra


@case
def one_word_prints_it_and_its_candidates():
	asked = []
	words = [{"word": "Urge", "tags": ["n"]}, {"word": "press", "tags": ["syn", "v", "f:88.1"]}, {"word": "egg on"}]
	code, out = run("urge", pages={"urge": english("From Latin urgeō."), "press": english("From Latin pressāre.")}, datamuse=lambda r: asked.append(dict(r.url.params)) or words)
	same((code, out.splitlines()), (0, ["Source: Wiktionary", "urge [] | From Latin urgeō.", "press ['syn', 'v', 'f:88.1'] | From Latin pressāre.", "egg on [] | no Wiktionary entry"]))
	same(asked, [{"ml": "urge", "max": "40", "md": "pf"}])


@case
def several_words_print_only_those():
	code, out = run("salary,", "salt", pages={"salary": english("From salārium."), "salt": english("From sealt.")}, datamuse=500)
	same((code, out.splitlines()), (0, ["Source: Wiktionary", "salary [] | From salārium.", "salt [] | From sealt."]))


@case
def every_word_of_a_long_list_gets_its_own_line():
	names = [f"w{i}" for i in range(45)]
	code, out = run(", ".join(names), pages={n: english(f"From root {n}.") for n in names})
	same((code, out.splitlines()[1:]), (0, [f"{n} [] | From root {n}." for n in names]))


@case
def case_stays_as_typed():
	same(run("March, zzz", pages={"march": english("From marchier.")})[1].splitlines()[1], "March [] | no Wiktionary entry")


@case
def a_page_without_english_etymology_says_so():
	same(entry("==French==\n\n===Etymology===\nFrom Latin."), "urge [] | no English etymology on its Wiktionary page")
	same(entry("<div></div>"), "urge [] | no etymology prose on its Wiktionary page")


@case
def spaced_headings_are_still_headings():
	same(entry("== English == \n\n=== Etymology === \nFrom Latin.\n"), "urge [] | From Latin.")


@case
def a_redirect_is_followed_and_named():
	line = run("ax, zzz", pages={"axe": english("From Old English æx.")}, moves={"ax": "axe"})[1].splitlines()[1]
	same(line, "ax [] | (redirects to axe) From Old English æx.")


@case
def typing_variants_find_the_page():
	page = english("From even.")
	for typed, title in (("cafe\u0301", "café"), ("egg  on", "egg on"), ("egg_on", "egg on"), ("e’en", "e'en"), ('"egg on"', "egg on")):
		code, out = run(f"{typed}, zzz", pages={title: page})
		same((code, out.splitlines()[1]), (0, f"{title} [] | From even."))


@case
def each_numbered_etymology_is_labelled():
	same(entry(english("From bera.", "From beran."), "bear"), "bear [] | [Etymology 1] From bera. [Etymology 2] From beran.")


@case
def a_long_first_etymology_leaves_room_for_the_second():
	long = "From Old English. " * 100
	line = run("carry", pages={"bear": english(long, "From beran.")}, datamuse=[{"word": "bear"}])[1].splitlines()[2]
	has(line, "[Etymology 1] From Old English.", " […] [Etymology 2] From beran.")
	assert len(line) < 700, len(line)


@case
def typed_words_print_whole_and_candidates_say_they_are_cut():
	long = "From Old English. " * 100 + "The end."
	lines = run("urge", pages={"urge": english(long), "press": english(long)}, datamuse=[{"word": "press"}])[1].splitlines()
	has(lines[1], "The end.")
	assert lines[2].endswith("[…]") and len(lines[2]) < 700, lines[2][-40:]


@case
def list_items_are_kept():
	has(entry("Either:\n* from Latin urgeō\n* from Greek eírgō"), "Either: from Latin urgeō from Greek eírgō")


@case
def references_stay_out():
	same(entry("From Latin.<ref>A Dictionary, page 5</ref>"), "urge [] | From Latin.")
	has(run("urge, salt", pages={"urge": english("From Latin.<ref>Skeat, 1550</ref>"), "salt": english("From sealt.")})[1] + "\n", "salt [] | From sealt.\n")
	same(entry("{{inh|en|enm|urgen<ref:{{R:x}}>}}, from Latin.<ref>Skeat</ref>"), "urge [] | {{inh|en|enm|urgen}}, from Latin.")


@case
def nothing_else_goes_without_a_marker():
	for text in ("From Latin (Old English wrecan; see also work).", "Related: wreak. First attested in 1550.", "From wrek (see Y, attested 1200)."):
		same(entry(text), f"urge [] | {text}")
	same(entry("<div>Notice</div>From Latin urgeō."), "urge [] | Notice From Latin urgeō.")
	same(entry("<div><blockquote>From Latin.</blockquote><table><tr><td>From Greek.</td></tr></table></div>"), "urge [] | From Latin. From Greek.")
	same(entry('<div class="etytree NavFrame"><div>Etymology tree</div></div>From Latin.'), "urge [] | […] From Latin.")


@case
def comments_do_not_hide_or_add_an_etymology():
	same(entry("==English==<!-- x -->\n===Etymology===<!-- keep -->\nFrom Latin.\n<!--\n===Etymology 9===\nOld.\n-->"), "urge [] | From Latin.")


@case
def a_template_that_fails_leaves_a_visible_gap():
	for error in (LUA_ERROR, CITE_ERROR, RED_LINK):
		same(entry(f"From {error}, from Latin urgeō."), "urge [] | From [not rendered], from Latin urgeō.")


@case
def an_entry_that_is_only_errors_was_not_read():
	for error in (LUA_ERROR, RED_LINK, f"<div>{LUA_ERROR}</div>"):
		code, out = run("urge, zzz", pages={"urge": english(error)})
		same((code, out.splitlines()[1]), (1, "urge [] | READ FAILED (Wiktionary render error)"))


@case
def an_unread_page_is_never_no_entry():
	code, out = run("urge, salt", pages={"urge": "", "salt": english("From sealt.")})
	same((code, out.splitlines()[1:]), (1, ["urge [] | READ FAILED (no content)", "salt [] | From sealt."]))
	for answer, tag in ((429, "HTTP 429"), (httpx.ReadTimeout("slow"), "ReadTimeout"), ({"error": {"code": "ratelimited", "info": "wait"}}, "API error ratelimited"), ([], "TypeError")):
		code, out = run("urge, salt", wiktionary=answer)
		same((code, out.splitlines()[1:]), (1, [f"{w} [] | READ FAILED ({tag})" for w in ("urge", "salt")]))


@case
def no_candidates_is_said():
	same(run("urge", pages={"urge": english("From Latin.")})[1].splitlines()[0], "Datamuse: read, no candidates.")


@case
def a_failed_datamuse_still_prints_the_word():
	for answer, tag in ((403, "HTTP 403"), ({"error": "API key required"}, "API error API key required"), ({"message": "key"}, "TypeError"), (httpx.ConnectError("no"), "ConnectError")):
		code, out = run("urge", pages={"urge": english("From Latin.")}, datamuse=answer)
		same((code, out.splitlines()), (1, [f"DATAMUSE FAILED: {tag}. Typed word only.", "Source: Wiktionary", "urge [] | From Latin."]))


@case
def a_passage_prints_with_its_source():
	asked = []
	hits = shelf(book(text="felt the {{{urge}}}  to\ngo", meta_creator="Doe, J.", meta_languageSorter="English"), *[book()] * 6)
	code, out = run("--attest", "urge", openlibrary=lambda r: asked.append(r.url.params["q"]) or hits)
	same((code, asked, out.count("Work: ")), (0, ['"urge"'], 5))
	has(
		out,
		"Source: https://openlibrary.org/search/inside.json?q=%22urge%22 ",
		"5 of 7 qualifying passages in the first 7 of 900 hits\n\nWork: ",
		"Work: A Novel | Doe, J. | language: English\nDate: 1851 (year of this scanned edition",
		"Link: https://archive.org/details/novel00?q=urge\nPassage (OCR): felt the urge to go\n",
	)


@case
def only_the_form_as_typed_counts():
	code, out = run("--attest", "urge", openlibrary=shelf(book(text="{{{urged}}} on"), book(text="re-{{{urge}}}"), book("Dictionary of Slang"), book("Word Power"), book(year=None)))
	same(code, 0)
	has(out, "No qualifying passage in the first 5 of 900 hits (skipped: 2 without the form as typed, 2 titled like a word book, 1 undated)")


@case
def passages_match_however_accents_and_apostrophes_are_stored():
	has(run("--attest", "café", openlibrary=shelf(book(text="the {{{cafe\u0301}}} was")))[1], "Passage (OCR): the café was")
	for typed in ("e'en", "e’en"):
		has(run("--attest", typed, openlibrary=shelf(book(text="and {{{e’en}}} now")))[1], "Passage (OCR): and e’en now")


@case
def quotes_around_the_phrase_are_not_part_of_it():
	has(run("--attest", '"the urge"', openlibrary=shelf(book(text="{{{the urge}}} was")))[1], "Passage (OCR): the urge was")


@case
def a_hit_without_a_highlight_does_not_spoil_the_rest():
	unlinked = book()
	del unlinked["fields"]["identifier"]
	code, out = run("--attest", "urge", openlibrary=shelf(book(text=None), unlinked, book(), timed_out=True))
	same(code, 0)
	has(out, "partial search)", "1 of 1 qualifying passages in the first 3 of 900 hits (skipped: 1 without the form as typed, 1 without a link)", "Passage (OCR): the urge was")


@case
def an_unread_search_is_never_no_passage():
	for answer, tag in ((503, "HTTP 503"), ({"error": {"type": "x"}}, "API error unnamed"), (shelf(timed_out=True), "API error partial search"), (shelf(_shards={"failed": 1}), "API error partial search"), ([], "TypeError")):
		code, out = run("--attest", "urge", openlibrary=answer)
		same((code, out.strip()), (1, f"READ FAILED ({tag}): Open Library full-text search was not read"))


@case
def nothing_to_look_up_is_a_usage_error():
	for argv in ([], [" , "], ["--attest"], ["--help"], ["urge", "--attest"]):
		code, out = run(*argv)
		same(code, 2)
		has(out, "usage: language.py")
		lacks(out, "Source:")


@case
def a_suffix_is_a_word():
	same(run("-ness, zzz", pages={"-ness": english("From -nes.")})[1].splitlines()[1], "-ness [] | From -nes.")


def verdict(fn):
	try:
		fn()
		return ""
	except Exception as e:  # noqa: BLE001 - a case fails on any error
		return f"{type(e).__name__}: {str(e)[:900]}"


sys.stdout.reconfigure(encoding="utf-8")
chosen = [c for c in CASES if "".join(sys.argv[1:2]) in c[0]]
failed = [f"{name}: {reason}" for name, fn in chosen if (reason := verdict(fn))]
print(*(f"FAIL {line}" for line in failed), f"{len(chosen) - len(failed)} of {len(chosen)} passed", sep="\n")
raise SystemExit(bool(failed) or not chosen)
