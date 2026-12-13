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

from . import agents, log_attempt, media, pool_gate, registry, workspace

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
BLOCKED_STATUS = (401, 403, 429, 503)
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


# Fetch rungs the driver runs itself, before the surface's MCP ask (ADR 0035, amended).
# The registry's route strings are the docs; these are the commands, one URL each.
LOCAL_TIMEOUT = 180.0
LAUNCH_LINE = re.compile(r"^[A-Z][A-Z0-9_]*: (?:set|unset)[ \t]*$", re.M)
TEXT_KEYS = ("raw_content", "text", "content", "markdown")
LOCAL_RUNGS = {
    "tavily.extract": ("cli", lambda url: ["tvly", "extract", url, "--json"]),
    "exa.fetch": ("post", lambda url: [sys.executable, str(registry.ROOT / "rr.py"), "vendor", "exa", "POST", "/contents", "--body", json.dumps({"urls": [url], "text": {"maxCharacters": 20000}, "livecrawl": "fallback"})]),
    "zenrows.fetch": ("cli", lambda url: ["zenrows", "fetch", url, "--output", "markdown", "--no-signup"]),
    "tinyfish.fetch": ("cli", lambda url: ["tinyfish", "fetch", "content", "get", url, "--format", "markdown"]),
    "brightdata.scrape": ("cli", lambda url: ["brightdata", "scrape", url, "--zone", "cli_unlocker", "--format", "markdown"]),
    "firecrawl.fetch": ("cli", lambda url: ["firecrawl", "scrape", url, "--format", "markdown"]),
}
# `row` is the attempt status; `status` and `code` are the vendor's own, when the rung printed them (a POST script does).
RungFailure = namedtuple("RungFailure", "row cls full why exec status code", defaults=(None, None))


def page_text(out):
    """The page text in a vendor CLI's stdout: its JSON text field, or the plain markdown."""
    try:
        data = json.loads(out)
    except ValueError:
        return out
    if not isinstance(data, (dict, list)):
        return out
    items = data.get("results") if isinstance(data, dict) and isinstance(data.get("results"), list) else data if isinstance(data, list) else [data]
    for item in items:
        for key in TEXT_KEYS if isinstance(item, dict) else ():
            if isinstance(item.get(key), str) and item[key].strip():
                return item[key]
    return ""


DEFAULT_RUN = subprocess.run


def _vendor_error(stderr):
    """The `{"status", "code", "message"}` line a POST script prints on failure, or None."""
    for line in reversed(stderr.splitlines()):
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("code") not in (None, ""):
            return data
    return None


def _shown(text, limit=200):
    return " ".join(text.split())[:limit]


def is_video_url(url):
    host = urlparse(url).netloc.lower()
    return any(host == h or host.endswith("." + h) for h in VIDEO_HOSTS)


def is_local(source):
    return not re.match(r"https?://", source) and Path(source).expanduser().exists()


def _unreported_rows(routes, data, upto=None):
    reported = {str(a.get("route")) for a in data.get("attempts") or [] if isinstance(a, dict)}
    kinds = list(routes) if upto is None else list(routes)[: list(routes).index(upto)]
    return [{"route": kind, "status": "error", "code": "not reported by agent"} for kind in kinds if kind not in reported]


def _load_winners(ctx):
    path = ctx.ledger.dir / "winners.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("not a JSON object")
        return data
    except (OSError, ValueError) as exc:
        print(f"winners.json unreadable, starting with no winners: {path}: {exc}", file=sys.stderr)
        return {}


def _save_winners(ctx, winners):
    # Replaced with a retry: a wave task may be reading the file at this moment, which Windows refuses to replace.
    workspace._atomic_write(ctx.ledger.dir / "winners.json", json.dumps(winners, sort_keys=True))


def _first_sight(ctx, step, answer):
    marker = ctx.ledger.dir / f"{step}-{pool_gate.digest(repr(answer))}.logged"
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


class LadderFetcher:
    def __init__(self, http_get=default_http_get, run_cmd=None, min_chars=200, rate_limit_wait=5.0):
        self.http_get = http_get
        self.run_cmd = run_cmd or DEFAULT_RUN
        self.min_chars = min_chars
        self.rate_limit_wait = rate_limit_wait
        # Wave tasks read pages from threads: winners.json is read, changed and written under one lock.
        self._winners_lock = threading.Lock()

    def _step_id(self, ctx, label, url):
        # Stable across a resume, so a replayed fetch finds the agent's reply.
        return f"fetch.{label}.{workspace.url_tag(url, workspace.naming_of(ctx))}"

    def _cmd(self, args, timeout=600.0):
        return self.run_cmd(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False)

    def _log(self, ctx, surface, route, url, status, error_class=None, content=None, reason=None, routes=None, prior=()):
        surf = registry.surfaces(ctx.reg).get(surface)
        if surf is not None and route not in surf.routes:
            reason = f"reported route {route!r} is not a {surface} route; {reason or status}"
            route = next(iter(surf.routes), route)
        rec = log_attempt.build_record(ctx.reg, claim="fetch", round_no=1, surface=surface, route=route, url=url, status=status, query_variant="fetch", error_class=error_class, content=content, reason=reason, now=ctx.clock() if ctx.clock else None)
        ctx.ledger.append_attempt(rec)
        if status in ("error", "blocked", "empty"):
            _record_routes(ctx, url, [*prior, *(routes or [{"route": route, "status": status, "code": reason or error_class or "no status from agent"}])], surface)
            _demote(ctx, url, surface, status, error_class)

    def read(self, source, ctx):
        if is_local(source):
            return self.read_local(Path(source).expanduser(), ctx)
        if is_video_url(source):
            return self.read_video(source, ctx)
        return self.read_url(source, ctx)

    def read_local(self, path, ctx):
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            return self.read_pdf(path, ctx, str(path))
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

    def read_video(self, url, ctx):
        # Subs and metadata are scratch under run/; the audio a media ask attaches
        # gets a stable name under run/media/ so its hash survives the process.
        media_dir = ctx.layout.media
        media_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=media_dir) as tmp:
            out = Path(tmp)
            proc = self._cmd(["yt-dlp", "--no-warnings", "--skip-download", "--write-auto-subs", "--write-subs", "--sub-langs", "en", "--sub-format", "vtt", "--write-info-json", "-o", str(out / "subs.%(ext)s"), url])
            info = _video_info(out)
            vtts = sorted(out.glob("subs*.vtt"))
            if vtts:
                text = vtt_to_text(vtts[0].read_text(encoding="utf-8", errors="replace"))
                if text.strip():
                    self._log(ctx, "ytdlp.transcript", "local", url, "ok", content=text.encode("utf-8"))
                    return FetchResult(True, text, "ytdlp.transcript", tried=["ytdlp.transcript"], **info)
            code = "blocked" if "429" in (proc.stderr or "") else None
            self._log(ctx, "ytdlp.transcript", "local", url, "blocked" if code else "empty", error_class=code, reason="HTTP 429" if code else "no captions")
            got = self._cmd(["yt-dlp", "--no-warnings", "-x", "--audio-format", "mp3", "-o", str(out / "audio.%(ext)s"), url])
            audio = sorted(out.glob("audio.*"))
            if got.returncode != 0 or not audio:
                return FetchResult(False, tried=["ytdlp.transcript"], error=f"no captions and no audio ({(got.stderr or proc.stderr or '').strip()[:120]})")
            stable = media_dir / f"{self._step_id(ctx, 'media', url)}{audio[0].suffix}"
            shutil.move(str(audio[0]), stable)
            res = self.read_media_file(stable, ctx, url)
            res.tried = ["ytdlp.transcript"]
            res.duration, res.chapters, res.description = info.get("duration"), info.get("chapters"), info.get("description")
            return res

    def read_url(self, url, ctx, allow_mcp=True):
        from .driver import PoolExhausted

        reg = ctx.reg
        surfaces = registry.surfaces(reg)
        tried = []
        problems = []
        failures = []
        rungs = [sid for sid in reg["fetch_ladder"] if (surf := surfaces.get(sid)) and surf.wired and not surf.id.startswith(("ytdlp.", "ocr."))]
        if rungs and log_attempt.failed_tries(ctx.ledger.attempts(), url, rungs[-1]) >= log_attempt.MAX_FAILED_TRIES:
            return FetchResult(False, error=f"not tried: {log_attempt.MAX_FAILED_TRIES} earlier tries failed")
        # A user's "N attempts" bounds the walk across all surfaces (ADR 0048, 0052);
        # unset, every rung gets its turn.
        cap = getattr(getattr(ctx, "cfg", None), "max_url_attempts", None)
        if cap is not None and log_attempt.url_failures(ctx.ledger.attempts(), url) >= cap:
            return FetchResult(False, error=f"not tried: {cap} earlier tries failed (--max-url-attempts)")
        if ctx.keys is not None:
            ctx.keys.new_step()
        host = urlparse(url).netloc
        layout = getattr(ctx, "layout", None)
        # Surfaces that failed for this host in an earlier run go last: demoted, never skipped (ADR 0048).
        demoted = layout.host_demoted(url) if layout is not None else []
        rungs = [sid for sid in rungs if sid not in demoted] + [sid for sid in rungs if sid in demoted]
        winners = _load_winners(ctx)
        winner = winners.get(host)
        if winner in rungs:
            rungs = [winner] + [sid for sid in rungs if sid != winner]
        for sid in rungs:
            surf = surfaces[sid]
            if surf.pool and ctx.keys is not None:
                try:
                    ctx.keys.guard(surf.server)
                except PoolExhausted:
                    tried.append(sid)
                    self._log(ctx, sid, next(iter(surf.routes)), url, "error", reason="pool exhausted, skipped")
                    problems.append(f"{sid}: pool exhausted, skipped")
                    failures.append({"tool": sid, "status": "error", "code": "pool exhausted, skipped"})
                    continue
            if cap is not None and log_attempt.url_failures(ctx.ledger.attempts(), url) >= cap:
                problems.append(f"stopped: {cap} tries failed (--max-url-attempts)")
                break
            res = self._try(sid, surf, url, ctx, allow_mcp=allow_mcp)
            tried.append(sid)
            if res.ok:
                res.tried = tried
                with self._winners_lock:
                    current = _load_winners(ctx)
                    current[host] = sid
                    _save_winners(ctx, current)
                if layout is not None:
                    layout.clear_host_demotion(url, sid)
                return res
            with self._winners_lock:
                current = _load_winners(ctx)
                if current.get(host) == sid:
                    del current[host]
                    _save_winners(ctx, current)
            problems.append(f"{sid}: {res.error}")
            failures += res.failures or [{"tool": f"{sid}:{next(iter(surf.routes), '')}", "status": "error", "code": (res.error or "failed")[:160]}]
        return FetchResult(False, error="; ".join(problems)[:300] or "no fetch surface", tried=tried, failures=failures)

    def _try(self, sid, surf, url, ctx, retried=False, allow_mcp=True):
        if sid == "direct.fetch":
            return self._direct(url, ctx)
        if sid == "wayback.fetch":
            return self._wayback(url, ctx)
        prior, skip = [], ()
        if sid in LOCAL_RUNGS:
            # The driver runs the CLI or POST rung; only the MCP route is left to ask (ADR 0035).
            follows = allow_mcp and "mcp" in surf.routes
            res, prior, halt = self._local(sid, surf, url, ctx, follows)
            if res.ok or halt or not follows:
                return res
            skip = (LOCAL_RUNGS[sid][0],)
        return self._agent(sid, surf, url, ctx, retried, allow_mcp=allow_mcp, prior=prior, skip=skip)

    def _vet(self, surf, url, text):
        """Why fetched text is not the page asked for, as (status, error_class, reason); None when it is usable."""
        if reason := vendor_failure(text, url):
            return "error", "unknown", reason[:200]
        if surf.server == "exa" and 900 <= len(text.strip()) <= 1100:
            return "error", "unknown", "exa stub fetch (~1000 chars) recorded failed"
        if refusal := page_refusal(text) if text.strip() else None:
            return "blocked", "blocked", refusal
        return None

    def _rung_once(self, surf, kind, argv, url, ctx):
        """One run of a driver rung: (page text, None), or (None, RungFailure)."""
        if kind == "cli" and surf.pool and ctx.keys is not None:
            argv = ctx.keys.client.launch(surf.pool, argv)
        try:
            proc = self._cmd(argv, timeout=LOCAL_TIMEOUT)
        except subprocess.TimeoutExpired:
            return None, RungFailure("error", registry.UNAVAILABLE, "", f"timed out after {LOCAL_TIMEOUT:.0f}s", False)
        except OSError:
            return None, RungFailure("error", registry.UNAVAILABLE, "", "not available in session", False)
        out = proc.stdout or ""
        if proc.returncode != 0:
            err = LAUNCH_LINE.sub("", proc.stderr or "").strip()
            vendor = _vendor_error(err)
            if vendor:
                # A POST script prints {"status", "code", "message"}: the signature stays the vendor's code.
                full = f"{vendor['code']} {vendor.get('message') or ''}".strip()
                return None, RungFailure("error", None, full, _shown(full), True, vendor.get("status"), str(vendor["code"]))
            full = "\n".join(x for x in (err, out.strip()) if x)
            return None, RungFailure("error", None, full, _shown(full) or f"exit {proc.returncode}", True)
        if reason := vendor_failure(out, url):
            return None, RungFailure("error", None, reason, _shown(reason), True)
        text = page_text(out)
        # Raw stdout has no agent's judgment behind it: a short one-liner is no page (as `_direct` reads it).
        if len(text.strip()) < self.min_chars:
            return None, RungFailure("empty", None, "", "no readable text", False)
        if bad := self._vet(surf, url, text):
            return None, RungFailure(bad[0], bad[1], bad[2], bad[2], False)
        return text, None

    def _local(self, sid, surf, url, ctx, mcp_follows):
        """Run the surface's CLI or POST rung in this process: (result, route rows, halt).

        `rows` go to the MCP ask that follows, which logs the surface's one attempt. `halt` is
        set when a key switch or an exhausted pool leaves no MCP route worth asking. A failure
        is kept in the run dir, so a resume that still waits on the MCP ask neither runs the
        rung nor logs it again. A rate limit raises RateLimited: the wave halves and the task
        runs again.
        """
        from .driver import PoolExhausted, RateLimited

        kind, build = LOCAL_RUNGS[sid]
        memo = ctx.ledger.dir / f"{self._step_id(ctx, sid, url)}.local{'.m' if mcp_follows else ''}.json"
        if memo.exists():
            try:
                saved = json.loads(memo.read_text(encoding="utf-8"))
                return FetchResult(False, error=saved["error"], failures=saved["failures"]), saved["rows"], saved["halt"]
            except (OSError, ValueError, KeyError):
                memo.unlink(missing_ok=True)
        pool = surf.pool if ctx.keys is not None else None
        gen = ctx.keys.generation(pool) if pool else 0
        switched = exhausted = False
        for attempt in (0, 1):
            text, fail = self._rung_once(surf, kind, build(url), url, ctx)
            if text is not None:
                self._log(ctx, sid, kind, url, "ok", content=text.encode("utf-8"))
                return FetchResult(True, text, sid), [], False
            cls = fail.cls
            if fail.exec:
                # The whole error text decides the class, never a cut of it. A POST script's status and code
                # are classified as they are; a CLI's text is read as text (credit phrases over all of it).
                if ctx.keys is None:
                    cls = pool_gate.local_class(fail.status, fail.full)
                elif fail.code is not None:
                    cls = ctx.keys.classify(surf.server, fail.status, fail.full)
                else:
                    cls = ctx.keys.classify_text(surf.server, fail.full) if fail.full else "unknown"
            # An unknown failure with no vendor status or code is no evidence: next route, no retry, no rotation.
            if attempt == 0 and fail.exec and ctx.keys is not None and (cls != "unknown" or fail.code is not None):
                try:
                    decision = ctx.keys.on_failure(surf.server, status=fail.status, code=fail.full, url=url, seen_generation=gen, cls=cls)
                except PoolExhausted:
                    exhausted, decision = True, pool_gate.GIVE_UP
                if decision == pool_gate.RATE_LIMITED:
                    self._log(ctx, sid, kind, url, "error", "rate_limit", reason=fail.why)
                    raise RateLimited()
                if decision == pool_gate.RETRY:
                    switched = bool(pool) and ctx.keys.generation(pool) != gen
                    continue
            break
        status = "blocked" if cls == "blocked" else fail.row
        logged = None if status == "empty" else cls if cls in (*registry.ERROR_CLASSES, registry.UNAVAILABLE) else "unknown"
        why = "pool exhausted, skipped" if exhausted else fail.why
        halt = switched or exhausted
        rows = [{"route": kind, "status": status, "code": why}]
        if halt and mcp_follows:
            rows.append({"route": "mcp", "status": "error", "code": "not asked: the key switched or the pool is used up, and a running MCP server keeps its old key"})
        if halt or not mcp_follows:
            self._log(ctx, sid, kind, url, status, logged, reason=why, routes=rows)
        failures = [{"tool": f"{sid}:{kind}", "status": status, "code": why}]
        memo.parent.mkdir(parents=True, exist_ok=True)
        memo.write_text(json.dumps({"error": why, "failures": failures, "rows": rows, "halt": halt}), encoding="utf-8")
        return FetchResult(False, error=why, failures=failures), rows, halt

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

    def _agent(self, sid, surf, url, ctx, retried, allow_mcp=True, switched=False, prior=(), skip=()):
        routes = {kind: names for kind, names in surf.routes.items() if (allow_mcp or kind != "mcp") and kind not in skip}
        if switched:
            routes = {k: v for k, v in routes.items() if k in ("cli", "post")}
            if not routes:
                self._log(ctx, sid, next(iter(surf.routes)), url, "error", reason="key switched, no cli or script route to retry", prior=prior)
                return FetchResult(False, error="key switched, no cli or script route to retry")
        elif not routes:
            self._log(ctx, sid, next(iter(surf.routes)), url, "error", reason="no non-MCP route on this surface", prior=prior)
            return FetchResult(False, error="no non-MCP route on this surface")
        step = self._step_id(ctx, sid, url) + (".retry" if retried else "")
        # One drop file per URL, kept across a resume: the agent saves it before the run reads it.
        dest = ctx.drop_dir / f"{step}.txt"
        dest.parent.mkdir(parents=True, exist_ok=True)
        if ctx.keys is not None:
            ctx.keys.new_step()
        # Pinned when the ask is first raised, so a replay never reads a pool an earlier reply rotated.
        gen = pool_gate.pinned(ctx.ledger.dir, step, lambda: {surf.pool: ctx.keys.generation(surf.pool)})[surf.pool] if surf.pool and ctx.keys is not None else 0
        route_lines = "\n".join(f"- {kind}: " + ", ".join(registry.mcp_tool(surf.server, name) if kind == "mcp" else name for name in names) for kind, names in routes.items())
        head = f"url: {url}\nsurface: {sid}\nthe key switched: retry only through these routes, a running MCP server keeps the old key:\n" if switched else f"url: {url}\nsurface: {sid}\nroutes (try in this order; each later route is the fallback if an earlier one fails; report every route you tried):\n"
        payload = f"{head}{route_lines}\nsave the page text to: {dest}\n"
        if surf.server == "exa":
            payload += "Exa /contents policy: request text with maxCharacters 20000, livecrawl fallback; a 504 is blocked, not empty.\n"
        try:
            data = agents.call(ctx.runner, "discovery", "fetch", payload, step, required=("ok",))
        except agents.Unanswerable as exc:
            dest.unlink(missing_ok=True)
            if _first_sight(ctx, step, exc.reason):
                self._log(ctx, sid, next(iter(routes)), url, "error", "unknown", reason=f"unanswerable: {exc.reason}", prior=prior)
            return FetchResult(False, error=f"fetch ask unanswerable: {exc.reason}")
        route = data.get("route") if data.get("route") in routes else next(iter(routes))
        fresh = _first_sight(ctx, step, data)
        if data.get("ok") and dest.exists():
            text = dest.read_text(encoding="utf-8", errors="replace")
            dest.unlink(missing_ok=True)
            if bad := self._vet(surf, url, text):
                if fresh:
                    self._log(ctx, sid, route, url, bad[0], bad[1], reason=bad[2], prior=prior)
                return FetchResult(False, error=bad[2])
            # A usable agent fetch settles the URL however short the text is;
            # the next surface is only tried when the ask failed (ADR 0015).
            if text.strip():
                if fresh:
                    _record_routes(ctx, url, [*prior, *_unreported_rows(routes, data, upto=route)], sid)
                    self._log(ctx, sid, route, url, "ok", content=text.encode("utf-8"))
                return FetchResult(True, text, sid)
            if fresh:
                self._log(ctx, sid, route, url, "empty", reason="no readable text", prior=prior)
            return FetchResult(False, error="surface returned no readable text")
        dest.unlink(missing_ok=True)
        err = data.get("error") or {}
        ats = [a for a in (data.get("attempts") or []) if isinstance(a, dict)] or [{"route": route, "status": err.get("status"), "code": err.get("code")}]

        def code_of(a):
            parts = [str(x) for x in (a.get("status"), a.get("code")) if x not in (None, "", "-")]
            return " ".join(parts) or "no status from agent"

        def cls_of(a):
            return ctx.keys.classify(surf.server, a.get("status"), a.get("code")) if ctx.keys is not None else pool_gate.local_class(a.get("status"), a.get("code"))

        rows = [*prior, *({"route": str(a.get("route") or route), "status": "blocked" if cls_of(a) == "blocked" else "error", "code": code_of(a)} for a in ats)]
        rows += _unreported_rows(routes, data)
        pick = next((a for a in ats if cls_of(a) in pool_gate.ROTATE_CLASSES), None) or next((a for a in ats if cls_of(a) == "rate_limit"), None) or ats[-1]
        status, code = pick.get("status"), pick.get("code")
        cls = cls_of(pick)
        why = "; ".join(f"{r['route']} {r['code']}" for r in rows)[:300]
        if fresh:
            self._log(ctx, sid, str(pick.get("route") or route), url, "blocked" if cls == "blocked" else "error", cls, reason=why, routes=rows)
        if ctx.keys is None:
            decision = pool_gate.NEXT_SURFACE
        else:
            decision = pool_gate.once(ctx.ledger.dir, step, data, lambda: [ctx.keys.on_failure(surf.server, status=status, code=code, url=url, seen_generation=gen)], exhausted=pool_gate.GIVE_UP)[0]
        # Unpinned once the reply is handled, so a replay cannot see the switch by the generation: the mark keeps it.
        switch_mark = ctx.ledger.dir / f"{step}.switched"
        rotated = bool(ctx.keys is not None and surf.pool and ctx.keys.generation(surf.pool) != gen) or switch_mark.exists()
        if rotated:
            switch_mark.touch()
        if not retried and decision in (pool_gate.RETRY, pool_gate.RATE_LIMITED):
            if decision == pool_gate.RATE_LIMITED:
                ctx.sleep(self.rate_limit_wait)
            # The driver ran this surface's CLI or POST rung before the ask: after a switch, no route is left to retry.
            if rotated and skip:
                return FetchResult(False, error=why, failures=[{"tool": f"{sid}:{r['route']}", "status": r["status"], "code": r["code"]} for r in rows])
            return self._agent(sid, surf, url, ctx, True, allow_mcp=allow_mcp, switched=rotated, skip=skip)
        return FetchResult(False, error=why, failures=[{"tool": f"{sid}:{r['route']}", "status": r["status"], "code": r["code"]} for r in rows])
