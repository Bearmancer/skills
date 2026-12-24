import hashlib
import http.client
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from collections import namedtuple
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urlparse

from . import agents, log_attempt, media, registry, workspace

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
BLOCKED_STATUS = (401, 403, 429, 503)
BLOCKED_NOT_RATE_LIMIT = tuple(str(code) for code in BLOCKED_STATUS if code != 429)
VIDEO_HOSTS = ("youtube.com", "youtu.be", "vimeo.com")
TEXT_SUFFIXES = (".txt", ".md", ".markdown", ".html", ".htm", ".vtt", ".srt")
MEDIA_SUFFIXES = (".mp3", ".wav", ".m4a", ".mp4", ".webm", ".mkv", ".ogg", ".flac")
MAX_BODY = 5_000_000


class FetchResult:
	def __init__(self, ok, text="", surface="", error=None, ocr_text="", visual=False, tried=None, duration=None, chapters=None, description=None, failures=None):
		self.__dict__.update(ok=ok, text=text, surface=surface, error=error, ocr_text=ocr_text, visual=visual, tried=tried if tried is not None else [], duration=duration, chapters=chapters, description=description, failures=failures if failures is not None else [])


HttpResponse = namedtuple("HttpResponse", "status body content_type error final", defaults=(b"", "", None, ""))


def http_fetch(url, headers, timeout=30.0, max_body=None, waits=(), sleep=time.sleep):
	if urlparse(url).scheme not in ("http", "https"):
		return HttpResponse(0, error="UnsupportedScheme")
	req = urllib.request.Request(quote(url, safe=":/?#[]@!$&'()*+,;=%~"), headers=headers)
	for wait in (*waits, None):
		try:
			with urllib.request.urlopen(req, timeout=timeout) as r:
				ct = (getattr(r, "headers", None) or {}).get("Content-Type", "")
				return HttpResponse(r.status, r.read(max_body), ct, final=r.geturl())
		except urllib.error.HTTPError as exc:
			return HttpResponse(exc.code, final=url)
		except (OSError, ValueError, http.client.HTTPException) as exc:
			if wait is None:
				return HttpResponse(0, error=type(exc).__name__, final=url)
			sleep(wait)


def default_http_get(url, timeout=30.0):
	return http_fetch(url, {"User-Agent": UA, "Accept": "text/html,application/pdf,*/*"}, timeout, MAX_BODY)


class _Text(HTMLParser):
	BLOCK = frozenset({"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "table", "ul", "ol", "dd", "dt"})
	SKIP = frozenset({"script", "style", "noscript", "svg", "head"})

	def __init__(self):
		super().__init__(convert_charrefs=True)
		self.parts = []
		self.skip = 0

	def handle_starttag(self, tag, attrs):
		if tag in self.SKIP:
			self.skip += 1
		elif tag in self.BLOCK:
			self.parts.append("\n")

	def handle_endtag(self, tag):
		if tag in self.SKIP and self.skip:
			self.skip -= 1
		elif tag in self.BLOCK:
			self.parts.append("\n")

	def handle_data(self, data):
		if not self.skip:
			self.parts.append(data)


def html_to_text(raw):
	parser = _Text()
	parser.feed(raw.decode("utf-8", errors="replace"))
	lines = (" ".join(line.split()) for line in "".join(parser.parts).splitlines())
	return "\n".join(line for line in lines if line)


TS = re.compile(r"(\d+):(\d+):(\d+)\.(\d+)")
VTT_TAG = re.compile(r"<[^>]*>")


def _video_info(out):
	for path in sorted(out.glob("*.info.json")):
		try:
			data = json.loads(path.read_text(encoding="utf-8"))
		except (OSError, ValueError):
			continue
		return {"duration": data.get("duration"), "chapters": data.get("chapters") or None, "description": data.get("description") or None}
	return {}


def vtt_to_text(raw):
	cues = []
	for block in raw.replace("\r\n", "\n").split("\n\n"):
		lines = block.strip().splitlines()
		m = TS.match(lines[0]) if lines else None
		if not m:
			continue
		t = int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]) + int(m[4]) / 1000
		cues.append((t, " ".join(VTT_TAG.sub("", " ".join(lines[1:])).split())))
	out = []
	prev = []
	for t, text in cues:
		toks = text.split()
		if not toks:
			continue
		overlap = next((j for j in range(min(len(toks), len(prev)), 0, -1) if prev[-j:] == toks[:j]), 0)
		prev = toks
		if toks[overlap:]:
			out.append(f"[{media.clock(t)}] {' '.join(toks[overlap:])}")
	return "\n".join(out)


def pages_text(text):
	pages = text.split("\f")
	if pages and not pages[-1].strip():
		pages.pop()
	marked = [f"[p. {i}]\n{p.strip()}" for i, p in enumerate(pages, 1) if p.strip()]
	return "\n\n".join(marked), len(pages)


SOFT_404 = re.compile(rb"page not found|404 not found|doesn.t exist|no longer available", re.I)
ROBOT_CHECK = re.compile(
	rb"just a moment\.\.\.|checking your browser|verify(?:ing)? (?:that )?you(?: are|.{1,8}re) (?:a )?human|are you a (?:robot|human)"
	rb"|you.{1,10} not a (?:robot|bot)\b|robot (?:check|or human)|unusual traffic from your|complete the security check"
	rb"|attention required! \| cloudflare|pardon our interruption|access to this page has been denied",
	re.I,
)
PAYWALL = re.compile(
	r"subscribe to (?:continue|keep) reading|to continue reading,? (?:please )?(?:subscribe|log ?in|sign ?in)"
	r"|this (?:article|story|content) is (?:only )?(?:available )?(?:to|for) (?:paid )?(?:subscribers|members)"
	r"|already a subscriber\?|create a free account to (?:continue|read)",
	re.I,
)
# A refusal page is short: a long page that mentions a robot check or a paywall is an article about one.
REFUSAL_MAX_WORDS = 400


def page_refusal(text):
	"""Why a fetched page is a refusal and not the page asked for, or None (ADR 0015).

	A robot or challenge page, a paywall, or a soft 404 saved as page text would
	otherwise be admitted as the source: the ladder treats it as blocked and moves on.
	"""
	words = len(text.split())
	if words >= REFUSAL_MAX_WORDS:
		return None
	raw = text.encode("utf-8", errors="replace")
	if ROBOT_CHECK.search(raw):
		return "robot-check page"
	if PAYWALL.search(text):
		return "paywall"
	if words < 150 and SOFT_404.search(raw[:4000]):
		return "soft 404"
	return None


def vendor_failure(text, url):
	try:
		data = json.loads(text)
	except ValueError:
		return None
	if not isinstance(data, dict) or data.get("results"):
		return None
	if data.get("error"):
		return str(data["error"])
	for item in data.get("failed_results") or []:
		if isinstance(item, dict) and item.get("url") == url:
			return str(item.get("error") or "failed")
	return None


# The launcher outcome contract: the one block of strings this module reads from the mcp-key-rotation
# skill. Their home is its `SKILL.md` ("Launcher outcome contract"); `decide` reads nothing else of it.
ROTATED_TEXT = "key rotated; retry once"
ROTATED_LINE = '"outcome": "rotated"'
SPENT_TEXT = re.compile(r"all \S+ keys spent")
SPENT_LINE = '"outcome": "spent"'
SPENT_REASON = "surface unavailable, skipped"

RETRY, NEXT_SURFACE, RATE_LIMITED = "retry", "next_surface", "rate_limited"
Decision = namedtuple("Decision", "action error_class")
_SEEN_LOCK = threading.Lock()

DEFAULT_RUN = subprocess.run


def digest(text):
	return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def once(run_dir, step, reply, handle):
	"""`handle()` for one reply, run once: a replay reads back what was decided."""
	seen = run_dir / f"{step}-{digest(repr(reply))}.handled"
	if seen.exists():
		return seen.read_text(encoding="utf-8").split()
	decisions = handle()
	seen.write_text(" ".join(decisions), encoding="utf-8")
	return decisions


def launcher_outcome(status, code):
	"""`rotated` or `spent` when a failure's status or code text carries a launcher outcome, else None."""
	text = " ".join(str(x) for x in (status, code) if x is not None).lower()
	if ROTATED_TEXT in text or ROTATED_LINE in text:
		return "rotated"
	if SPENT_LINE in text or SPENT_TEXT.search(text):
		return "spent"
	return None


def derive_class(status, code):
	"""The class a failure's own status and code text give when the reply named none: `unavailable`, `blocked` or None."""
	shown = " ".join(str(x) for x in (status, code) if x is not None).lower()
	if any(marker in shown for marker in registry.UNAVAILABLE_MARKERS):
		return registry.UNAVAILABLE
	if str(status).strip() in BLOCKED_NOT_RATE_LIMIT:
		return "blocked"
	return None


def _first_time(seen, key):
	with _SEEN_LOCK:
		if key in seen:
			return False
		seen.add(key)
		return True


def _no_evidence(status, code):
	return all(value is None or str(value).strip() in ("", "-", "None") for value in (status, code))


def _signature(status, code):
	token = re.split(r"[\s(]", str(code or "").strip(), maxsplit=1)[0]
	return f"{status}:{token}"


def decide(server, *, error_class, status, code, url, seen):
	"""What a failed call means for the walk: a `Decision(action, error_class)`; `error_class` is the one to log.

	`error_class` is the class the agent reported (discover and verify ask for one) or None (a fetch
	reply carries only route, status and code). `seen` holds the retries already spent in this run.
	First match wins, and the order is load-bearing: the discover instruction has the agent report a
	launcher outcome as `unavailable`, so a class row above the launcher rows would hide them.
	"""
	outcome = launcher_outcome(status, code)
	if outcome == "rotated":
		return Decision(RETRY if _first_time(seen, (server, "rotated", url)) else NEXT_SURFACE, registry.UNAVAILABLE)
	if outcome == "spent":
		return Decision(NEXT_SURFACE, registry.UNAVAILABLE)
	if error_class == "rate_limit" or str(status).strip() == "429":
		return Decision(RATE_LIMITED, "rate_limit")
	if error_class is None:
		error_class = derive_class(status, code)
	if error_class in (registry.UNAVAILABLE, "blocked"):
		return Decision(NEXT_SURFACE, error_class)
	if _no_evidence(status, code):
		return Decision(NEXT_SURFACE, "unknown")
	return Decision(RETRY if _first_time(seen, (server, _signature(status, code), url)) else NEXT_SURFACE, "unknown")


def is_video_url(url):
	host = urlparse(url).netloc.lower()
	return any(host == h or host.endswith("." + h) for h in VIDEO_HOSTS)


def is_local(source):
	return not re.match(r"https?://", source) and Path(source).expanduser().exists()


# Per-run page-read memory in the run dir: the host -> surface that last read it, and each read's outcome.
WINNERS = "winners.json"
READS = "reads.json"


def _load_json(ctx, name):
	path = ctx.ledger.dir / name
	if not path.exists():
		return {}
	try:
		data = json.loads(path.read_text(encoding="utf-8"))
		if not isinstance(data, dict):
			raise ValueError("not a JSON object")
		return data
	except (OSError, ValueError) as exc:
		print(f"{name} unreadable, starting empty: {path}: {exc}", file=sys.stderr)
		return {}


def _save_json(ctx, name, data):
	# Replaced with a retry: a wave task may be reading the file at this moment, which Windows refuses to replace.
	workspace._atomic_write(ctx.ledger.dir / name, json.dumps(data, sort_keys=True))


def budget_of(payload):
	"""The attempt budget a page-read ask carried, or None."""
	found = re.search(r"^attempt budget: at most (\d+) ", payload, re.M)
	return int(found[1]) if found else None


def _first_sight(ctx, step, answer):
	marker = ctx.ledger.dir / f"{step}-{digest(repr(answer))}.logged"
	if marker.exists():
		return False
	marker.parent.mkdir(parents=True, exist_ok=True)
	marker.touch()
	return True


def _record_routes(ctx, url, rows, surface=None):
	"""One link-failure row for a surface's walk of a URL: the surface and its server, then the routes it tried (ADR 0047)."""
	layout = getattr(ctx, "layout", None)
	if rows and layout is not None and url.startswith(("http://", "https://")):
		surf = registry.surfaces(ctx.reg).get(surface)
		layout.record_link_failure({"url": url, "topic": ctx.topic, "date": ctx.stamp(), "source": "fetch", "surface": surface, "server": surf.server if surf is not None else None, "routes": rows})


def _demote(ctx, url, surface, status, error_class):
	"""Remember across runs that `surface` failed for this host, when the host was the cause (ADR 0048).

	A missing tool, a key problem or a rate limit says nothing about the host: only a block, an empty
	page, or an unknown failure demotes. Demoted surfaces are tried last, never skipped.
	"""
	layout = getattr(ctx, "layout", None)
	if layout is not None and surface and (status in ("blocked", "empty") or error_class == "unknown"):
		layout.demote_host_route(url, surface)


class MissingCommand(FileNotFoundError):
	"""A program a read needs is not installed: it fails that read alone."""


class VideoFailed(Exception):
	"""No captions, and no audio that could be read: the video is not read."""


class PageReader:
	"""One page read (ADR 0048): the free routes the driver runs, a saved copy, then one ask for the agent's tools.

	The agent walks the `web-mcp-routing` skill's read and render rungs in that skill's order and under its wall rule;
	the driver names the servers, this host's memory and the attempt budget, then logs, demotes and remembers what
	the agent reports.
	"""

	def __init__(self, http_get=default_http_get, run_cmd=None, min_chars=200):
		self.http_get = http_get
		self.run_cmd = run_cmd or DEFAULT_RUN
		self.min_chars = min_chars
		# Wave tasks read pages from threads: winners.json and reads.json change under one lock.
		self._lock = threading.Lock()

	def _step_id(self, ctx, label, url):
		# Stable across a resume, so a replayed read finds the agent's reply.
		return f"{label}.{workspace.url_tag(url, workspace.naming_of(ctx))}"

	def _cmd(self, args, timeout=600.0):
		try:
			return self.run_cmd(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False)
		except FileNotFoundError as exc:
			# Windows leaves the missing program out of the error text.
			raise MissingCommand(f"{log_attempt.MISSING_PREFIX}{args[0]}") from exc

	def _or_unread(self, source, sid, ctx, read, *args, note=""):
		"""`read(*args)` by surface `sid`; a program that is not installed, or a video yt-dlp cannot give, fails this read alone, named in the run output and the `unavailable` list."""
		try:
			return read(*args)
		except (MissingCommand, VideoFailed) as exc:
			reason = str(exc)
			# Once per read: a second route or a repeat of the read finds the row and says nothing, unless `note` has news.
			new = not any(a.get("url") == source and a.get("reason") == reason for a in ctx.ledger.attempts())
			if new or note:
				print(f"{reason}: {'needed to read' if isinstance(exc, MissingCommand) else 'could not read'} {source}{note}", file=sys.stderr)
			if new:
				self._log(ctx, sid, next(iter(registry.surfaces(ctx.reg)[sid].routes)), source, "error", registry.UNAVAILABLE, reason=reason)
			return FetchResult(False, error=reason, tried=[sid])

	def _log(self, ctx, surface, route, url, status, error_class=None, content=None, reason=None, routes=None):
		surf = registry.surfaces(ctx.reg).get(surface)
		if surf is not None and route not in surf.routes:
			reason = f"reported route {route!r} is not a {surface} route; {reason or status}"
			route = next(iter(surf.routes), route)
		rec = log_attempt.build_record(ctx.reg, claim="fetch", round_no=1, surface=surface, route=route, url=url, status=status, query_variant="fetch", error_class=error_class, content=content, reason=reason, now=ctx.clock() if ctx.clock else None)
		ctx.ledger.append_attempt(rec)
		if status in ("error", "blocked", "empty"):
			_record_routes(ctx, url, routes or [{"route": route, "status": status, "code": reason or error_class or "no status from agent"}], surface)
			_demote(ctx, url, surface, status, error_class)

	def read_local(self, path, ctx):
		suffix = path.suffix.lower()
		if suffix == ".pdf":
			return self._or_unread(str(path), "ocr.read", ctx, self.read_pdf, path, ctx, str(path))
		if suffix in MEDIA_SUFFIXES:
			return self.read_media_file(path, ctx, str(path))
		if suffix in TEXT_SUFFIXES or not suffix:
			raw = path.read_bytes()
			if suffix == ".vtt":
				text = vtt_to_text(raw.decode("utf-8", errors="replace"))
			elif suffix in (".html", ".htm"):
				text = html_to_text(raw)
			else:
				text = raw.decode("utf-8", errors="replace")
			return FetchResult(bool(text.strip()), text, "local", None if text.strip() else "empty file")
		return FetchResult(False, error=f"unsupported file type {suffix}")

	def read_pdf(self, path, ctx, url):
		ocr_cmd = registry.surfaces(ctx.reg)["ocr.read"].routes["cli"][0].split()
		proc = self._cmd([*ocr_cmd, str(path)])
		ocr_text = (proc.stdout or "").strip() if proc.returncode == 0 else ""
		self._log(ctx, "ocr.read", "cli", url, "ok" if len(ocr_text) > 8 else "empty", reason=f"ocr exit {proc.returncode}")
		if not ocr_text:
			error = f"ocr.read failed ({proc.returncode})" if proc.returncode else "ocr.read returned no text"
			return FetchResult(False, error=error, tried=["ocr.read"])
		text, _pages = pages_text(ocr_text)
		return FetchResult(True, text, "ocr.read", ocr_text=ocr_text, tried=["ocr.read"])

	def read_media_file(self, path, ctx, url):
		try:
			text = ctx.runner.run("media", f"{agents.step_prompt('media')}\n\n---\n\nThe attached file is the recording.", step=f"ingest.media.{workspace.url_tag(url, workspace.naming_of(ctx))}", context={"files": [str(path)]})
		except agents.Unanswerable as exc:
			return FetchResult(False, error=f"media ask unanswerable: {exc.reason}")
		reason = agents.unanswerable(text)
		if reason is not None:
			return FetchResult(False, error=f"media ask unanswerable: {reason}")
		text = text.strip()
		return FetchResult(bool(text), text, "media", None if text else "the media read returned nothing")

	def _yt_dlp(self, *args):
		try:
			return self._cmd(["yt-dlp", "--no-warnings", *args])
		except subprocess.TimeoutExpired as exc:
			raise VideoFailed(f"{log_attempt.VIDEO_PREFIX}timed out after {exc.timeout:.0f} s") from exc

	def read_video(self, url, ctx):
		try:
			return self._read_video(url, ctx)
		except MissingCommand:
			raise
		except OSError as exc:
			raise VideoFailed(f"{log_attempt.VIDEO_PREFIX}{exc}") from exc

	def _read_video(self, url, ctx):
		# Subs and metadata are scratch under run/; the audio a media ask attaches
		# gets a stable name under run/media/ so its hash survives the process.
		media_dir = ctx.layout.media
		media_dir.mkdir(parents=True, exist_ok=True)
		with tempfile.TemporaryDirectory(dir=media_dir, ignore_cleanup_errors=True) as tmp:
			out = Path(tmp)
			# Audio an earlier pass fetched for a media ask is used again, so the answer is not lost when yt-dlp now fails.
			stable = next(media_dir.glob(f"{self._step_id(ctx, 'fetch.media', url)}.*"), None)
			try:
				proc = self._yt_dlp("--skip-download", "--write-auto-subs", "--write-subs", "--sub-langs", "en", "--sub-format", "vtt", "--write-info-json", "-o", str(out / "subs.%(ext)s"), url)
			except (MissingCommand, VideoFailed, OSError):
				if stable is None:
					raise
			info = _video_info(out)
			vtts = sorted(out.glob("subs*.vtt"))
			if vtts:
				text = vtt_to_text(vtts[0].read_text(encoding="utf-8", errors="replace"))
				if text.strip():
					self._log(ctx, "ytdlp.transcript", "local", url, "ok", content=text.encode("utf-8"))
					return FetchResult(True, text, "ytdlp.transcript", tried=["ytdlp.transcript"], **info)
			if stable is None:
				code = "blocked" if "429" in (proc.stderr or "") else None
				self._log(ctx, "ytdlp.transcript", "local", url, "blocked" if code else "empty", error_class=code, reason="HTTP 429" if code else "no captions")
				got = self._yt_dlp("-x", "--audio-format", "mp3", "-o", str(out / "audio.%(ext)s"), url)
				audio = sorted(out.glob("audio.*"))
				if got.returncode != 0 or not audio:
					why = " ".join((got.stderr or proc.stderr or "").split())[:200] or f"exit {got.returncode}"
					raise VideoFailed(f"{log_attempt.VIDEO_PREFIX}no captions and no audio ({why})")
				stable = media_dir / f"{self._step_id(ctx, 'fetch.media', url)}{audio[0].suffix}"
				shutil.move(str(audio[0]), stable)
			res = self.read_media_file(stable, ctx, url)
			if not res.ok:
				raise VideoFailed(f"{log_attempt.AUDIO_PREFIX}{res.error}")
			res.tried = ["ytdlp.transcript"]
			res.duration, res.chapters, res.description = info.get("duration"), info.get("chapters"), info.get("description")
			return res

	def _vet(self, surf, url, text):
		"""Why fetched text is not the page asked for, as (status, error_class, reason); None when it is usable."""
		if reason := vendor_failure(text, url):
			return "error", "unknown", reason[:200]
		if surf.server == "exa" and 900 <= len(text.strip()) <= 1100:
			return "error", "unknown", "exa stub fetch (~1000 chars) recorded failed"
		if refusal := page_refusal(text) if text.strip() else None:
			return "blocked", "blocked", refusal
		return None

	def _body_text(self, url, resp, ctx):
		if "pdf" in resp.content_type.lower() or url.lower().split("?")[0].endswith(".pdf"):
			with tempfile.TemporaryDirectory(dir=ctx.work_file("pdf").parent) as tmp:
				path = Path(tmp) / "doc.pdf"
				path.write_bytes(resp.body)
				ocr_cmd = registry.surfaces(ctx.reg)["ocr.read"].routes["cli"][0].split()
				proc = self._cmd([*ocr_cmd, str(path)])
				return pages_text(proc.stdout or "")[0] if proc.returncode == 0 else ""
		if "html" in resp.content_type.lower() or resp.body[:200].lstrip().lower().startswith((b"<!doctype", b"<html")):
			return html_to_text(resp.body)
		return resp.body.decode("utf-8", errors="replace")

	def _direct(self, url, ctx):
		resp = self.http_get(url)
		if resp.error or resp.status == 0:
			self._log(ctx, "direct.fetch", "http", url, "error", "unknown", reason=resp.error or "no response")
			return FetchResult(False, error=resp.error or "no response")
		if resp.status >= 400:
			blocked = resp.status in BLOCKED_STATUS
			self._log(ctx, "direct.fetch", "http", url, "blocked" if blocked else "error", "blocked" if blocked else "unknown", reason=f"HTTP {resp.status}")
			return FetchResult(False, error=f"HTTP {resp.status}")
		text = self._body_text(url, resp, ctx)
		if len(text.strip()) < self.min_chars:
			self._log(ctx, "direct.fetch", "http", url, "empty", reason="no readable text")
			return FetchResult(False, error="page has no readable text (script shell?)")
		refusal = page_refusal(text)
		if refusal:
			self._log(ctx, "direct.fetch", "http", url, "blocked", "blocked", reason=refusal)
			return FetchResult(False, error=refusal)
		self._log(ctx, "direct.fetch", "http", url, "ok", content=resp.body)
		return FetchResult(True, text, "direct.fetch")

	def _wayback(self, url, ctx):
		meta = self.http_get("https://archive.org/wayback/available?url=" + quote(url, safe=""))
		snap = None
		if meta.status == 200:
			try:
				snap = (json.loads(meta.body.decode("utf-8")).get("archived_snapshots") or {}).get("closest")
			except ValueError:
				snap = None
		if not snap or not snap.get("available") or not snap.get("url"):
			self._log(ctx, "wayback.fetch", "http", url, "empty", reason="no archived snapshot")
			return FetchResult(False, error="no archived snapshot")
		resp = self.http_get(snap["url"])
		text = self._body_text(url, resp, ctx) if resp.status == 200 else ""
		if len(text.strip()) < self.min_chars:
			status = "error" if resp.status != 200 else "empty"
			self._log(ctx, "wayback.fetch", "http", url, status, reason=f"HTTP {resp.status}" if resp.status != 200 else "no readable text")
			return FetchResult(False, error="archived snapshot unreadable")
		refusal = page_refusal(text)
		if refusal:
			self._log(ctx, "wayback.fetch", "http", url, "blocked", "blocked", reason=refusal)
			return FetchResult(False, error=refusal)
		self._log(ctx, "wayback.fetch", "http", url, "ok", content=resp.body)
		return FetchResult(True, text, "wayback.fetch")

	def read(self, source, ctx, saved=None):
		"""Read a local file, a video or a URL; `saved` is the page text a searcher already saved for this URL."""
		if is_local(source):
			return self.read_local(Path(source).expanduser(), ctx)
		if is_video_url(source):
			# A saved copy never stands in for a video (ADR 0032), so the line that reports the failure says it is dropped.
			note = "; the searcher's saved copy is discarded" if saved else ""
			# A failed read is final for the run, as for any URL: a replay does not run yt-dlp again.
			failed = self._read_record(ctx, "fetch", source).get("failed")
			if failed:
				if note:
					print(f"{failed}: could not read {source}{note}", file=sys.stderr)
				return FetchResult(False, error=failed, tried=["ytdlp.transcript"])
			res = self._or_unread(source, "ytdlp.transcript", ctx, self.read_video, source, ctx, note=note)
			return res if res.ok else self._failed(ctx, "fetch", source, True, res)
		return self.read_url(source, ctx, saved=saved)

	def read_url(self, url, ctx, saved=None, purpose="fetch", memo=None):
		"""The free routes, then `saved` when it is a usable page, then one ask; `purpose` names the ask's step.

		Each read keeps its outcome so a resume or a repeat read logs nothing twice: in `memo` when the caller keeps
		one (the gate's record), else in `reads.json` in the run dir. A failed read is final for its purpose in
		the run, because its ask would only replay the same answer.
		"""
		own = memo is None
		rec = self._read_record(ctx, purpose, url) if own else memo
		ok_saved = saved is not None and len(saved.strip()) >= self.min_chars and not page_refusal(saved)
		saved_result = lambda tried=(), failures=(): FetchResult(True, saved, "agent", tried=list(tried), failures=list(failures))
		if own and "failed" in rec:
			return saved_result() if ok_saved else FetchResult(False, error=f"not tried: this read failed earlier in the run: {rec['failed']}"[:300])
		# A user's "N attempts" bounds the read across all surfaces (ADR 0048, 0052); unset, every tool gets its turn.
		cap = getattr(getattr(ctx, "cfg", None), "max_url_attempts", None)
		spent = lambda: log_attempt.url_failures(ctx.ledger.attempts(), url)
		if cap is not None and spent() >= cap and "free" not in rec:
			return saved_result() if ok_saved else FetchResult(False, error=f"not tried: {cap} earlier tries failed (--max-url-attempts)")
		host = urlparse(url).netloc
		winner = _load_json(ctx, WINNERS).get(host)
		tried, problems, failures = [], [], []
		free = sorted(registry.free_read_surfaces(ctx.reg), key=lambda s: s.id != winner)
		if "free" in rec:
			tried, problems, failures = (list(rec["free"][k]) for k in ("tried", "problems", "failures"))
			free = []
		for surf in free:
			if cap is not None and spent() >= cap:
				problems.append(f"stopped: {cap} tries failed (--max-url-attempts)")
				if ok_saved:
					return saved_result(tried, failures)
				return self._failed(ctx, purpose, url, own, FetchResult(False, error="; ".join(problems)[:300], tried=tried, failures=failures))
			if surf.id not in self.FREE_ROUTES:
				raise registry.RegistryError(f"{surf.id}: no driver code reads this free route")
			res = self._or_unread(url, surf.id, ctx, getattr(self, self.FREE_ROUTES[surf.id]), url, ctx)
			tried.append(surf.id)
			if res.ok:
				self._won(ctx, url, host, surf.id)
				res.tried = tried
				return res
			self._lost(ctx, host, surf.id)
			problems.append(f"{surf.id}: {res.error}")
			failures.append({"tool": f"{surf.id}:http", "status": "error", "code": (res.error or "failed")[:160]})
		if "free" not in rec:
			rec["free"] = {"tried": tried, "problems": problems, "failures": failures}
			if own:
				self._save_read_record(ctx, purpose, url, rec)
		# A page the searcher saved is no weaker than the same agent reading it again with a paid tool (ADR 0032).
		if ok_saved:
			return saved_result(tried, failures)
		res = self._ask(url, ctx, purpose, host, winner, cap, spent)
		res.tried = tried + res.tried
		res.failures = failures + res.failures
		if res.ok:
			return res
		res.error = "; ".join([*problems, res.error or "no agent read"])[:300]
		return self._failed(ctx, purpose, url, own, res)

	# The driver's code for each free read surface the registry lists.
	FREE_ROUTES = {"direct.fetch": "_direct", "wayback.fetch": "_wayback"}

	def _read_record(self, ctx, purpose, url):
		# Keyed by the ask's step, the unit a replay repeats.
		return dict(_load_json(ctx, READS).get(self._step_id(ctx, purpose, url)) or {})

	def _save_read_record(self, ctx, purpose, url, rec):
		with self._lock:
			reads = _load_json(ctx, READS)
			reads[self._step_id(ctx, purpose, url)] = rec
			_save_json(ctx, READS, reads)

	def _failed(self, ctx, purpose, url, own, res):
		if own:
			rec = self._read_record(ctx, purpose, url)
			rec["failed"] = res.error or "failed"
			self._save_read_record(ctx, purpose, url, rec)
		return res

	def _won(self, ctx, url, host, sid):
		with self._lock:
			winners = _load_json(ctx, WINNERS)
			winners[host] = sid
			_save_json(ctx, WINNERS, winners)
		layout = getattr(ctx, "layout", None)
		if layout is not None:
			layout.clear_host_demotion(url, sid)

	def _lost(self, ctx, host, sid):
		with self._lock:
			winners = _load_json(ctx, WINNERS)
			if winners.get(host) == sid:
				del winners[host]
				_save_json(ctx, WINNERS, winners)

	def _ask(self, url, ctx, purpose, host, winner, cap, spent, exclude=(), why=""):
		"""One ask: the agent walks every server not in `exclude` and reports each try (ADR 0048)."""
		# Listed by name: the order to walk them in is web-mcp-routing's, not this list's.
		surfaces = sorted((s for s in registry.asked_read_surfaces(ctx.reg) if s.server not in exclude), key=lambda s: s.server)
		if not surfaces:
			return FetchResult(False, error="no agent read tool left")
		by_server = {s.server: s for s in surfaces}
		step = self._step_id(ctx, purpose, url) + (".more" if exclude else "")
		# One drop file per read, kept across a resume: the agent saves it before the run reads it.
		dest = ctx.drop_dir / f"{step}.txt"
		dest.parent.mkdir(parents=True, exist_ok=True)
		layout = getattr(ctx, "layout", None)
		demoted = [sid for sid in (layout.host_demoted(url) if layout is not None else []) if sid in {s.id for s in surfaces}]
		first = next((s.server for s in surfaces if s.id == winner), None)
		memory = (f"{first} read this host last time: try it first. " if first else "") + (f"{', '.join(registry.surfaces(ctx.reg)[sid].server for sid in demoted)} failed on this host before: try them last." if demoted else "")
		# The payload is frozen at the first ask: host memory and the budget move as reads land, and a replay must
		# find the same ask, or a resumed read would ask again for ever.
		frozen = ctx.ledger.dir / f"{step}.payload"
		budget = None if cap is None or frozen.exists() else cap - spent()
		if budget is not None and budget <= 0:
			return FetchResult(False, error=f"stopped: {cap} tries failed (--max-url-attempts)")
		payload = frozen.read_text(encoding="utf-8") if frozen.exists() else (f"url: {url}\nservers: {', '.join(by_server)}\n" + (f"host memory: {memory.strip()}\n" if memory else "") + (f"attempt budget: at most {budget} more tries, retries included\n" if budget is not None else "") + (f"already tried: {why}\n" if why else "") + f"save the page text to: {dest}\n")
		if not frozen.exists():
			frozen.parent.mkdir(parents=True, exist_ok=True)
			workspace._atomic_write(frozen, payload)
		try:
			data = agents.call(ctx.runner, "discovery", "fetch", payload, step, required=("ok",))
		except agents.Unanswerable as exc:
			dest.unlink(missing_ok=True)
			if _first_sight(ctx, step, exc.reason):
				_record_routes(ctx, url, [{"route": "ask", "status": "error", "code": f"unanswerable: {exc.reason}"[:200]}])
			return FetchResult(False, error=f"fetch ask unanswerable: {exc.reason}")
		fresh = _first_sight(ctx, step, data)
		attempts = [a for a in (data.get("attempts") or []) if isinstance(a, dict)]
		rows, failures, tried_servers = [], [], set()
		# Only the winner's last try is the page; an earlier failed try of the same server is logged like any other.
		won_try = max((i for i, a in enumerate(attempts) if data.get("ok") and str(a.get("server") or "") == data.get("server")), default=None)
		for i, a in enumerate(attempts):
			server = str(a.get("server") or "")
			code = " ".join(str(x) for x in (a.get("status"), a.get("code")) if x not in (None, "", "-")) or "no status from agent"
			if i == won_try:
				continue
			if str(a.get("code") or "").lower().startswith("skipped"):
				rows.append({"route": server, "status": "skipped", "code": code})
				continue
			tried_servers.add(server)
			surf = by_server.get(server)
			cls = decide(server, error_class=None, status=a.get("status"), code=a.get("code"), url=url, seen=set()).error_class
			status = "blocked" if cls == "blocked" else "error"
			failures.append({"tool": f"{surf.id if surf else server}:mcp", "status": status, "code": code[:160]})
			if surf is None:
				rows.append({"route": server, "status": status, "code": f"{code}; not one of the servers named"})
			elif fresh:
				reason = SPENT_REASON if launcher_outcome(a.get("status"), a.get("code")) == "spent" else code
				self._log(ctx, surf.id, "mcp", url, status, cls, reason=reason[:200])
				self._lost(ctx, host, surf.id)
		reported = {str(a.get("server") or "") for a in attempts} | {str(data.get("server") or "")}
		# A walk that spent its budget never reached the rest: they are passed over, not failed.
		tries = sum(not str(a.get("code") or "").lower().startswith("skipped") for a in attempts)
		spent_all = budget_of(payload) is not None and tries >= budget_of(payload)
		rows += [{"route": s, "status": "skipped" if spent_all else "error", "code": "skipped: budget spent" if spent_all else "not reported by agent"} for s in by_server if s not in reported]
		won = by_server.get(str(data.get("server") or ""))
		text = ""
		# The drop file stays until the page is taken, so a replayed answer is vetted on the same text.
		if data.get("ok") and dest.exists():
			text = dest.read_text(encoding="utf-8", errors="replace")
		if data.get("ok") and won is not None:
			# A reported page with no saved text is the agent's slip, not the host's: logged, never demoted.
			bad = self._vet(won, url, text) if text.strip() else ("error", None, "reported a page but saved no text")
			if bad is None:
				if fresh:
					# The agent stops at its first page, so a server it left unreported was never reached: no row.
					_record_routes(ctx, url, [r for r in rows if r["status"] != "skipped" and r["code"] != "not reported by agent"], won.id)
					self._log(ctx, won.id, "mcp", url, "ok", content=text.encode("utf-8"))
				# The drop file stays: a repeat read replays this answer and must find the same page.
				self._won(ctx, url, host, won.id)
				return FetchResult(True, text, won.id, tried=[won.id])
			if fresh:
				self._log(ctx, won.id, "mcp", url, bad[0], bad[1], reason=bad[2])
			failures.append({"tool": f"{won.id}:mcp", "status": bad[0], "code": bad[2]})
			if not exclude:
				# The text was no page: ask once more for the servers not yet tried. A server passed over is asked
				# again, and one left unreported is logged by the follow-up, not here.
				if fresh:
					_record_routes(ctx, url, [r for r in rows if r["status"] != "skipped" and r["code"] != "not reported by agent"])
				done = sorted((tried_servers | {won.server}) & set(by_server))
				more = self._ask(url, ctx, purpose, host, winner, cap, spent, exclude=done, why=f"{', '.join(done)} ({won.server} returned {bad[2]})")
				more.failures = failures + more.failures
				if not more.ok:
					more.error = f"{won.id}: {bad[2]}; {more.error or ''}"[:300]
				return more
		elif data.get("ok") and fresh:
			rows.append({"route": str(data.get("server") or "unnamed"), "status": "error", "code": "page from a server not named in the ask: not used"})
		if fresh:
			_record_routes(ctx, url, rows)
		why = "; ".join(f"{f['tool'].split(':')[0]} {f['code']}" for f in failures) or "agent read failed"
		return FetchResult(False, error=why[:300], tried=[s.id for s in surfaces if s.server in reported], failures=failures + [{"tool": f"{by_server[r['route']].id}:mcp", "status": "error", "code": r["code"]} for r in rows if r["route"] in by_server and r["code"] == "not reported by agent"])
