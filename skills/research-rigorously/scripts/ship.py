"""Publishing: the gate, the pages, the commit and the live test (`rr publish`, and `rr resume` after it).

The commit is found on master by its subject, so a run killed after the push goes on at the live test.
A run whose live test failed reads every source again and publishes again. A run whose pages are live
deletes its own state.
"""

import contextlib
import hashlib
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

from . import chapter, cli, gate, site, workspace
from . import fetch as pages
from . import run as runs
from .publish import HOME_INDEX, GitPublisher, PublishError, default_live_fetch, live_check_until, rendered_files, topic_lock
from .remove import resolve_footprint

GONE_STATUS = (404, 410)
LONG_CHAPTER = 600


def publish(layout, *, reader, drop_source=None, fetch=None, sleep=time.sleep):
	"""`reader` goes to the page readers; `fetch` and `sleep` are the live test's."""
	with topic_lock(layout):
		record = workspace.read_json(layout.published, {})
		if record.get("live"):
			print(f"{layout.topic} is published:")
			_print_urls(record["site_url"], record["pages"])
			code = cli.DONE
		else:
			code = _publish(layout, record, reader, drop_source, fetch or default_live_fetch, sleep)
		# Only now: everything it has to say is said, and the reader has let go of the saved pages.
		if code == cli.DONE:
			clear_state(layout)
		return code


def clear_state(layout):
	"""Delete what this run made under the state root, the owner's saved text with it. `publish.json` goes
	last: while it says the pages are live, the next command finishes a deletion a kill cut short."""
	for folder in (layout.sources, layout.site, layout.reread, *layout.root.glob("ch[0-9]*")):
		if folder.exists():
			shutil.rmtree(folder)
	left = [p for name in ("plan", "run", "publish") for p in layout.root.glob(f".{name}.json.*")]
	for path in (layout.plan, layout.run, *left, layout.published):
		path.unlink(missing_ok=True)
	with contextlib.suppress(OSError):
		layout.root.rmdir()


def _publish(layout, record, reader, drop_source, fetch, sleep):
	run = runs.Run(layout, **reader)
	try:
		publisher = GitPublisher(run.meta["site_root"], state_root=layout.state_root)
		message = f"Publish {run.mode} {layout.topic} ({run.meta['id']})"
		commit = publisher.standing(message)
		if commit is None:
			if why := site.reserved(publisher.main_root, layout.topic):
				raise PublishError(why)
			passed = _gate(run, reader, drop_source)
			if passed is None:
				return cli.WAITING
			chapters, dois, dead = passed
			_report(run, chapters, dois, dead)
			date = record.get("date") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
			record = {"date": date, "live": False, "pages": _render(run, chapters, date), "site_url": run.meta["site_url"]}
			workspace.write_json(layout.published, record)
			commit = publisher.apply(message, lambda: _writes(publisher.main_root, layout.topic, layout.site, record["pages"]))
		elif "pages" not in record:
			# publish.json is gone: the commit says what it wrote.
			record = {"pages": publisher.written_in(commit.sha), "site_url": run.meta["site_url"]}
		return _live(run, publisher, commit, record, fetch, sleep)
	except PublishError as exc:
		print(f"error: publish failed: {exc}")
		return cli.FAILED
	finally:
		run.close()


# ---------------------------------------------------------------- the gate


def _gate(run, reader, drop_source):
	"""(the finished chapters, their DOIs, the links a plain fetch could not open) once every publish rule
	holds; else None, with what to do printed."""
	topic = run.layout.topic
	shutil.rmtree(run.layout.reread, ignore_errors=True)
	again = pages.Reader(run.layout.reread, launcher=run.meta.get("launcher"), **reader)
	try:
		while True:
			outcomes = run.evaluate()
			chapters = [o for _e, o in outcomes if isinstance(o, runs.Chapter)]
			if gate.page_problems({"planned": [e["id"] for e, _o in outcomes], "finished": [c.number for c in chapters]}):
				cli.report(outcomes, topic)
				return None
			cited = _cited(chapters)
			if drop_source:
				if drop_source not in cited:
					raise ValueError(f"no cited quote comes from {drop_source}")
				for ch in chapters:
					ch.add_late([(drop_source, quote) for quote in cited[drop_source]])
				drop_source = None
				continue
			quotes, dois, waits, dead = _read_again(run, again, cited)
			if waits:
				for why in waits:
					print(f"publishing waits: {why}")
				print(f"Nothing is removed. Publish again later, or drop a source: rr publish --topic {topic} --drop-source <url>")
				return None
			if not gate.page_problems({"quotes": quotes, "dois": dois}):
				return chapters, dois, dead
			retracted = {d["url"] for d in dois if d["state"] == "retracted"}
			for ch in chapters:
				ch.add_late([(q["url"], q["quote"]) for q in quotes if q["gone"] or q["url"] in retracted])
	finally:
		again.close()


def _used(ch):
	"""The facts the page rests on: those a shown item names, and in a fact-check every claim."""
	named = {fid for item in ch.shown().values() for fid in item.facts}
	return [fact for fid, fact in ch.facts.items() if fid in named or fact.get("claim")]


def _cited(chapters):
	"""url -> the quotes of it that count for a fact the page rests on."""
	out = {}
	for ch in chapters:
		for fact in _used(ch):
			for stance in gate.STANCES:
				for q in gate.counting(fact, stance, ch.run.context):
					out.setdefault(q["url"], {})[q["quote"]] = None
	return out


def _read_again(run, again, cited):
	"""Every cited source once more: its quotes with why each is gone, its DOIs, why publishing must wait,
	and the link when a plain fetch could not open it."""

	def one(url):
		saved = run.reader.page(url)
		gone, wait = _recheck(again, url, saved, list(cited[url]))
		found = sorted({*saved.record["dois"], *(again.record(url) or {}).get("dois", [])})
		dois = [{"url": url, "doi": doi, "state": pages.retraction(doi, again.http_get)} for doi in found]
		waits = [f"{url}: {wait}"] if wait else []
		waits += [f"{url}: Crossref could not be reached for DOI {d['doi']}" for d in dois if d["state"] == "unreachable"]
		status = (again.record(url) or {}).get("status")
		dead = [url] if status is not None and (status == 0 or status >= 500) else []
		return [{"url": url, "quote": quote, "gone": gone.get(quote, "")} for quote in cited[url]], dois, waits, dead

	with ThreadPoolExecutor(runs.SOURCE_WORKERS) as pool:
		results = list(pool.map(one, cited))
	return tuple([row for result in results for row in result[part]] for part in range(4))


def _recheck(again, url, saved, quotes):
	"""(quote -> why it is gone, why publishing must wait) for one source.

	Only a page that was read without the quote, or that answers 404 or 410, loses it. A route that
	held it before and fails now proves nothing.
	"""
	if saved.record["kind"] == "file":
		return {}, ""
	try:
		if _unchanged(again, url, saved.record):
			return {}, ""
	except pages.Unreadable as exc:
		return {}, str(exc)
	page = again.read(url, quotes)
	if (status := page.record.get("status")) in GONE_STATUS:
		return dict.fromkeys(quotes, f"HTTP {status}"), ""
	gone, wait = {}, ""
	for quote in quotes:
		if page.locate(quote):
			continue
		if all(route in page.texts for route, text in saved.texts.items() if gate.find_words(text, quote)):
			gone[quote] = "the quote is not on the page"
		else:
			wait = page.why()
	return gone, wait


def _unchanged(again, url, record):
	"""True when the saved text of a file or video still stands, so it is not read again."""
	if record["kind"] == "video":
		return again.video_info(url).get("duration") == record.get("duration")
	if not record.get("digest"):
		return False
	response = again.http_get(url, pages.MAX_FILE)
	if response.status in GONE_STATUS:
		return False
	if response.status != 200 or response.cut:
		why = f"download cut off ({response.cut})" if response.cut else response.error or f"HTTP {response.status}"
		raise pages.Unreadable(f"the link does not open: {why}")
	return hashlib.sha256(response.body).hexdigest() == record["digest"]


def _report(run, chapters, dois, dead):
	"""What the gate took out or could not vouch for, for the agent to pass on."""
	for ch in chapters:
		head = f"chapter {ch.number} ({ch.entry['title']})"
		shown = ch.shown()
		for text, why in ch.removed.values():
			print(f"removed: {text} [{head}: {'; '.join(why)}]")
		for line in sorted(set(ch.banned)):
			print(f"dropped pick: {line}")
		for url in dict.fromkeys(q["url"] for fact in ch.facts.values() for q in fact["quotes"] if not q["found"]):
			page = run.reader.page(url)
			if not page.read:
				print(f"unread page: {url}: {page.why()}")
		for item in shown.values():
			if not item.facts:
				print(f"no fact: {item.text}")
		words = sum(len(item.text.split()) for item in shown.values())
		if words > LONG_CHAPTER:
			print(f"over {LONG_CHAPTER} words: {head}: {words} words")
		for line in sorted(set(ch.ignored)):
			print(f"ignored instruction: {line}")
		if ch.counts["crashed"] or ch.counts["retries"]:
			print(f"chapter {ch.number}: {ch.counts['crashed']} helper(s) lost to a crash, {ch.counts['retries']} retry(ies)")
	for url in dead:
		print(f"link did not answer a plain fetch: {url}")
	for d in dois:
		if d["state"] == "not-covered":
			print(f"not covered by Crossref: {d['doi']} ({d['url']})")


# ---------------------------------------------------------------- the pages


def _shown_url(run, url):
	"""A source as the page names it: the owner's own file or pasted text only by its hash, no local path."""
	if pages.kind_of(url) != "file":
		return url
	if url != run.input:
		return "a local file, withheld"
	text = next(iter(run.reader.page(url).texts.values()), "")
	return f"the owner's own text, withheld (sha256 {hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]})"


def _publisher_of(run, url):
	"""A source's name on the page: its link's host, never a helper's words."""
	if pages.kind_of(url) != "file":
		return (urlparse(url).hostname or "").removeprefix("www.")
	return "the owner's own input" if url == run.input else "a local file"


def _fact_id(number, fid):
	"""Every chapter numbers its facts from the start: a page that joins chapters needs them apart."""
	return f"{number}-{fid}"


def _docs(run, chapters):
	"""(the claims, the sources, whether any quote is from a machine transcript) behind one page."""
	claims, sources, machine = [], {}, False

	def source(q, status):
		row = sources.get(q["url"])
		if row is None:
			tier = "T1" if q["kind"] in gate.T1 else "T2" if q["kind"] in gate.T2 else "T3"
			row = sources[q["url"]] = {"id": f"src{len(sources) + 1}", "url": _shown_url(run, q["url"]), "publisher": _publisher_of(run, q["url"]), "tier": tier, "status": status, "fail_reason": q.get("public", "")}
		return row["id"]

	for ch in chapters:
		for fact in _used(ch):
			evidence = []
			for stance in gate.STANCES:
				for q in gate.counting(fact, stance, run.context):
					evidence.append({"source": source(q, "read"), "locator": q["locator"], "quote": q["quote"], "stance": stance})
					machine = machine or q["machine"]
			claims.append({"id": _fact_id(ch.number, fact["id"]), "claim": bool(fact.get("claim")), "status": gate.verdict(fact, run.context), "text": fact["statement"], "anchors": [str(fact["at"])] if fact.get("at") else [], "evidence": evidence})
	for ch in chapters:
		for fact in ch.facts.values():
			for q in fact["quotes"]:
				if not q["found"]:
					source(q, "failed")
	return {"claims": claims}, {"sources": list(sources.values())}, machine


def _part(ch):
	"""A chapter in the renderer's shape."""
	shown = ch.shown()

	def cite(item):
		return [(_fact_id(ch.number, fid), gate.stances(item, gate.verdict(ch.facts[fid], ch.run.context))) for fid in item.facts]

	out = chapter.lesson_body(ch.tree, shown, str(ch.number), cite)
	title = shown[ch.tree["title"]]
	out["title"], out["cites"] = title.text, cite(title)
	out["answer"] = chapter.sentence_of(ch.tree.get("answer"), shown, str(ch.number), cite)
	out["layout"] = ch.tree["layout"]
	return out


def _render(run, chapters, date):
	"""Write the run's pages into its own site directory; return their names."""
	plan, mode, topic = run.plan, run.mode, run.layout.topic
	out, main_root = run.layout.site, Path(run.meta["site_root"])
	shutil.rmtree(out, ignore_errors=True)
	out.mkdir(parents=True)
	site.sync_assets(out, main_root)
	record = {"date": date}
	title = plan["title"] if len(chapters) > 1 else None

	def lesson(parts, machine, **extra):
		return {"topic": topic, "mode": mode, "subject": plan["subject"], "title": title or parts[0]["title"], "parts": parts, "machine": machine, **extra}

	if mode == "verify":
		claims, sources, machine = _docs(run, chapters)
		parts = []
		for ch in chapters:
			part = _part(ch)
			part["claims"] = [_fact_id(ch.number, fid) for fid, fact in ch.facts.items() if fact.get("claim")]
			part["body"] = {_fact_id(ch.number, cid): sentences for cid, sentences in part["body"].items()}
			parts.append(part)
		meta = {"title": title or parts[0]["title"], "slug": topic, "date": date[:10], "input_ref": _shown_url(run, run.input), "skipped": sum(ch.skipped for ch in chapters), "machine": machine}
		site.write_verify(out, claims, sources, meta, parts, record=record)
	elif mode in site.SINGLE_MODES:
		claims, sources, machine = _docs(run, chapters)
		site.write_single(out, lesson([_part(ch) for ch in chapters], machine), claims, sources, record=record)
	else:
		kind = plan.get("kind") or site.read_course_kind(main_root / topic)
		title = None
		for number, ch in enumerate(chapters, 1):
			claims, sources, machine = _docs(run, [ch])
			site.write_lesson(out, lesson([_part(ch)], machine, chapter=number), claims, sources, topic_title=plan["title"], kind=kind, record=record)
	return rendered_files(out)


def _writes(root, topic, source, names):
	"""What the publish commit holds: the run's pages, and a deletion for each page they replace."""
	return {**{rel: (source / rel).read_bytes() for rel in names}, **dict.fromkeys(_replaced(root, topic, names))}


def _replaced(root, topic, kept):
	"""Publishing a topic replaces all its pages, whatever their mode: every one not written now goes."""
	return [rel for path in resolve_footprint(root, topic) if (rel := path.relative_to(root).as_posix()) not in kept]


# ---------------------------------------------------------------- the live test


def _print_urls(site_url, names):
	for rel in names:
		if rel.endswith(".html"):
			print(f"  {site_url.rstrip('/')}/{rel}")


def _live(run, publisher, commit, record, get, sleep):
	root, base = publisher.main_root, run.meta["site_url"].rstrip("/")
	deleted = publisher.deleted_in(commit.sha) if commit.sha != commit.base else []
	expected = {rel: site.lf((root / rel).read_bytes()) for rel in record["pages"]}
	index = {}
	for rel in HOME_INDEX:
		text = (root / rel).read_text(encoding="utf-8")
		index[rel] = ([p for p in record["pages"] if f'"{p}"' in text], [p for p in deleted if f'"{p}"' not in text])
	problems, attempts = live_check_until(get, base, expected, deleted, sleep, index)
	if problems:
		# Said first: whatever becomes of the revert, the owner knows what is wrong with the live pages.
		print(f"the live test failed after {attempts} attempt(s):")
		for problem in problems:
			print(f"  {problem}")
		try:
			publisher.revert(commit)
		except (PublishError, OSError) as exc:
			print(f"the pages are still up: the revert was refused: {exc}")
			_print_urls(record["site_url"], record["pages"])
			print(f"Settle that in {root}, then run `rr resume --topic {run.layout.topic}`: it tests the pages again, and reverts them if they still fail.")
			return cli.FAILED
		print(f"the publish was reverted on master. `rr resume --topic {run.layout.topic}` checks every source again and publishes again; unchanged pages need no helper.")
		return cli.FAILED
	workspace.write_json(run.layout.published, {**record, "live": True})
	for rel in deleted:
		print(f"deleted from the site: {rel}")
	print("published:")
	_print_urls(record["site_url"], record["pages"])
	return cli.DONE
