"""Publishing: the gate, the pages, the commit and the live test (`rr publish`, and `rr resume` after it).

The commit is found on master by its subject, so a run killed after the push goes on at the live test,
and a run whose live test failed renders the same checked text again.
"""

import hashlib
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import chapter, cli, gate, site, workspace
from . import fetch as pages
from . import run as runs
from .publish import HOME_INDEX, GitPublisher, PublishError, _ok, default_live_fetch, live_check_until, rendered_files
from .remove import resolve_footprint

GONE_STATUS = (404, 410)
LONG_CHAPTER = 600


def publish(layout, *, reader, drop_source=None, fetch=None, sleep=time.sleep):
	"""`reader` goes to the page readers; `fetch` and `sleep` are the live test's."""
	record = workspace.read_json(layout.published, {})
	run = runs.Run(layout, **reader)
	try:
		if record.get("live"):
			print(f"{layout.topic} is published:")
			_print_urls(run, record["pages"])
			return cli.DONE
		publisher = GitPublisher(run.meta["site_root"], state_root=layout.state_root)
		message = f"Publish {run.mode} {layout.topic} ({run.meta['id']})"
		commit = publisher.standing(message)
		if commit is None:
			passed = _gate(run, reader, drop_source)
			if passed is None:
				return cli.WAITING
			chapters, dois = passed
			_report(run, chapters, dois)
			date = record.get("date") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
			record = {"date": date, "live": False, "pages": _render(run, chapters, date)}
			workspace.write_json(layout.published, record)
			commit = publisher.publish(record["pages"], layout.site, message, generated=HOME_INDEX, after=lambda: _tidy(publisher.main_root, layout.topic, record["pages"]))
		return _live(run, publisher, commit, record, fetch or default_live_fetch, sleep)
	except PublishError as exc:
		print(f"error: publish failed: {exc}")
		return cli.FAILED
	finally:
		run.close()


# ---------------------------------------------------------------- the gate


def _gate(run, reader, drop_source):
	"""(the finished chapters, their DOIs) once every publish rule holds; else None, with what to do printed."""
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
			quotes, dois, waits = _read_again(run, again, cited)
			if waits:
				for why in waits:
					print(f"publishing waits: {why}")
				print(f"Nothing is removed. Publish again later, or drop a source: rr publish --topic {topic} --drop-source <url>")
				return None
			if not gate.page_problems({"quotes": quotes, "dois": dois}):
				return chapters, dois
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
	"""Every cited source once more: its quotes with why each is gone, its DOIs, and why publishing must wait."""

	def one(url):
		saved = run.reader.page(url)
		gone, wait = _recheck(again, url, saved, list(cited[url]))
		found = sorted({*saved.record["dois"], *(again.record(url) or {}).get("dois", [])})
		dois = [{"url": url, "doi": doi, "state": pages.retraction(doi, again.http_get)} for doi in found]
		waits = [f"{url}: {wait}"] if wait else []
		waits += [f"{url}: Crossref could not be reached for DOI {d['doi']}" for d in dois if d["state"] == "unreachable"]
		return [{"url": url, "quote": quote, "gone": gone.get(quote, "")} for quote in cited[url]], dois, waits

	with ThreadPoolExecutor(runs.SOURCE_WORKERS) as pool:
		results = list(pool.map(one, cited))
	return tuple([row for result in results for row in result[part]] for part in range(3))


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


def _report(run, chapters, dois):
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
	for d in dois:
		if d["state"] == "not-covered":
			print(f"not covered by Crossref: {d['doi']} ({d['url']})")


# ---------------------------------------------------------------- the pages


def _shown_url(run, url):
	"""A source as the page names it: the owner's own file or pasted text only by its hash."""
	if pages.kind_of(url) != "file":
		return url
	text = next(iter(run.reader.page(url).texts.values()), "")
	return f"the owner's own text, withheld (sha256 {hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]})"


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
			row = sources[q["url"]] = {"id": f"src{len(sources) + 1}", "url": _shown_url(run, q["url"]), "publisher": q["publisher"], "tier": tier, "status": status, "fail_reason": q.get("why", "")}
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
	out = chapter.lesson_body(ch.tree, shown, str(ch.number), lambda ids: [_fact_id(ch.number, fid) for fid in ids])
	answer = ch.tree.get("answer")
	out["title"] = shown[ch.tree["title"]].text
	out["answer"] = {"id": f"s{ch.number}-{answer[1:]}", "text": shown[answer].text, "claims": [_fact_id(ch.number, f) for f in shown[answer].facts], "stances": gate.stances(shown[answer])} if answer else None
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
		published = main_root / topic / "index.html"
		if published.is_file():
			# The topic index keeps what was added to it by hand.
			(out / topic).mkdir(parents=True, exist_ok=True)
			shutil.copyfile(published, out / topic / "index.html")
		kind = plan.get("kind") or site.read_course_kind(main_root / topic)
		title = None
		for number, ch in enumerate(chapters, 1):
			claims, sources, machine = _docs(run, [ch])
			site.write_lesson(out, lesson([_part(ch)], machine, chapter=number), claims, sources, topic_title=plan["title"], kind=kind, record=record)
	return rendered_files(out)


def _tidy(root, topic, keep):
	"""Under the publish lock, after the pull and the copy: drop the topic's files this publish did not
	write, then rebuild the home index from the whole clone. Returns the deletions to commit."""
	deleted = []
	for path in resolve_footprint(root, topic):
		rel = path.relative_to(root).as_posix()
		if rel in keep:
			continue
		path.unlink(missing_ok=True)
		# Only a tracked file can be committed as a deletion.
		if _ok(root, "ls-files", "--error-unmatch", "--", rel):
			deleted.append(rel)
	site.regenerate_index(root)
	return deleted


# ---------------------------------------------------------------- the live test


def _print_urls(run, names):
	base = run.meta["site_url"].rstrip("/")
	for rel in names:
		if rel.endswith(".html"):
			print(f"  {base}/{rel}")


def _live(run, publisher, commit, record, get, sleep):
	root, base = publisher.main_root, run.meta["site_url"].rstrip("/")
	expected = {rel: site.lf((root / rel).read_bytes()) for rel in (*record["pages"], *HOME_INDEX)}
	problems, attempts = live_check_until(get, base, expected, publisher.deleted_in(commit.sha), sleep)
	if problems:
		publisher.revert(commit)
		print(f"the live test failed after {attempts} attempt(s):")
		for problem in problems:
			print(f"  {problem}")
		print(f"the publish was reverted on master. `rr resume --topic {run.layout.topic}` publishes the same checked text again.")
		return cli.FAILED
	workspace.write_json(run.layout.published, {**record, "live": True})
	print("published:")
	_print_urls(run, record["pages"])
	return cli.DONE
