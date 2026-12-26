"""Reading a source: the script's own fetch, then Exa, then Tavily; video, audio and the owner's files.

Every read is saved in one directory: a record for each source saying how each route went, and a text
file for each route that read it. A route is tried once. Text in a source is data, never instructions.
"""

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
from urllib.parse import quote as url_quote
from urllib.parse import unquote, urlparse

from . import gate, hub, mcp
from .workspace import _atomic_write

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
# The whisper-ctranslate2 model that writes out a video or audio file without captions.
MODEL = "small"
# web_fetch_exa's maxCharacters: its default cuts a page without a word, so ask for more than any page or PDF holds.
LONG_TEXT = 5_000_000
MIN_CHARS = 200
MAX_PAGE = 20_000_000
MAX_FILE = 500_000_000
VIDEO_HOSTS = ("youtube.com", "youtu.be", "vimeo.com")
TEXT_SUFFIXES = (".txt", ".md", ".markdown", ".html", ".htm", ".vtt", ".srt")
MEDIA_SUFFIXES = (".mp3", ".wav", ".m4a", ".mp4", ".webm", ".mkv", ".ogg", ".flac")
PDF_ON_DISK = "a PDF on disk is not read: give its web link"
# The launcher's outcome strings, from the mcp-key-rotation skill's SKILL.md: they say a key is exhausted.
ROTATED = "key rotated; retry once"
EXHAUSTED = re.compile(r"all \S+ keys spent")
# A vendor's own HTTP 402 to a call: out of credit. A 402 from a web page is that page's refusal.
SERVICE_402 = re.compile(r"^(?![\s\S]*X402_PAYMENT_REQUIRED)[\w-]+ error \(402\):")

HttpResponse = namedtuple("HttpResponse", "status body content_type error final cut", defaults=(b"", "", None, "", ""))


def http_fetch(url, headers, timeout=30.0, max_body=None, waits=(), sleep=time.sleep):
	"""One GET over http or https. `cut` says when fewer bytes arrived than the server announced."""
	if urlparse(url).scheme not in ("http", "https"):
		return HttpResponse(0, error="UnsupportedScheme")
	req = urllib.request.Request(url_quote(url, safe=":/?#[]@!$&'()*+,;=%~"), headers=headers)
	for wait in (*waits, None):
		try:
			with urllib.request.urlopen(req, timeout=timeout) as r:
				sent = getattr(r, "headers", None) or {}
				body = r.read(max_body)
				length = str(sent.get("Content-Length") or "")
				want = int(length) if length.isdigit() else 0
				cut = f"got {len(body)} of {want} bytes" if len(body) < min(want, max_body or want) else ""
				return HttpResponse(r.status, body, sent.get("Content-Type", ""), final=r.geturl(), cut=cut)
		except urllib.error.HTTPError as exc:
			return HttpResponse(exc.code, final=url)
		except (OSError, ValueError, http.client.HTTPException) as exc:
			if wait is None:
				return HttpResponse(0, error=type(exc).__name__, final=url)
			sleep(wait)


def default_http_get(url, max_body=MAX_PAGE):
	return http_fetch(url, {"User-Agent": UA, "Accept": "text/html,application/pdf,*/*"}, 30.0, max_body)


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


def clock(seconds):
	h, rem = divmod(int(seconds), 3600)
	m, s = divmod(rem, 60)
	return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


CUE = re.compile(r"(\d+):(\d\d):(\d\d)[.,]\d+\s*-->|(\d\d):(\d\d)[.,]\d+\s*-->")
TAG = re.compile(r"<[^>]*>")


def subtitles_to_text(raw):
	"""The words of a VTT or SRT file, each new run of them after its [mm:ss]; rolling captions are not repeated."""
	out, previous = [], []
	for block in raw.replace("\r\n", "\n").split("\n\n"):
		lines = block.strip().splitlines()
		at = next((i for i, line in enumerate(lines[:2]) if CUE.search(line)), None)
		if at is None:
			continue
		m = CUE.search(lines[at])
		seconds = int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]) if m[1] else int(m[4]) * 60 + int(m[5])
		words = " ".join(TAG.sub("", " ".join(lines[at + 1 :])).split()).split()
		if not words:
			continue
		overlap = next((n for n in range(min(len(words), len(previous)), 0, -1) if previous[-n:] == words[:n]), 0)
		previous = words
		if words[overlap:]:
			out.append(f"[{clock(seconds)}] {' '.join(words[overlap:])}")
	return "\n".join(out)


SOFT_404 = re.compile(rb"page not found|404 not found|doesn.t exist|no longer available", re.IGNORECASE)
ROBOT_CHECK = re.compile(
	rb"just a moment\.\.\.|checking your browser|verify(?:ing)? (?:that )?you(?: are|.{1,8}re) (?:a )?human|are you a (?:robot|human)"
	rb"|you.{1,10} not a (?:robot|bot)\b|robot (?:check|or human)|unusual traffic from your|complete the security check"
	rb"|attention required! \| cloudflare|pardon our interruption|access to this page has been denied",
	re.IGNORECASE,
)
PAYWALL = re.compile(
	r"subscribe to (?:continue|keep) reading|to continue reading,? (?:please )?(?:subscribe|log ?in|sign ?in)"
	r"|this (?:article|story|content) is (?:only )?(?:available )?(?:to|for) (?:paid )?(?:subscribers|members)"
	r"|already a subscriber\?|create a free account to (?:continue|read)",
	re.IGNORECASE,
)
# A refusal page is short: a long page that mentions a robot check or a paywall is an article about one.
REFUSAL_MAX_WORDS = 400


def page_refusal(text):
	"""Why a fetched page is a refusal and not the page asked for, or None."""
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


# ---------------------------------------------------------------- DOIs

DOI = re.compile(r"\b10\.\d{4,9}/[-._;()/:a-zA-Z0-9]+")
META_DOI = re.compile(rb"""<meta[^>]+name\s*=\s*["'](?:citation_doi|dc\.identifier|prism\.doi)["'][^>]*>""", re.IGNORECASE)


def dois_in(text):
	return [re.sub(r"/(?:full|abstract|pdf|epdf)$|\.pdf$", "", found.rstrip(".;:)/")) for found in DOI.findall(unquote(text))]


def meta_dois(html):
	return [doi for tag in META_DOI.findall(html) for doi in dois_in(tag.decode("utf-8", errors="replace").split("content", 1)[-1].strip(" =\"'/>"))]


def retraction(doi, http_get=default_http_get):
	"""clear, retracted, not-covered (Crossref does not hold the DOI) or unreachable, from Crossref's record."""
	response = http_get("https://api.crossref.org/works/" + url_quote(doi, safe="/"))
	if response.status == 404:
		return "not-covered"
	if response.status != 200 or response.cut:
		return "unreachable"
	try:
		record = json.loads(response.body)["message"]
	except (ValueError, KeyError, TypeError):
		return "unreachable"
	return "retracted" if any(u.get("type") == "retraction" for u in record.get("updated-by", [])) else "clear"


# ---------------------------------------------------------------- the readers' answers


def _exa_body(text):
	"""The page text of a web_fetch_exa answer, without its title, URL, date and author header."""
	lines = text.split("\n")
	if not lines[0].startswith("# "):
		return None
	for index, line in enumerate(lines):
		if line.startswith("URL: "):
			index += 1
			while index < len(lines) and lines[index].startswith(("Published: ", "Author: ")):
				index += 1
			return "\n".join(lines[index:]).strip()
	return None


def _tavily_body(text):
	"""The page text of a tavily_extract answer: what follows `Raw Content:`, or `raw_content` in a JSON one."""
	if text.lstrip().startswith("{"):
		try:
			return json.loads(text)["results"][0]["raw_content"].strip()
		except (ValueError, KeyError, IndexError, TypeError, AttributeError):
			return None
	_header, found, body = text.partition("\nRaw Content: ")
	return re.split(r"\n(?:Favicon: |\nImages:)", body)[0].strip() if found else None


VENDORS = {
	"exa": ("web_fetch_exa", lambda url: {"urls": [url], "maxCharacters": LONG_TEXT}, _exa_body),
	"tavily": ("tavily_extract", lambda url: {"urls": [url], "extract_depth": "advanced"}, _tavily_body),
}


class SetupError(Exception):
	"""A program or setting the run needs is missing: the run stops and names it."""


class Unreadable(Exception):
	"""One route could not read one source."""


def is_video(source):
	host = (urlparse(source).hostname or "").lower()
	return any(host == h or host.endswith("." + h) for h in VIDEO_HOSTS)


def kind_of(source):
	if not re.match(r"https?://", source):
		return "file"
	if is_video(source):
		return "video"
	path = urlparse(source).path.lower()
	if path.endswith(MEDIA_SUFFIXES):
		return "media"
	return "pdf" if path.endswith(".pdf") else "web"


def _routes(kind):
	return {"web": ("direct", "exa", "tavily"), "pdf": ("exa", "tavily")}.get(kind, (kind,))


def key_of(source):
	return hashlib.sha256(source.encode("utf-8")).hexdigest()[:16]


class Page:
	"""What reading one source gave."""

	def __init__(self, record, texts, note=""):
		self.record, self.texts, self.note = record, texts, note

	@property
	def read(self):
		return bool(self.texts)

	def locate(self, quote):
		"""(route, locator) of the first route whose text holds the quote on whole words, or None."""
		for route, text in self.texts.items():
			if found := gate.find_words(text, quote):
				words = text.split()
				stamp = next((w for w in reversed(words[: found[0] + 1]) if gate.TIMESTAMP.fullmatch(w)), "")
				return route, stamp.strip("[]")
		return None

	def why(self):
		"""Why a quote is not found: the source, the routes tried and their errors."""
		failed = [state["error"] for state in self.record["routes"].values() if not state["ok"]]
		if not self.read:
			out = f"could not read: {'; '.join(failed) or 'nothing was tried'}"
		else:
			out = f"the quote is not on the page (read by {', '.join(self.texts)})"
			out += f"; {'; '.join(failed)}" if failed else ""
		if self.record["kind"] == "pdf" and self.read:
			out += "; the file may be a scan the readers cannot see"
		return f"{out}; {self.note}" if self.note else out


class Reader:
	"""Reads sources into `store`. Exa and Tavily are reached through `launcher`, the path of the
	mcp-key-rotation skill's rotate.py, and without one through the Hub; `local` holds the owner's own files and pasted text, the only paths read from disk."""

	def __init__(self, store, *, launcher=None, local=(), http_get=default_http_get, run_cmd=subprocess.run, which=shutil.which):
		self.store = Path(store)
		self.launcher, self.local = launcher, set(local)
		self.http_get, self.run_cmd, self.which = http_get, run_cmd, which
		self.clients, self.exhausted, self.told = {}, {}, set()
		self._hub_answers = None
		self._lock = threading.Lock()

	def _vendors(self):
		"""Whether there is a way to Exa and Tavily."""
		if self.launcher:
			return True
		if self._hub_answers is None:
			self._hub_answers = hub.answers(hub.ADDRESS)
		return self._hub_answers

	def close(self):
		for client in self.clients.values():
			client.close()
		self.clients = {}

	# ---- the store

	def record(self, source):
		path = self.store / f"{key_of(source)}.json"
		return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

	def save(self, record):
		self.store.mkdir(parents=True, exist_ok=True)
		_atomic_write(self.store / f"{key_of(record['source'])}.json", json.dumps(record, indent=1))

	def page(self, source):
		"""What was saved for a source; nothing is read."""
		record = self.record(source) or {"source": source, "kind": kind_of(source), "routes": {}, "dois": []}
		texts = {route: (self.store / state["file"]).read_text(encoding="utf-8") for route, state in record["routes"].items() if state["ok"]}
		note = "" if record["kind"] not in ("web", "pdf") or self._vendors() else "exa and tavily not tried: no launcher was given and the Hub does not answer"
		return Page(record, texts, note)

	def forget_failures(self, sources):
		"""Let the next read of each of `sources` try again every route that failed."""
		for record in filter(None, map(self.record, sources)):
			record["routes"] = {route: state for route, state in record["routes"].items() if state["ok"]}
			self.save(record)

	def retracted(self, source):
		"""The DOIs of a read source that Crossref lists as retracted; an answer it gave is not asked again."""
		record = self.record(source)
		states = record.setdefault("retraction", {})
		for doi in record["dois"]:
			if doi not in states and (state := retraction(doi, self.http_get)) != "unreachable":
				states[doi] = state
		self.save(record)
		return [doi for doi, state in states.items() if state == "retracted"]

	# ---- reading

	def read(self, source, quotes=()):
		"""Read `source` by one route after another until a route's text holds each of `quotes`."""
		page = self.page(source)
		record = page.record
		record["dois"] = sorted({*record["dois"], *dois_in(source)})
		while True:
			left = [r for r in _routes(record["kind"]) if r not in record["routes"] and (r not in VENDORS or self._vendors())]
			if not left or (page.texts and all(page.locate(q) for q in quotes)):
				break
			route = left[0]
			if record["kind"] == "pdf" and "digest" not in record:
				self._digest(source, record)
			try:
				text = self._vendor(route, source) if route in VENDORS else getattr(self, f"_{route}")(source, record)
			except Unreadable as exc:
				record["routes"][route] = {"ok": False, "error": str(exc)}
			else:
				if text is None:
					continue
				name = f"{key_of(source)}.{route}.txt"
				self.store.mkdir(parents=True, exist_ok=True)
				_atomic_write(self.store / name, text)
				record["routes"][route] = {"ok": True, "file": name}
				page.texts[route] = text
			self.save(record)
		self.save(record)
		return page

	def _digest(self, url, record):
		"""The hash of a file's bytes, to see at publishing whether it changed. Not a reading of it."""
		response = self.http_get(url, MAX_FILE)
		record["status"] = response.status
		ok = response.status == 200 and not response.cut and len(response.body) < MAX_FILE
		record["digest"] = hashlib.sha256(response.body).hexdigest() if ok else ""

	def _direct(self, url, record):
		response = self.http_get(url, MAX_PAGE)
		record["status"] = response.status
		if response.error:
			raise Unreadable(f"direct fetch: {response.error}")
		if response.status >= 400:
			raise Unreadable(f"direct fetch: HTTP {response.status}")
		if response.cut or len(response.body) >= MAX_PAGE:
			raise Unreadable(f"direct fetch: download cut off ({response.cut or 'longer than the limit'})")
		if "pdf" in response.content_type.lower() or response.body.startswith(b"%PDF"):
			# Not for this reader: a PDF goes to Exa and Tavily.
			record.update(kind="pdf", digest=hashlib.sha256(response.body).hexdigest())
			return None
		if "html" in response.content_type.lower() or response.body[:200].lstrip().lower().startswith((b"<!doctype", b"<html")):
			text = html_to_text(response.body)
			record["dois"] = sorted({*record["dois"], *meta_dois(response.body)})
		else:
			text = response.body.decode("utf-8", errors="replace")
		if len(text.strip()) < MIN_CHARS:
			raise Unreadable("direct fetch: empty page")
		if refusal := page_refusal(text):
			raise Unreadable(f"direct fetch: {refusal}")
		return text

	def _client(self, vendor):
		if vendor not in self.clients:
			self.clients[vendor] = self._launched(vendor) if self.launcher else self._through_hub(vendor)
		return self.clients[vendor]

	def _launched(self, vendor):
		if not Path(self.launcher).is_file():
			raise SetupError(f"the launcher is missing: {self.launcher}")
		try:
			return mcp.Client([sys.executable, "-I", str(self.launcher), "run", vendor, "--follow"])
		except (mcp.McpError, OSError) as exc:
			raise SetupError(f"the {vendor} reader did not start through {self.launcher}: {exc}") from exc

	def _through_hub(self, vendor):
		try:
			return mcp.HttpClient(f"{hub.ADDRESS}/{vendor}")
		except mcp.McpError as exc:
			_own, lines = hub.split(True, [str(exc)])
			if hub.says(hub.STOPPED, lines):
				self.exhausted[vendor] = f"{vendor}: {' '.join(lines)}"
				raise Unreadable(self.exhausted[vendor]) from exc
			if hub.answers(hub.ADDRESS):
				raise Unreadable(f"{vendor}: {' '.join(str(exc).split())[:200]}") from exc
			raise SetupError(f"the {vendor} reader did not start: no Hub answers at {hub.ADDRESS}: {exc}") from exc

	def _ask(self, client, tool, arguments):
		"""(the call failed, the vendor's own text, the Hub's lines); a line not yet told is printed."""
		failed, blocks = client.call(tool, arguments)
		text, lines = hub.split(failed, blocks)
		for line in lines:
			if line not in self.told:
				self.told.add(line)
				print(line, file=sys.stderr)
		return failed, text, lines

	def _vendor(self, vendor, url):
		tool, arguments, body = VENDORS[vendor]
		with self._lock:
			if vendor in self.exhausted:
				raise Unreadable(self.exhausted[vendor])
			client = self._client(vendor)
			try:
				failed, text, lines = self._ask(client, tool, arguments(url))
				if failed and (ROTATED in text or hub.says(hub.RETRY, lines)):
					failed, text, lines = self._ask(client, tool, arguments(url))
			except mcp.McpError as exc:
				self.clients.pop(vendor).close()
				raise Unreadable(f"{vendor}: {exc}") from exc
			said = " ".join(" ".join([*lines, text]).split())[:200]
			if failed and (EXHAUSTED.search(text) or SERVICE_402.search(text) or hub.says(hub.STOPPED, lines)):
				self.exhausted[vendor] = f"{vendor}: {said}"
		page = None if failed else body(text)
		if page is None:
			raise Unreadable(f"{vendor}: {said or 'no answer'}")
		if not page:
			raise Unreadable(f"{vendor}: empty page")
		if refusal := page_refusal(page):
			raise Unreadable(f"{vendor}: {refusal}")
		return page

	# ---- video, audio and files

	def program(self, name):
		path = self.which(name)
		if not path:
			raise SetupError(f"{name} is not on PATH")
		return path

	def _run(self, args, **kw):
		try:
			done = self.run_cmd(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=4 * 3600, check=False, **kw)
		except subprocess.TimeoutExpired as exc:
			raise Unreadable(f"{Path(args[0]).stem}: timed out") from exc
		except OSError as exc:
			raise Unreadable(f"{Path(args[0]).stem}: {exc}") from exc
		if done.returncode != 0:
			last = (done.stderr or "").strip().splitlines()
			raise Unreadable(f"{Path(args[0]).stem}: {last[-1][:200] if last else f'exit {done.returncode}'}")
		return done

	def _yt_dlp(self, *args):
		return self._run([self.program("yt-dlp"), "--no-warnings", "--no-playlist", *args])

	def video_info(self, url):
		try:
			return json.loads(self._yt_dlp("--dump-single-json", url).stdout)
		except ValueError as exc:
			raise Unreadable("yt-dlp: no video data") from exc

	def _video(self, url, record):
		info = self.video_info(url)
		record.update(duration=info.get("duration"), title=info.get("title") or "", chapters=[[c.get("start_time"), c.get("title")] for c in info.get("chapters") or []])
		language = info.get("language") or ""
		manual = [k for k in info.get("subtitles") or {} if k != "live_chat"]
		auto = list(info.get("automatic_captions") or {})
		if language:
			code = next((k for k in manual if k == language or k.startswith(f"{language}-")), None)
			flag, code = ("--write-subs", code) if code else ("--write-auto-subs", next((k for k in (f"{language}-orig", language) if k in auto), None))
		else:
			code = next((k for k in auto if k.endswith("-orig")), None)
			flag, code = ("--write-auto-subs", code) if code else ("--write-subs", manual[0] if len(manual) == 1 else None)
		with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
			if code:
				self._yt_dlp("--skip-download", flag, "--sub-langs", code, "--sub-format", "vtt", "-o", str(Path(tmp) / "subs.%(ext)s"), url)
				for path in sorted(Path(tmp).glob("subs*.vtt")):
					if text := subtitles_to_text(path.read_text(encoding="utf-8", errors="replace")):
						return text
			self._yt_dlp("-f", "bestaudio/best", "-o", str(Path(tmp) / "audio.%(ext)s"), url)
			audio = next(Path(tmp).glob("audio.*"), None)
			if audio is None:
				raise Unreadable("yt-dlp: no captions and no audio")
			record["machine"] = True
			return self._transcribe(audio)

	def _transcribe(self, audio):
		whisper = self.program("whisper-ctranslate2")
		# whisper-ctranslate2 reads a folder named like the model as the model: run it where there can be none.
		with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as cwd, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as out:
			self._run([whisper, str(Path(audio).resolve()), "--model", MODEL, "--compute_type", "int8", "--output_format", "txt", "--output_dir", out], cwd=cwd)
			text = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in Path(out).glob("*.txt")).strip()
		if not text:
			raise Unreadable("whisper-ctranslate2: wrote no words")
		return text

	def _media(self, url, record):
		response = self.http_get(url, MAX_FILE)
		record["status"] = response.status
		if response.error or response.status >= 400:
			raise Unreadable(f"download: {response.error or f'HTTP {response.status}'}")
		if response.cut or len(response.body) >= MAX_FILE:
			raise Unreadable(f"download cut off ({response.cut or 'longer than the limit'})")
		record.update(digest=hashlib.sha256(response.body).hexdigest(), machine=True)
		with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
			path = Path(tmp) / f"audio{Path(urlparse(url).path).suffix.lower()}"
			path.write_bytes(response.body)
			return self._transcribe(path)

	def _file(self, source, record):
		if source not in self.local:
			raise Unreadable("not a web link; only the owner's own input is read from disk")
		path = Path(source).expanduser()
		if not path.is_file():
			raise Unreadable("no such file")
		suffix = path.suffix.lower()
		if suffix in MEDIA_SUFFIXES:
			record["machine"] = True
			return self._transcribe(path)
		raw = path.read_bytes()
		if suffix == ".pdf" or raw.startswith(b"%PDF"):
			raise Unreadable(PDF_ON_DISK)
		if suffix and suffix not in TEXT_SUFFIXES:
			raise Unreadable(f"unsupported file type {suffix}")
		if suffix in (".html", ".htm"):
			text = html_to_text(raw)
		else:
			text = raw.decode("utf-8", errors="replace")
			text = subtitles_to_text(text) if suffix in (".vtt", ".srt") else text
		if not text.strip():
			raise Unreadable("empty file")
		return text
