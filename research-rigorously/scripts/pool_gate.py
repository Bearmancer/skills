"""Run-state key policy: what a failed call means for the key pool (ADR 0017, 0044, 0048, 0051).

Pools, keys, state and vendor error signatures live in the mcp-key-rotation skill; this module asks it through `rotation_client` and decides retry, next surface, rate-limit wait or give-up.
The two-distinct-URL window for unknown failures is counted in memory per run process, not in `keystate.json` (rotation owns that file).
"""

import hashlib
import json
import re
import sys
import threading
import time
from pathlib import Path

from . import registry
from .driver import PoolExhausted

RETRY, NEXT_SURFACE, RATE_LIMITED, GIVE_UP = "retry", "next_surface", "rate_limited", "give_up"
ROTATE_CLASSES = ("out_of_credit", "bad_key")
UNKNOWN_URLS_TO_ROTATE = 2


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def once(run_dir, step, reply, handle, exhausted=None):
    seen = run_dir / f"{step}-{digest(repr(reply))}.handled"
    if seen.exists():
        return seen.read_text(encoding="utf-8").split()
    try:
        decisions = handle()
    except PoolExhausted:
        if exhausted is None:
            seen.write_text(RETRY, encoding="utf-8")
            _unpin(run_dir, step)
            raise
        decisions = [exhausted]
    seen.write_text(" ".join(decisions), encoding="utf-8")
    _unpin(run_dir, step)
    return decisions


def _unpin(run_dir, step):
    # This reply is handled: the step's next ask is raised under the pool as it is now.
    (Path(run_dir) / f"{step}.gen").unlink(missing_ok=True)


def pinned(run_dir, step, read):
    """The pool generations a step's ask was raised under, kept in `<step>.gen`.

    Read once, when the ask is first raised, and replayed after: a resume that
    re-reads the generation after an earlier reply rotated the pool would hand
    `rotate --if-generation` the new value, and one burned key would rotate the
    pool again for every reply in the wave.
    """
    path = Path(run_dir) / f"{step}.gen"
    if path.exists():
        try:
            return {str(k): int(v) for k, v in json.loads(path.read_text(encoding="utf-8")).items()}
        except (OSError, ValueError, AttributeError) as err:
            print(f"warning: unreadable {path}, reading generations again: {err}", file=sys.stderr)
    gens = read()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(gens, sort_keys=True), encoding="utf-8")
    return gens


def _no_evidence(status, code):
    return all(value is None or str(value).strip() in ("", "-", "None") for value in (status, code))


def _signature(status, code):
    token = re.split(r"[\s(]", str(code or "").strip(), maxsplit=1)[0]
    return f"{status}:{token}"


def local_class(status=None, code=None):
    """The class of a failure on a server with no pool: only the transport markers are known."""
    needles = {str(x).lower() for x in (status, code) if x not in (None, "", "-")}
    if any(marker in needle for marker in registry.UNAVAILABLE_MARKERS for needle in needles):
        return registry.UNAVAILABLE
    return "unknown"


class KeyManager:
    def __init__(self, reg, client, *, reconnect_wait=5.0, sleep=time.sleep):
        self.reg = reg
        self.client = client
        self.reconnect_wait = reconnect_wait
        self.sleep = sleep
        self._unkeyed_unknown = set()
        self._unknown_urls = {}
        # Wave tasks run in threads: the unknown-failure window is read and cut under one lock.
        self._lock = threading.Lock()

    def new_step(self):
        self.client.drop_cache()

    def _pool(self, server):
        srv = self.reg["servers"].get(server)
        if srv is None:
            raise registry.RegistryError(f"unknown server {server}")
        return srv.get("pool") if srv.get("keyed") else None

    def classify(self, server, status=None, code=None):
        pool = self._pool(server)
        return local_class(status, code) if pool is None else self.client.classify(pool, status, code)

    def fingerprints(self, pool):
        return {row["fp"]: {"account": row["account"], "active": row["active"]} for row in self.client.state(pool)["fingerprints"]}

    def generation(self, pool):
        return int(self.client.state(pool)["generation"])

    def guard(self, server):
        pool = self._pool(server)
        if pool is not None and self.client.state(pool)["exhausted"]:
            raise PoolExhausted(pool, "every key is inside its reset window")

    def _note_unknown(self, pool, signature, url):
        with self._lock:
            urls = self._unknown_urls.setdefault((pool, signature), set())
            urls.add(digest(url))
            if len(urls) >= UNKNOWN_URLS_TO_ROTATE:
                del self._unknown_urls[(pool, signature)]
                return True
            return False

    def _rotation_decision(self, server, pool, seen_generation, reason):
        if not self.fingerprints(pool):
            return NEXT_SURFACE
        answer = self.client.rotate(pool, seen_generation, reason)
        if answer.get("reason") == "exhausted":
            raise PoolExhausted(pool, f"{len(self.fingerprints(pool))} keys exhausted")
        self.sleep(self.reconnect_wait)
        self.guard(server)
        return RETRY

    MAX_ARGV_TEXT = 6000  # a classify argument stays far inside the Windows command-line limit

    def classify_text(self, server, text):
        """The class of failure text with no status or code, such as a CLI's output.

        Credit and bad-key phrases are read over the whole text (stdin); the pool's other
        patterns over as much as one argument can carry.
        """
        pool = self._pool(server)
        if pool is None:
            return local_class(None, text)
        got = self.client.classify_text(pool, text)
        if got in ("credit", "bad_key"):
            return "out_of_credit" if got == "credit" else got
        return self.client.classify(pool, None, text[: self.MAX_ARGV_TEXT])

    def on_failure(self, server, *, status=None, code=None, url="", seen_generation=0, cls=None):
        pool = self._pool(server)
        if cls is None:
            if _no_evidence(status, code):
                return NEXT_SURFACE
            cls = self.classify(server, status, code)
        if cls in (registry.UNAVAILABLE, "blocked"):
            return NEXT_SURFACE
        if cls == "rate_limit":
            return RATE_LIMITED
        if cls in ROTATE_CLASSES:
            if pool is None:
                return GIVE_UP
            return self._rotation_decision(server, pool, seen_generation, "credit" if cls == "out_of_credit" else "unknown")
        signature = _signature(status, code)
        if pool is None:
            key = (server, signature, url)
            if key in self._unkeyed_unknown:
                return NEXT_SURFACE
            self._unkeyed_unknown.add(key)
            return RETRY
        if self._note_unknown(pool, signature, url):
            return self._rotation_decision(server, pool, seen_generation, "unknown")
        return RETRY
