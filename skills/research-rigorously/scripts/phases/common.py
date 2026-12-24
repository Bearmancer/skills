import contextlib
import hashlib
import json
import re
import sys
import threading
from pathlib import Path
from urllib.parse import urlparse

from .. import agents, domains, driver, ledger, log_attempt, registry, urlaudit, workspace
from ..fetch import MEDIA_SUFFIXES, TEXT_SUFFIXES, FetchResult, decide, once
from ..workspace import normalize_url, source_kinds, tier_for

INPUT_SUFFIXES = (".pdf", *TEXT_SUFFIXES, *MEDIA_SUFFIXES)
PATH_TOKEN = re.compile(r"\"([^\"]+)\"|'([^']+)'|(\S+)")
VARIANTS = ("supporting", "opposing", "primary", "other-language")
MAX_QUOTE_WORDS = ledger.MAX_QUOTE_WORDS
MAX_CLAIM_WORDS = 45
MAX_SOURCE_CHARS = 60000
MAX_SOURCES_PER_ROUND = 6
# A claims ask states a maximum: this many times what its caller can keep, which leaves room for rejected and duplicate claims.
ASK_CLAIMS_FACTOR = 3
_MAXIMA_LOCK = threading.Lock()


def find_inputs(prompt):
	found = list(urlaudit.extract_urls(prompt))
	for m in PATH_TOKEN.finditer(prompt):
		token = (m[1] or m[2] or m[3]).strip(",;()")
		if token.lower().endswith(INPUT_SUFFIXES) and not re.match(r"https?://", token):
			path = Path(token).expanduser()
			if path.exists() and str(path) not in found:
				found.append(str(path))
	return found


def bind_domain(ctx, d):
	ctx.step_data.setdefault("domain", domains.domain_for(d.state.mode or "learn", d.state.prompt))


def host_of(url):
	return re.sub(r"^www\.", "", urlparse(url).netloc.lower()) or "unknown"


def chunks(text, limit):
	out = [""]
	for line in text.splitlines(keepends=True):
		if out[-1] and len(out[-1]) + len(line) > limit:
			out.append("")
		out[-1] += line
	return out


def pieces(ctx, row, text):
	found = chunks(text, MAX_SOURCE_CHARS)
	kept = found[: ctx.cfg.max_source_chunks]
	if skipped := sum(map(len, found[len(kept) :])):
		print(f"{row['id']}: piece limit {ctx.cfg.max_source_chunks} skipped {skipped} of {len(text)} characters", file=sys.stderr)
	return kept


def store_source(ctx, url, res, *, kind, publisher, language=None, authority=None):
	tier = tier_for(ctx.reg, kind, url)
	with ctx.ledger.lock:
		if not res.ok:
			return ctx.ledger.add_source(
				url,
				kind=kind,
				tier=tier,
				publisher=publisher,
				status="failed",
				fail_reason=res.error or "unspecified",
			)
		row = ctx.ledger.add_source(
			url,
			kind=kind,
			tier=tier,
			publisher=publisher,
			language=language,
			authority=authority,
			retrieved_at=ctx.stamp(),
		)
		if row.get("raw_path") and ctx.raw.get(row["raw_path"]) is not None:
			return row
		row["raw_path"], row["content_hash"] = ctx.raw.put(row["id"], res.text)
		row.setdefault("retrieved_at", ctx.stamp())
		return row


def source_text(ctx, row):
	return ctx.raw.get(row.get("raw_path")) or ""


class Extracted:
	def __init__(self):
		self.claims = []
		# New claims only: a duplicate already in the ledger is not one.
		self.new = 0
		self.opinions = 0
		self.predictions = 0
		self.dropped = 0
		self.ignored = []
		# The stated maximum a reading reached, or 0.
		self.full = 0


def _count(value):
	return value if isinstance(value, int) and value >= 0 else 0


def split_maximum(total, parts):
	"""`total` claims over `parts` asks, as evenly as it goes; every ask gets at least 1."""
	return [max(1, total // parts + (i < total % parts)) for i in range(parts)]


def source_maxima(ctx, reply, total):
	"""Each listed source's part of a discovery task's claim maximum, by normalized URL.

	Split over the URLs the reply lists, not the pages read so far, so a page that arrives on a later resume has its part.
	"""
	listed = [str(s.get("url") or "").strip() for s in (reply.get("sources") or [])[:MAX_SOURCES_PER_ROUND] if isinstance(s, dict)]
	urls = list(dict.fromkeys(normalize_url(u) for u in listed if re.match(r"https?://", u) and not domains.banned_host(u, ctx.step_data.get("domain", "general"))))
	return dict(zip(urls, split_maximum(total, len(urls))))


def first_maximum(ctx, focus, piece, maximum):
	"""The maximum the first ask of this page under this `focus` line stated; `maximum` on that first ask.

	Kept beside `run/`, so a resume, a raised budget and `start --restart` write the same ask and find its reply (ADR 0052).
	"""
	layout = getattr(ctx, "layout", None)
	if layout is None:
		return maximum
	key = hashlib.sha256(f"{focus}\0{piece}".encode()).hexdigest()[:16]
	with _MAXIMA_LOCK:
		try:
			kept = json.loads(layout.claim_maxima.read_text(encoding="utf-8"))
		except (OSError, ValueError):
			kept = {}
		if key not in kept:
			kept[key] = maximum
			workspace._atomic_write(layout.claim_maxima, json.dumps(kept, sort_keys=True) + "\n")
		return kept[key]


def extract_claims(ctx, row, *, origin, step, evidence, text=None, max_new=None, credit=None, question=None, misconceptions_about=None, task_max=None):
	"""Claims from one source, at most `max_new` new ones.

	With `credit` (a callback that records a claim for the calling task and returns
	the task's running total), `max_new` is the task's whole share instead: every
	claim the task gets back, a replayed duplicate included, counts against it, so
	the share holds across resumes (ADR 0052).

	`question` is what the claims must serve; `misconceptions_about` is the cluster whose reported misconceptions the
	claims must be. The user's own inputs carry neither, so nothing filters them.
	`task_max` is this source's part of a discovery task's maximum, split over its pieces; without it, each piece's
	ask states its own maximum.
	"""
	out = Extracted()
	text = source_text(ctx, row) if text is None else text

	def room_left(total=None):
		left = ctx.cfg.max_claims - len(ctx.ledger.claims)
		if max_new is not None:
			left = min(left, max_new - (total if total is not None else 0))
		return left

	room = room_left(credit(None) if credit else None)
	if room <= 0:
		return out
	# The pieces are independent: every one is asked in one wave, and no claim is
	# taken until all have answered, so the order claims are added in never depends
	# on which answer came first.
	found = pieces(ctx, row, text)
	label, about = ("question", question) if question else ("misconceptions about", misconceptions_about)
	focus = f"{label}: {' '.join(about.split())}\n" if about else ""
	# A maximum comes from the share or the budget, never the ledger count: an ask that
	# changed between resumes would miss its answered reply.
	maxima = split_maximum(task_max, len(found)) if task_max else [ASK_CLAIMS_FACTOR * (ctx.cfg.max_claims if max_new is None else max_new)] * len(found)
	kept = [(i, piece, first_maximum(ctx, focus, piece, maximum)) for i, (piece, maximum) in enumerate(zip(found, maxima), 1)]

	def ask_piece(item):
		i, piece, maximum = item
		head = f"max claims: {maximum}\n{focus}"
		try:
			return agents.call(ctx.runner, "extractor", "claims", head + agents.source_block(piece), f"{step}.k{i}", required=("claims",))
		except agents.Unanswerable:
			return None  # no evidence from this source piece

	replies, wait = driver.gather(kept, ask_piece)
	if wait:
		raise wait
	out.full = next((maximum for (_i, _piece, maximum), data in zip(kept, replies) if data and len(data["claims"] or []) >= maximum), 0)
	for (_i, piece, _maximum), data in zip(kept, replies):
		if room <= 0:
			break
		if data is None:
			continue
		skipped = data.get("skipped") or {}
		out.opinions += _count(skipped.get("opinions"))
		out.predictions += _count(skipped.get("predictions"))
		out.ignored += [str(x) for x in (data.get("ignored_instructions") or [])]
		for item in data["claims"] or []:
			if not isinstance(item, dict):
				out.dropped += 1
				continue
			claim_text = " ".join(str(item.get("text", "")).split())
			quote = " ".join(str(item.get("quote", "")).split())
			locator = str(item.get("locator") or "").strip()
			if not claim_text or len(claim_text.split()) > MAX_CLAIM_WORDS or not quote or len(quote.split()) > MAX_QUOTE_WORDS or not ctx.raw.contains(piece, quote):
				out.dropped += 1
				continue
			cluster = " ".join(str(item.get("cluster") or "").split()) or "General"
			with ctx.ledger.lock:
				if room <= 0 or (len(ctx.ledger.claims) >= ctx.cfg.max_claims and not credit):
					break
				claim, created = ctx.ledger.add_claim(claim_text, origin, cluster, [locator] if locator else None)
				if evidence and locator:
					ctx.ledger.add_evidence(claim["id"], row["id"], "supports", locator, quote)
				out.claims.append(claim)
				if created:
					out.new += 1
				room = room_left(credit(claim)) if credit else room - (1 if created else 0)
	if out.ignored:
		ctx.step_data.setdefault("ignored", []).extend({"source": row["id"], "text": t[:200]} for t in out.ignored)
	return out


def _note_full(d, source, maximum):
	"""A reading of the user's own input that returned its stated maximum may have left claims out: say so. Nothing is read again."""
	if not maximum:
		return
	noted = d.state.context.setdefault("claims_may_be_missing", [])
	if source not in noted:
		noted.append(source)
		print(f"claims may be missing: {source}: a reading returned its maximum of {maximum} claims", file=sys.stderr)


def extract_input(ctx, d, sid, *, origin, step, evidence, max_new=None, credit=None):
	row = ctx.ledger.source(sid)
	chapters = [ch for ch in d.state.context.get("media_chapters", []) if ch["source"] == sid]
	if not chapters:
		got = extract_claims(ctx, row, origin=origin, step=step, evidence=evidence, max_new=max_new, credit=credit)
		_note_full(d, row["url"], got.full)
		return got
	total = Extracted()
	waits = []
	for ch in chapters:
		if credit and max_new is not None and credit(None) >= max_new:
			break
		try:
			got = extract_claims(ctx, row, origin=origin, evidence=evidence, step=f"{step}.ch{ch['n']}", text=ctx.raw.get(ch["raw_path"]) or "", max_new=max_new, credit=credit)
		except driver.NeedsAgent as exc:
			waits += exc.asks  # the other chapters are asked in the same wave
			continue
		ch["claim_ids"] = list(dict.fromkeys([*ch["claim_ids"], *(c["id"] for c in got.claims)]))
		total.claims += got.claims
		total.new += got.new
		total.opinions += got.opinions
		total.predictions += got.predictions
		total.dropped += got.dropped
		total.ignored += got.ignored
		total.full = total.full or got.full
	_note_full(d, row["url"], total.full)
	if waits:
		raise driver.NeedsAgent(waits)
	return total


def valid_drop_path(ctx, value):
	"""A fetch drop is admitted only when it sits in this topic's sources/ dir."""
	try:
		path = Path(value).resolve()
		path.relative_to(ctx.drop_dir.resolve())
	except (ValueError, OSError):
		return None
	return path if path.is_file() else None


READ_LIST_MAX = 100


def read_urls_line(ctx, step):
	"""The payload line naming pages this run already read, so a searcher cites them and never fetches them again (ADR 0015).

	The list is fixed when the step's ask is first built (as `verify._steer`): pages read
	later in the wave would otherwise change the ask's hash, and its reply would never be
	found. At most READ_LIST_MAX, most recent first.
	"""
	if getattr(ctx, "ledger", None) is None:
		return ""
	path = ctx.ledger.dir / "read-lists" / f"{step}.json"
	try:
		urls = json.loads(path.read_text(encoding="utf-8"))
	except (OSError, ValueError):
		with ctx.ledger.lock:
			read = list(dict.fromkeys(s["url"] for s in reversed(ctx.ledger.sources) if s.get("status") == "read"))
		urls = {"urls": read[:READ_LIST_MAX], "unlisted": max(len(read) - READ_LIST_MAX, 0)}
		workspace._atomic_write(path, json.dumps(urls))
	if not urls["urls"]:
		return ""
	more = f"- ({urls['unlisted']} older pages not listed)\n" if urls["unlisted"] else ""
	return "pages this run already read (to cite one, list its url in `sources` with no `file`; never fetch or save these again):\n" + "\n".join(f"- {u}" for u in urls["urls"]) + "\n" + more


_IN_FLIGHT = set()
_IN_FLIGHT_CV = threading.Condition()


@contextlib.contextmanager
def in_flight(ctx, url):
	"""Hold a URL while one thread reads it (ADR 0015, never fetch twice).

	Rounds overlap in one wave (every claim's, and a round's evidence beside the next
	round's search); a thread that finds the URL held waits, then finds the page read
	and reuses it instead of fetching it again.
	"""
	key = (id(ctx.ledger), normalize_url(url))
	with _IN_FLIGHT_CV:
		_IN_FLIGHT_CV.wait_for(lambda: key not in _IN_FLIGHT)
		_IN_FLIGHT.add(key)
	try:
		yield
	finally:
		with _IN_FLIGHT_CV:
			_IN_FLIGHT.discard(key)
			_IN_FLIGHT_CV.notify_all()


def take_sources(ctx, reply, pending=None):
	"""Read every source a reply lists; returns (row, text) for each that was read.

	A fetch still waiting for the agent's answer skips only its own source: the others
	are read in the same pass (whole waves). Its asks go to `pending` when the caller
	has more asks to raise beside them, else they are raised once the rest is done.
	"""
	kinds = set(source_kinds(ctx.reg))
	out = []
	waits = []
	for src in (reply.get("sources") or [])[:MAX_SOURCES_PER_ROUND]:
		if not isinstance(src, dict):
			continue
		url = str(src.get("url") or "").strip()
		if not re.match(r"https?://", url):
			continue
		kind = src.get("kind") if src.get("kind") in kinds else "unknown"
		publisher = str(src.get("publisher") or host_of(url))
		authority = src.get("authority") if src.get("authority") in ("designer", "publisher") else None
		if domains.banned_host(url, ctx.step_data.get("domain", "general")):
			store_source(ctx, url, FetchResult(False, error="streaming service: banned on music runs"), kind="unknown", publisher=host_of(url))
			continue
		with in_flight(ctx, url):
			settled = next((s for s in ctx.ledger.sources if s["status"] == "read" and normalize_url(s["url"]) == normalize_url(url)), None)
			if settled is not None:
				stored = source_text(ctx, settled)
				if stored.strip():
					# Already read: no refetch and no further surface (ADR 0015).
					out.append((settled, stored))
					continue
			text, path = "", None
			if src.get("file"):
				path = valid_drop_path(ctx, str(src["file"]))
				text = path.read_text(encoding="utf-8", errors="replace") if path else ""
			text = text or str(src.get("text") or "")
			try:
				# The searcher's saved copy stands in for a paid re-read when the free routes fail (ADR 0032).
				res = ctx.fetcher.read(url, ctx, saved=text or None)
			except driver.NeedsAgent as exc:
				# The drop file stays: the agent's own copy is still needed when this fetch fails.
				waits += exc.asks
				continue
			if path:
				path.unlink(missing_ok=True)
			if not res.ok:
				ctx.step_data.setdefault("fetch_failures", []).append({"url": url, "routes": res.failures or [{"tool": "ladder", "code": (res.error or "failed")[:160]}]})
			row = store_source(ctx, url, res, kind=kind, publisher=publisher, language=src.get("language"), authority=authority)
			if row["status"] == "read":
				out.append((row, source_text(ctx, row)))
	for bad in reply.get("failed") or []:
		if not isinstance(bad, dict):
			continue
		url = str(bad.get("url") or "").strip()
		if url:
			store_source(ctx, url, FetchResult(False, error=str(bad.get("reason") or "unspecified")), kind="unknown", publisher=host_of(url))
	if waits:
		if pending is None:
			raise driver.NeedsAgent(waits)
		pending.extend(waits)
	return out


def log_reply_attempts(ctx, reply, claim, round_no, allowed=None, earlier=frozenset()):
	problems = []
	seen = {_attempt_key(a) for a in ctx.ledger.attempts()}
	for item in reply.get("attempts") or []:
		if not isinstance(item, dict):
			problems.append(f"attempt entry is not a mapping: {str(item)[:80]}")
			continue
		try:
			record = log_attempt.build_record(
				ctx.reg,
				claim=claim,
				round_no=round_no,
				surface=str(item.get("surface") or ""),
				route=str(item.get("route") or ""),
				url=str(item.get("url") or ""),
				status=str(item.get("status") or ""),
				query_variant=str(item.get("query_variant") or "supporting"),
				error_class=str(item["error_class"]) if item.get("error_class") else None,
			)
		except log_attempt.AttemptError as exc:
			problems.append(f"{item.get('surface') or '?'}: {exc}")
			continue
		if allowed is not None and record["paradigm"] not in allowed:
			problems.append(f"{record['surface']}: paradigm {record['paradigm']} is outside this round's {sorted(allowed)}")
			continue
		if record["paradigm"] in earlier:
			problems.append(f"{record['surface']}: paradigm {record['paradigm']} was used in an earlier round")
			continue
		if _attempt_key(record) in seen:
			continue
		seen.add(_attempt_key(record))
		ctx.ledger.append_attempt(record)
	return problems


def _attempt_key(a):
	fields = ("claim", "round", "surface", "route", "url", "status", "query_variant")
	return tuple(str(a.get(k)) for k in fields)


def _reported_class(reply, err):
	"""The error class the agent put on the attempt row for this error's surface and URL, or None."""
	for a in reply.get("attempts") or []:
		if isinstance(a, dict) and a.get("surface") == err.get("surface") and a.get("error_class") and (not err.get("url") or a.get("url") == err.get("url")):
			return str(a["error_class"])
	return None


def handle_errors(ctx, reply, step):
	if not reply.get("errors"):
		return []
	return once(ctx.ledger.dir, step, reply, lambda: _decide(ctx, reply))


def _decide(ctx, reply):
	seen = ctx.step_data.setdefault("seen", set())
	surfaces = registry.surfaces(ctx.reg)
	decisions = []
	for err in reply["errors"]:
		surf = surfaces.get(str(err.get("surface") or ""))
		if surf is None:
			continue
		decisions.append(decide(surf.server, error_class=_reported_class(reply, err), status=err.get("status"), code=err.get("code"), url=str(err.get("url") or ""), seen=seen).action)
	return decisions


def state_ctx(d, key, default):
	return d.state.context.setdefault(key, default)
