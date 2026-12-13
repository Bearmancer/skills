import hashlib
import json
import math
import os
import re
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urldefrag, urlparse

import yaml

from . import asks, ledger, log_attempt

DEFAULT_STATE_ROOT = Path.home() / ".rigor"
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def topic_slug(topic):
    """One safe path component: a topic names state dirs, page files and URLs."""
    if not SLUG.fullmatch(topic):
        raise ValueError(f"topic {topic!r} is not a lowercase hyphenated slug")
    return topic


def _root(state_root=None):
    return Path(state_root).expanduser() if state_root else DEFAULT_STATE_ROOT


def keystate_file(state_root=None):
    """The one key-state file, shared by every run (ADR 0038, 0050)."""
    return _root(state_root) / "keystate.json"


def publish_lock_file(state_root=None):
    """The one publish lock, shared by every run (ADR 0024)."""
    return _root(state_root) / "publish.lock"


_LINK_FAILURE_LOCK = threading.Lock()
_HOST_ROUTES_LOCK = threading.Lock()

# Step names of a fresh run are readable (host and claim ids beside the hash); a run made
# before this has no `naming` key and keeps its names, so the `.logged`, `.handled` and
# pinned-generation markers keyed by step name never replay a rotation (ADR 0053).
NAMING = 2


def naming_of(ctx):
    return getattr(getattr(ctx, "cfg", None), "naming", 1)


def url_tag(url, naming=1):
    """The part of a step name that stands for a URL: its hash, and from naming 2 its host first."""
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:10]
    host = re.sub(r"[^a-z0-9]+", "-", (urlparse(url).hostname or "").lower()).strip("-")[:30] if naming >= 2 else ""
    return f"{host}.{digest}" if host else digest


def ids_tag(ids, naming=1):
    """The part of a step name that stands for a set of claim or source ids: a hash, and from naming 2 the ids themselves when they are few."""
    joined = "-".join(ids)
    if naming >= 2 and len(joined) <= 40:
        return joined
    return hashlib.sha256("\0".join(ids).encode("utf-8")).hexdigest()[:8]


class Layout:
    """The one place that maps a topic to the paths of its state.

    Nothing else builds a state path, and no path carries a run id: one run per
    topic. Sources sit beside the run so a start that wipes `run/` keeps them.
    """

    def __init__(self, state_root, topic):
        self.state_root = _root(state_root)
        self.topic = topic_slug(topic)
        self.root = self.state_root / self.topic
        self.sources = self.root / "sources"
        self.run = self.root / "run"
        self.keystate = keystate_file(self.state_root)
        self.publish_lock = publish_lock_file(self.state_root)
        self.link_failures = self.state_root / "link-failures.jsonl"
        self.host_routes = self.state_root / "host-routes.json"
        # Kept beside `run/`, so `start --restart` (which wipes `run/`) keeps both (ADR 0052).
        self.clock = self.root / "clock.json"
        self.replies = self.root / "replies"
        self.run_yaml = self.run / "run.yaml"
        self.asks = self.run / "ASKS.md"
        self.report = self.run / "REPORT.md"
        self.needs_you = self.run / "NEEDS_YOU.md"
        self.claims = self.run / "claims.yaml"
        self.sources_yaml = self.run / "sources.yaml"
        self.attempts = self.run / "attempts.jsonl"
        self.ask_state = self.run / asks.STORE
        self.batches = self.run / "batches"
        self.drafts = self.run / "drafts"
        self.lessons = self.run / "lessons"
        self.media = self.run / "media"
        self.site = self.run / "site"

    def record_link_failure(self, row):
        self.link_failures.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(row, ensure_ascii=True) + "\n"
        # Wave tasks log from threads: one write per row, never two interleaved.
        with _LINK_FAILURE_LOCK, self.link_failures.open("a", encoding="utf-8") as fh:
            fh.write(line)

    def _host_routes(self):
        """The host -> demoted surfaces map; an unreadable file counts as empty, with a stderr line (ADR 0048)."""
        try:
            data = json.loads(self.host_routes.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("not a JSON object")
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            print(f"host-routes.json unreadable, starting with no demotions: {self.host_routes}: {exc}", file=sys.stderr)
            return {}
        return {host: [s for s in sids if isinstance(s, str)] for host, sids in data.items() if isinstance(sids, list)}

    @staticmethod
    def _host(url):
        return urlparse(url).netloc.lower() if url.startswith(("http://", "https://")) else ""

    def _save_host_routes(self, routes):
        # Only an order rides on this file: a write that fails must never fail the read that led to it.
        try:
            _atomic_write(self.host_routes, json.dumps(routes, sort_keys=True) + "\n")
        except OSError as exc:
            print(f"host-routes.json not saved: {self.host_routes}: {exc}", file=sys.stderr)

    def host_demoted(self, url):
        """Surfaces that failed for this URL's host in an earlier read, in the order they failed.

        A memory across runs, built from the failure rows: the ladder tries these last for the host, never
        skips them, and never drops them (ADR 0048).
        """
        with _HOST_ROUTES_LOCK:
            return list(self._host_routes().get(self._host(url), []))

    def demote_host_route(self, url, surface):
        host = self._host(url)
        if not host:
            return
        with _HOST_ROUTES_LOCK:
            routes = self._host_routes()
            if surface not in routes.setdefault(host, []):
                routes[host].append(surface)
                self._save_host_routes(routes)

    def clear_host_demotion(self, url, surface):
        """A surface that read the host again is no longer demoted for it."""
        host = self._host(url)
        with _HOST_ROUTES_LOCK:
            routes = self._host_routes()
            if surface not in routes.get(host, []):
                return
            routes[host].remove(surface)
            if not routes[host]:
                del routes[host]
            self._save_host_routes(routes)

    def source_file(self, name):
        """The text file for source `name` (`sN`), one file per source."""
        return self.sources / f"{name}.txt"


class Config:
    def __init__(self, gate_batch=10, site_url=None, max_source_chunks=None, max_claims=50, max_asks=None, state_root=None, providers=None, max_minutes=None, max_spawns=None, max_url_attempts=None, naming=1):
        self.state_root = _root(state_root)
        self.naming = naming
        self.max_source_chunks = max_source_chunks
        self.max_claims = max_claims
        self.max_asks = ASKS_PER_CLAIM * max_claims if max_asks is None else max_asks
        self.max_minutes = max_minutes
        self.max_spawns = max_spawns
        self.max_url_attempts = max_url_attempts
        self.gate_batch = gate_batch
        self.site_url = site_url
        self.providers = list(providers) if providers else None


BUDGET_KEYS = ("max_claims", "max_source_chunks", "max_asks", "max_minutes", "max_spawns", "max_url_attempts")
# The run's hard brakes (ADR 0052): wall clock from the first start, and fresh-subagent
# batches over the whole topic. Both survive `--restart`; only the user extends them.
DEFAULT_MAX_MINUTES = 90
# The spawn cap follows the claim cap: two verification rounds cost about
# SPAWNS_PER_CLAIM batches a claim on top of SPAWN_BASE for discovery, gates and
# conformance (measured 2026-12-13, evals/results.md: e4 round 1 took 9 batches
# for 50 claims, e3 about 3 a round for 6). 50 claims give 26.
SPAWN_BASE = 8
SPAWNS_PER_CLAIM = 0.36


def spawns_for_claims(max_claims):
    return SPAWN_BASE + math.ceil(SPAWNS_PER_CLAIM * max_claims)


DEFAULT_MAX_SPAWNS = spawns_for_claims(50)
# Batches kept back from the gathering phases for the gate verifier and challenger.
GATE_SPAWNS = 2
# Discovery and extraction stop making claims once they have used this share of the
# clock or of the gathering batches, so verification always has the rest.
CLAIM_PHASE_SHARE = 0.5
# Verification costs about 8 asks per claim (the Bernie run: 322 asks, 40 claims).
ASKS_PER_CLAIM = 8


def apply_budget(cfg, overrides):
    """Resolve the run's budgets once, at run start, whatever the mode."""
    overrides = overrides or {}
    for key in BUDGET_KEYS:
        value = overrides.get(key)
        if value is not None:
            setattr(cfg, key, value)
    if overrides.get("max_asks") is None:
        # An explicit --max-asks wins; otherwise the ceiling follows the claim cap.
        cfg.max_asks = ASKS_PER_CLAIM * cfg.max_claims
    if cfg.max_minutes is None:
        cfg.max_minutes = DEFAULT_MAX_MINUTES
    if cfg.max_spawns is None:
        cfg.max_spawns = spawns_for_claims(cfg.max_claims)


class RunBudget:
    """The topic's wall clock and spawn count, in `<topic>/clock.json` (ADR 0052).

    The clock starts at the topic's first `start` and is never reset by `--restart`
    or `resume`; a done run deletes it with the rest of the topic. A spawn is one
    batch file the driver writes (one fresh subagent): the driver never sees the
    agent's own spawns, so the batch count is the count code can hold. The gathering
    phases may use `max_spawns - GATE_SPAWNS`; the rest is kept for the gates.
    """

    def __init__(self, path, max_minutes=DEFAULT_MAX_MINUTES, max_spawns=DEFAULT_MAX_SPAWNS, clock=None):
        self.path = Path(path)
        self.max_minutes = max_minutes
        self.max_spawns = max_spawns
        self.clock = clock or (lambda: datetime.now(UTC))
        self._lock = threading.Lock()

    def _read(self):
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _write(self, data):
        _atomic_write(self.path, json.dumps(data, sort_keys=True) + "\n")

    def begin(self):
        """Start the clock unless it already runs; returns the start stamp."""
        with self._lock:
            data = self._read()
            if not data.get("started_at"):
                data = {"started_at": now_stamp(self.clock), "spawns": 0}
                self._write(data)
            return data["started_at"]

    def started_at(self):
        raw = self._read().get("started_at")
        return datetime.strptime(raw, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC) if raw else None

    def minutes_used(self):
        start = self.started_at()
        return 0.0 if start is None else (self.clock() - start).total_seconds() / 60

    def expired(self):
        return self.max_minutes is not None and self.started_at() is not None and self.minutes_used() >= self.max_minutes

    def spawns(self):
        return int(self._read().get("spawns") or 0)

    def gathering_cap(self):
        return None if self.max_spawns is None else max(self.max_spawns - GATE_SPAWNS, 1)

    def slots(self, gathering):
        """Batches still allowed: in the gathering phases, or overall."""
        if self.max_spawns is None:
            return None
        cap = self.gathering_cap() if gathering else self.max_spawns
        return max(cap - self.spawns(), 0)

    def claim_share_spent(self):
        """Discovery's half is gone: the clock or the gathering batches (ADR 0052)."""
        if self.max_minutes is not None and self.started_at() is not None and self.minutes_used() >= self.max_minutes * CLAIM_PHASE_SHARE:
            return True
        cap = self.gathering_cap()
        return cap is not None and self.spawns() >= cap * CLAIM_PHASE_SHARE

    def spend(self, n):
        with self._lock:
            data = self._read()
            data.setdefault("started_at", now_stamp(self.clock))
            data["spawns"] = int(data.get("spawns") or 0) + n
            self._write(data)

    def line(self):
        spawns = f"{self.spawns()}/{self.max_spawns}" if self.max_spawns is not None else str(self.spawns())
        return f"minutes {self.minutes_used():.0f}/{self.max_minutes} · spawns {spawns}"


def now_stamp(clock=None):
    return (clock() if clock else datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_url(url):
    return urldefrag(url.strip())[0].rstrip("/").lower()


def tier_for(reg, kind, url=""):
    host = (urlparse(url).hostname or "").lower()
    for domain, tier in (reg.get("tier_overrides") or {}).items():
        if host == domain or host.endswith("." + domain):
            return tier
    for tier, kinds in reg["tiers"].items():
        if kind in kinds:
            return tier
    return "T3"


def source_kinds(reg):
    return [k for kinds in reg["tiers"].values() for k in kinds]


_REPLACE_LOCK = threading.Lock()


def _atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    for i in range(8):
        try:
            with _REPLACE_LOCK:
                tmp.replace(path)
            return
        except PermissionError:
            if i == 7:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(0.02 * (i + 1))


class Ledger:
    def __init__(self, topic_dir):
        self.dir = topic_dir
        self.claims_path = topic_dir / "claims.yaml"
        self.sources_path = topic_dir / "sources.yaml"
        self.attempts_path = topic_dir / "attempts.jsonl"
        self.lock = threading.RLock()
        self.claims_doc = {"schema": 1, "claims": []}
        self.sources_doc = {"schema": 1, "sources": []}
        self.load()

    def load(self):
        with self.lock:
            if self.claims_path.exists():
                self.claims_doc = ledger.load_claims(self.claims_path) or {"schema": 1, "claims": []}
            if self.sources_path.exists():
                self.sources_doc = ledger.load_sources(self.sources_path) or {"schema": 1, "sources": []}
            self.claims_doc.setdefault("claims", [])
            self.sources_doc.setdefault("sources", [])

    def save(self):
        with self.lock:
            _atomic_write(self.sources_path, yaml.safe_dump(self.sources_doc, sort_keys=False, allow_unicode=True, width=100))
            _atomic_write(self.claims_path, ledger.dump_claims(self.claims_doc))

    @property
    def claims(self):
        return self.claims_doc["claims"]

    @property
    def sources(self):
        return self.sources_doc["sources"]

    def attempts(self):
        return ledger.load_attempts(self.attempts_path)

    def claim(self, cid):
        for c in self.claims:
            if c["id"] == cid:
                return c
        raise KeyError(cid)

    def source(self, sid):
        for s in self.sources:
            if s["id"] == sid:
                return s
        raise KeyError(sid)

    def sources_by_id(self):
        return {s["id"]: s for s in self.sources}

    def _next(self, prefix, rows):
        top = max((int(r["id"][1:]) for r in rows), default=0)
        return f"{prefix}{top + 1}"

    def add_claim(self, text, origin, cluster=None, anchors=None):
        text = " ".join(text.split())
        h = ledger.claim_hash(text)
        with self.lock:
            for c in self.claims:
                if c["hash"] == h:
                    for a in anchors or []:
                        if a not in c.setdefault("anchors", []):
                            c["anchors"].append(a)
                    return c, False
            claim = {
                "id": self._next("c", self.claims),
                "text": text,
                "hash": h,
                "status": "open",
                "origin": origin,
                "rounds": 0,
                "paradigms_tried": [],
                "evidence": [],
            }
            if cluster:
                claim["cluster"] = cluster
            if anchors:
                claim["anchors"] = list(anchors)
            self.claims.append(claim)
            return claim, True

    def add_source(self, url, *, kind, tier, publisher, status="read", fail_reason=None, language=None, authority=None, cites=None, retrieved_at=None, content_hash=None, raw_path=None):
        key = normalize_url(url)
        with self.lock:
            existing = next((s for s in self.sources if normalize_url(s["url"]) == key), None)
            row = {"url": url.strip(), "kind": kind, "tier": tier, "publisher": publisher or "unknown", "status": status}
            optional = {"language": language, "authority": authority, "cites": cites, "retrieved_at": retrieved_at, "content_hash": content_hash, "raw_path": raw_path}
            row.update({k: v for k, v in optional.items() if v})
            if status == "failed":
                row["fail_reason"] = fail_reason or "unspecified"
            if existing is not None:
                if existing["status"] == "read" or status == "failed":
                    return existing
                existing.update(row)
                existing.pop("fail_reason", None)
                return existing
            row["id"] = self._next("s", self.sources)
            self.sources.append({"id": row.pop("id"), **row})
            return self.sources[-1]

    def add_evidence(self, cid, source_id, stance, locator, quote, **extra):
        with self.lock:
            claim = self.claim(cid)
            sig = (source_id, ledger.normalize_text(locator), ledger.normalize_text(quote), stance)
            for ev in claim["evidence"]:
                if (ev["source"], ledger.normalize_text(ev["locator"]), ledger.normalize_text(ev["quote"]), ev["stance"]) == sig:
                    return False
            entry = {"source": source_id, "locator": locator, "quote": quote, "stance": stance}
            entry.update({k: v for k, v in extra.items() if v not in (None, "", False) or k == "text_corroboration" and v})
            claim["evidence"].append(entry)
            return True

    def append_attempt(self, record):
        with self.lock:
            log_attempt.append(self.attempts_path, record)

    def next_source_id(self):
        with self.lock:
            return self._next("s", self.sources)

    def add_chapter(self, parent, *, n, source_id, raw_path):
        """Register one chapter of a media source as its own source row (ADR 0038)."""
        with self.lock:
            row = {"id": source_id, "url": f"{parent['url']}#ch{n}", "kind": parent.get("kind") or "unknown", "tier": parent["tier"], "publisher": parent["publisher"], "status": "read", "raw_path": raw_path}
            if parent.get("retrieved_at"):
                row["retrieved_at"] = parent["retrieved_at"]
            self.sources.append(row)
            return row

    def clusters(self):
        seen = {}
        for c in self.claims:
            label = c.get("cluster")
            if label:
                seen.setdefault(ledger.normalize_text(label), label)
        return list(seen.values())


class RawStore:
    cue_stamp = re.compile(r"\[\d{1,2}:\d{2}(?::\d{2})?\]\s*")

    def __init__(self, layout):
        self.dir = layout.sources

    def put(self, name, text):
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / f"{name}.txt").write_text(text, encoding="utf-8", newline="\n")
        return f"{name}.txt", hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]

    def get(self, raw_path):
        if not raw_path:
            return None
        path = self.dir / Path(raw_path).name
        return path.read_text(encoding="utf-8") if path.exists() else None

    @staticmethod
    def contains(text, quote):
        needle = ledger.normalize_text(quote)
        return bool(needle) and needle in ledger.normalize_text(RawStore.cue_stamp.sub(" ", text))


class Context:
    def __init__(self, site_root, main_root, topic, reg, runner, fetcher, publisher, cfg=None, keys=None, audit_urls=None, live_fetch=None, clock=None, sleep=time.sleep):
        self.site_root = site_root
        self.main_root = main_root
        self.topic = topic
        self.reg = reg
        self.runner = runner
        self.fetcher = fetcher
        self.publisher = publisher
        self.cfg = cfg if cfg is not None else Config()
        self.keys = keys
        self.audit_urls = audit_urls
        self.live_fetch = live_fetch
        self.clock = clock
        self.sleep = sleep
        self.layout = Layout(self.cfg.state_root, self.topic)
        # Both exist before any ask is written: asks and fetch drops name them.
        self.layout.sources.mkdir(parents=True, exist_ok=True)
        self.layout.run.mkdir(parents=True, exist_ok=True)
        self.topic_dir = self.layout.run
        self.ledger = Ledger(self.topic_dir)
        self.raw = RawStore(self.layout)
        # Where an agent saves a page it fetched; the driver admits it as sN.txt.
        self.drop_dir = self.layout.sources
        self.step_data = {}

    def stamp(self):
        return now_stamp(self.clock)

    def work_file(self, name):
        path = self.layout.run / name
        path.parent.mkdir(parents=True, exist_ok=True)
        return path
