"""The rotation check bar: `rotate.py selfcheck`.

One line per check (PASS name / FAIL name: reason), a final count, exit 0 only when every check passes.
No credentials, no network, no real state: every check runs in temp dirs with injected read seams, a
file-store profile, and the registry writes (HKCU, broadcast) replaced by tripwires.
"""

import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import secrets as rnd
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from rotation import core, usage

SKILL = core.ROOT.parent
LADDER = SKILL.parent / core.LADDER_SKILL
CHECKS = []
REAL_REGISTRY = (core.get_user, core.set_user, core.broadcast_change)
TABLE_BEGIN, TABLE_END = "<!-- pools-tables:begin -->", "<!-- pools-tables:end -->"


def check(name, source):
    def deco(fn):
        CHECKS.append((name, source, fn))
        return fn

    return deco


# ---------------------------------------------------------------- helpers


def raises(exc, fn):
    try:
        fn()
    except exc:
        return True
    return False


@contextlib.contextmanager
def env(**changes):
    saved = {k: os.environ.get(k) for k in changes}
    try:
        for key, value in changes.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        yield
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def cli(argv, stdin=None, **seams):
    out, err, code = io.StringIO(), io.StringIO(), 0
    old = sys.stdin
    if stdin is not None:
        sys.stdin = io.StringIO(stdin)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                core.main(argv, **seams)
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    finally:
        sys.stdin = old
    return code, out.getvalue(), err.getvalue()


def zz(tmp, *, keys="ABC", active="A", reset="unknown", verified=False, text=(), status=(401,), verify=("usage", "probe"), fixture=None, with_usage=True):
    """A synthetic pool `zzrot` with a file store: values, secrets, state root and the profile file."""
    tmp = Path(tmp)
    secrets_dir = tmp / "secrets"
    secrets_dir.mkdir(parents=True, exist_ok=True)
    values = {k: f"zz{k.lower()}-{rnd.token_hex(8)}" for k in keys}
    (secrets_dir / "Zzrot.env").write_text("".join(f"{k}_ZZROT_API_KEY={v}\n" for k, v in values.items()), encoding="utf-8")
    store = tmp / "active.json"
    store.write_text(json.dumps({"ZZROT_API_KEY": values[active]}), encoding="utf-8")
    bad = {"status": list(status), "text": list(text), "verified": verified}
    if fixture:
        bad["fixture"] = fixture
    pool = {
        "env": "ZZROT_API_KEY",
        "pattern": r"^(?P<acct>[A-Z0-9]+)_ZZROT_API_KEY$",
        "secrets_dir": str(secrets_dir),
        "state_root": str(tmp / "state"),
        "store": {"kind": "file", "path": str(store)},
        "reset": reset,
        "verify": list(verify),
        "probe": {"method": "GET", "url": "https://zz.invalid/probe", "header": "X-Key", "prefix": ""},
        "errors": {"bad_key": bad, "out_of_credit": ["402"]},
    }
    if with_usage:
        pool["usage"] = {"url": "https://zz.invalid/usage", "header": "X-Key", "prefix": ""}
    profile = tmp / "profile.json"
    profile.write_text(json.dumps({"pools": {"zzrot": pool}}), encoding="utf-8")
    return SimpleNamespace(
        tmp=tmp,
        values=values,
        store=store,
        state_root=tmp / "state",
        state=tmp / "state" / "keystate.json",
        profile=profile,
        fp={k: core.fingerprint(v) for k, v in values.items()},
    )


def active_of(z):
    value = json.loads(z.store.read_text(encoding="utf-8")).get("ZZROT_API_KEY")
    return next((k for k, v in z.values.items() if v == value), None)


def gen_of(z, pool="zzrot"):
    return core.KeyState(z.state).generation(pool)


def failure(z, **kw):
    kw.setdefault("headroom", False)
    kw.setdefault("client", "claude")
    kw.setdefault("route", "mcp")
    kw.setdefault("cls", "credit")
    return core.handle_failure("zzrot", **kw)


class Reads:
    """Injected verify reads that count their calls and never touch the network."""

    def __init__(self, usage_code=None, probe_code=None, delay=0.0):
        self.codes = {"usage": usage_code, "probe": probe_code}
        self.calls = []
        self.delay = delay
        self.lock = threading.Lock()

    def reader(self, method):
        def read(_pool, _key):
            with self.lock:
                self.calls.append(method)
            time.sleep(self.delay)
            return self.codes[method]

        return read

    @property
    def kw(self):
        return {"usage_read": self.reader("usage"), "probe_read": self.reader("probe")}


# ---------------------------------------------------------------- rendered tables (references/rotation.md equals pools.json)

POOL_COLS = ("pool", "env", "account pattern", "reset", "usage read", "verify chain", "mcp kind")
ERR_COLS = ("pool", "bad_key status", "bad_key text", "bad_key verified", "out_of_credit", "rate_limit", "blocked", "unverified")


def _cell(value):
    if value in (None, [], ""):
        return "none"
    items = value if isinstance(value, list) else [value]
    return ", ".join(f"`{item}`" for item in items).replace("|", "\\|")


def render_tables(pools=None):
    pools = pools if pools is not None else core.base_pools()["pools"]
    first, second = [], []
    for name in sorted(pools):
        p = pools[name]
        usage_cell = None if p["usage"] is None else (" ".join(p["usage"]["cli"]) if "cli" in p["usage"] else p["usage"]["url"])
        first.append([_cell(name), _cell(p["env"]), _cell(p["pattern"]), _cell(p["reset"]), _cell(usage_cell), _cell(p["verify"]), _cell(p["mcp"]["kind"])])
        e = p["errors"]
        bad = e["bad_key"]
        second.append([_cell(name), _cell([str(s) for s in bad["status"]]), _cell(bad["text"]), _cell("true" if bad["verified"] else "false"), _cell(e.get("out_of_credit")), _cell(e.get("rate_limit")), _cell(e.get("blocked")), _cell(p["unverified"])])
    return [(POOL_COLS, first), (ERR_COLS, second)]


def render_markdown():
    blocks = []
    for header, rows in render_tables():
        lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
        lines += ["| " + " | ".join(row) + " |" for row in rows]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def parse_tables(text):
    tables, current = [], None
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            current = None
            continue
        cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip("|"))]
        if all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
            continue
        if current is None:
            current = []
            tables.append(current)
        current.append(cells)
    return tables


# ---------------------------------------------------------------- moved from research-rigorously (21)


@check("mech.key-line-warning", "moved")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        env_file = tmp / "tavily.env"
        env_file.write_text("ACCT1_TAVILY_API_KEY=secretvalue123\nBAREKEYNOEQUALS\n", encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            dotenv = core.get_dotenv_map(env_file)
        warning = err.getvalue()
        assert str(env_file) in warning and "1 line" in warning, warning
        assert "BAREKEYNOEQUALS" not in warning and "secretvalue123" not in warning
        assert core.get_pool(dotenv, "tavily")


@check("keys.unknown-rotation-24h", "moved")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = zz(tmp)
        with env(ROTATE_PROFILE=str(z.profile)):
            state = core.KeyState(z.state)
            assert not state.note_unknown_failure("zzrot", "500:X", "https://x.test/1")
            assert state.note_unknown_failure("zzrot", "500:X", "https://x.test/2")
            answer = core.rotate_service("zzrot", 0, "unknown")
            assert answer["rotated"] and gen_of(z) == 1, answer
            entry = json.loads(z.state.read_text(encoding="utf-8"))["keys"]["zzrot"][z.fp["A"]]
            assert entry["reset"] == "unknown", entry
            stamp = datetime.strptime(entry["exhausted_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
            assert core.reset_at(stamp, "unknown") - stamp == timedelta(hours=24)
            assert not core.rotate_service("zzrot", 0, "unknown")["rotated"] and gen_of(z) == 1
            assert core.KeyState(z.state).data["unknown"] == {}, "a rotation clears the unknown-failure counts"


@check("keys.credit-rotation-registry-reset", "moved")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = zz(tmp, reset="monthly")
        with env(ROTATE_PROFILE=str(z.profile)):
            assert core.rotate_service("zzrot", 0, "credit")["rotated"]
            assert json.loads(z.state.read_text(encoding="utf-8"))["keys"]["zzrot"][z.fp["A"]]["reset"] == "monthly"


@check("registry.unavailable-class", "moved")
def _():
    assert core.classify("exa", None, "not available in session") == "unavailable"
    assert core.classify("exa", 500, "X") == "unknown"


@check("keys.mark-without-stamp-is-available", "moved")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "keystate.json"
        path.write_text(json.dumps({"keys": {"exa": {"fp1": {"reset": "unknown"}}}}), encoding="utf-8")
        assert core.KeyState(path).is_available("exa", "fp1")


@check("keys.guard-pools-survives-mark-without-stamp", "moved")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = zz(tmp)
        marks = {fp: {"reset": "unknown"} for fp in ("fp1", "fp2", "fp3")}
        z.state.parent.mkdir(parents=True, exist_ok=True)
        z.state.write_text(json.dumps({"keys": {pool: marks for pool in [*core.base_pools()["services"], "zzrot"]}}), encoding="utf-8")
        with env(ROTATE_PROFILE=str(z.profile)):
            for pool in core._services():
                report = core.state_report(pool, env_path=Path(tmp) / "none", state_root=z.state_root if pool != "zzrot" else None)
                assert report["exhausted"] is False, pool


@check("registry.transport-errors-unavailable", "moved")
def _():
    for code in ("Connection closed", "MCP error -32000: Connection closed", "ECONNRESET", "socket hang up", "request timed out"):
        assert core.classify("exa", None, code) == core.UNAVAILABLE, code
    assert core.classify("exa", 401, "401") == "bad_key"


@check("keys.usage-rows", "moved")
def _():
    calls = []

    def fake_get(url, headers, timeout=15.0):
        calls.append((url, dict(headers)))
        return 200, b'{"account": {"plan_usage": 12, "plan_limit": 1000}}'

    dotenv = {"ACCT1_TAVILY_API_KEY": "secretkeyvalue123456"}
    rows = core.usage_rows(dotenv, ["tavily"], get=fake_get, state_path=None)
    text = "\n".join(rows)
    assert "used=12 limit=1000 reset=n/a" in text and "ACCT1" in text
    assert "secretkeyvalue123456" not in text
    assert calls and all("secretkeyvalue123456" not in url for url, _headers in calls)


@check("keys.run-loader", "moved")
def _():
    seen = []

    def fake_run(command, env=None, check=False):
        seen.append((command, env))
        return SimpleNamespace(returncode=7)

    real = core.get_active_value
    with tempfile.TemporaryDirectory() as tmp:
        try:
            for value, word in (("tvfakevalue123456", "set"), (None, "unset")):
                core.get_active_value = lambda name, store=None, value=value: value
                code, out, err = cli(["--service", "tavily", "--env-path", "absent", "--state-root", tmp, "--run", "tvly", "--json"], run=fake_run)
                assert code == 7 and out == "", (code, out)
                assert err.splitlines() == [f"TAVILY_API_KEY: {word}"], err
                command, child_env = seen[-1]
                assert command == ["tvly", "--json"], command
                assert (child_env["TAVILY_API_KEY"] == value) if value else child_env is None
            command = ["tvly", "extract", "--", "-x", "--service", "exa", "--run"]
            code, _out, _err = cli(["--service", "tavily", "--state-root", tmp, "--run", *command], run=fake_run)
            assert code == 7 and seen[-1][0] == command, (code, seen[-1][0])
            calls = len(seen)
            for flags in (["--list"], ["--usage"], ["--fingerprints"], ["--set", "A1"], ["--next"], ["--dry-run"]):
                code, _out, err = cli(["--service", "tavily", *flags, "--env-path", "absent", "--run", "tvly"], run=fake_run)
                assert code == 2 and flags[0] in err and len(seen) == calls, (flags, code, err)
        finally:
            core.get_active_value = real
    assert "--run" in (SKILL / "references" / "rotation.md").read_text(encoding="utf-8")


@check("keys.run-resolves-path-only", "moved")
def _():
    name, suffix = "bea582probe", ".exe" if sys.platform == "win32" else ""
    seen = []
    real_path, real_run, real = os.environ["PATH"], core.subprocess.run, core.get_active_value
    with tempfile.TemporaryDirectory() as tmp:
        here, there = Path(tmp) / "here", Path(tmp) / "there"
        for folder in (here, there):
            folder.mkdir()
        for file in (here / f"{name}{suffix}", here / "onlyhere.exe", there / f"{name}{suffix}", there / "batch.cmd"):
            file.write_bytes(b"")
            file.chmod(0o755)
        try:
            core.subprocess.run = lambda command, **kwargs: seen.append(command)
            core.get_active_value = lambda name, store=None: None
            with contextlib.chdir(here):
                os.environ["PATH"] = os.pathsep.join([".", "", str(there)])
                core.run_on_path([name, "a&b"])
                assert Path(seen[-1][0]).parent == there and seen[-1][1:] == ["a&b"], seen
                for bad in ("onlyhere.exe", f".{os.sep}{name}{suffix}", str(here / f"{name}{suffix}")):
                    assert raises(FileNotFoundError, lambda bad=bad: core.run_on_path([bad])), bad
                if sys.platform == "win32":
                    assert raises(OSError, lambda: core.run_on_path(["batch", "a&b"]))
                assert len(seen) == 1, seen
            code, _out, err = cli(["--service", "tavily", "--state-root", tmp, "--run", "no-such-bea582-tool"])
            assert code == 1 and "no-such-bea582-tool" in err, (code, err)
        finally:
            os.environ["PATH"], core.subprocess.run, core.get_active_value = real_path, real_run, real


@check("keys.usage-formats", "moved")
def _():
    replies = {
        "api.tavily.com/usage": {"account": {"plan_usage": 12, "plan_limit": 1000}},
        "scrapegraphai.com/api/credits": {"remaining": 480, "used": 20},
        "zenrows.com/v1/subscriptions/self/details": {"usage_credits": 1649, "credit_limit": 5000, "period_ends_at": "2026-12-14T23:01:31Z"},
        "apify.com/v2/users/me/limits": {
            "data": {
                "monthlyUsageCycle": {"endAt": "2026-12-01T23:59:59.999Z"},
                "current": {"monthlyUsageUsd": 7.079914212226868e-07},
                "limits": {"maxMonthlyUsageUsd": 5},
            }
        },
    }

    def get(url, headers, timeout=15.0):
        for part, reply in replies.items():
            if part in url:
                return 200, json.dumps(reply).encode()
        return 403, b"forbidden"

    seen = []

    def run(command, env=None, **kwargs):
        seen.append((command, env["TINYFISH_API_KEY"]))
        return SimpleNamespace(returncode=0, stdout=b'{"available_balance": "3.50", "currency": "USD"}')

    def missing(command, **kwargs):
        raise FileNotFoundError(command[0])

    assert core.usage_fields("tavily", "k", get) == (12, 1000, None, "")
    assert core.usage_fields("scrapegraph", "k", get) == (20, 500, None, "480 credits left")
    assert core.usage_fields("zenrows", "k", get) == (1649, 5000, "2026-12-14T23:01:31Z", "")
    assert core.usage_fields("apify", "k", get) == ("$0.00", "$5.00", "2026-12-01T23:59:59.999Z", "")
    assert "token lacks" in core.usage_fields("brightdata", "k", get)[3]
    funded = core.usage_fields("brightdata", "k", lambda url, headers: (200, b'{"balance": 2, "credit": 0}'))
    assert funded == (None, None, None, "balance $2, credit $0"), funded
    assert core.usage_fields("tinyfish", "k", get, run) == (None, None, None, "wallet balance 3.50 USD")
    assert seen == [(["tinyfish", "wallet", "status"], "k")], seen
    assert core.usage_fields("tinyfish", "k", get, missing) == (None, None, None, "FileNotFoundError")
    rows = core.usage_rows({"ACCT1_EXA_API_KEY": "exfakevalue123456"}, sorted(core._services()), get=get)
    assert sorted(row.split()[0] for row in rows) == sorted([*core.USAGE_URLS, "tinyfish"]), rows
    assert all(row.endswith("used=n/a limit=n/a reset=n/a (pool empty)") for row in rows), rows


@check("keys.run-needs-one-service", "moved")
def _():
    seen = []
    real = core.get_active_value
    try:
        core.get_active_value = lambda name, store=None: None
        for service in ([], ["--service", "all"]):
            code, _out, err = cli([*service, "--run", "tvly"], run=lambda command, **kwargs: seen.append(command) or SimpleNamespace(returncode=0))
            assert code == 2 and "--run needs one --service" in err and not seen, (service, code, err, seen)
    finally:
        core.get_active_value = real


@check("keys.usage-error-note-hides-key", "moved")
def _():
    key = "fakekeyvalue123456"
    for service in core.USAGE_URLS:
        for status in (401, 403, 500):
            fields = core.usage_fields(service, key, lambda url, headers, status=status: (status, key.encode()))
            assert str(status) in fields[3] and key not in core.usage_cells(*fields), (service, status)


def _usage_get(left):
    def get(url, headers, timeout=15.0):
        value = next(k for k in left if k in json.dumps(headers))
        reply = {"remainingCredits": left[value], "planCredits": 1000, "billingPeriodEnd": "2099-01-01T00:00:00Z"}
        return 200, json.dumps({"data": reply}).encode()

    return get


@check("keys.usage-mark-spent", "moved")
def _():
    left = {"fcspentvalue000000": 0, "fcfreshvalue000000": 500}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "Firecrawl.env").write_text("SPENT=fcspentvalue000000\nFRESH=fcfreshvalue000000\n", encoding="utf-8")
        cli(["--service", "firecrawl", "--usage", "--mark", "--env-path", str(tmp), "--state-root", str(tmp)], get=_usage_get(left))
        state, now = core.KeyState(tmp / "keystate.json"), datetime.now(UTC)
        assert not state.is_available("firecrawl", core.fingerprint("fcspentvalue000000"), now), "spent key not marked"
        assert state.is_available("firecrawl", core.fingerprint("fcfreshvalue000000"), now), "fresh key marked"


@check("keys.usage-mark-zero-balance", "moved")
def _():
    bodies = {"bdemptyvalue000000": b'{"balance": 0, "credit": 0}', "bdfundedvalue000000": b'{"balance": 2, "credit": 0}'}

    def get(url, headers):
        return 200, bodies[headers["Authorization"].removeprefix("Bearer ")]

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "Brightdata.env").write_text("EMPTY=bdemptyvalue000000\nFUNDED=bdfundedvalue000000\n", encoding="utf-8")
        cli(["--service", "brightdata", "--usage", "--mark", "--env-path", str(tmp), "--state-root", str(tmp)], get=get)
        state, now = core.KeyState(tmp / "keystate.json"), datetime.now(UTC)
        assert not state.is_available("brightdata", core.fingerprint("bdemptyvalue000000"), now), "zero-balance key not marked"
        assert state.is_available("brightdata", core.fingerprint("bdfundedvalue000000"), now), "funded key marked"


@check("keys.usage-without-mark-writes-nothing", "moved")
def _():
    left = {"fcspentvalue000000": 0}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "Firecrawl.env").write_text("SPENT=fcspentvalue000000\n", encoding="utf-8")
        cli(["--service", "firecrawl", "--usage", "--env-path", str(tmp), "--state-root", str(tmp)], get=_usage_get(left))
        assert not (tmp / "keystate.json").exists(), "read-only --usage wrote keystate"


@check("keys.next-skips-marked", "moved")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "Firecrawl.env").write_text("ALPHA=fcalphavalue000000\nBETA=fcbetavalue0000000\nGAMMA=fcgammavalue000000\n", encoding="utf-8")
        core.KeyState(tmp / "keystate.json").mark_exhausted("firecrawl", core.fingerprint("fcbetavalue0000000"), reset="monthly")
        real = core.get_active_value
        core.get_active_value = lambda name, store=None: "fcalphavalue000000"
        try:
            _code, out, _err = cli(["--service", "firecrawl", "--next", "--dry-run", "--env-path", str(tmp), "--state-root", str(tmp)])
        finally:
            core.get_active_value = real
        assert "-> GAMMA(" in out, out


@check("keys.reset-uses-vendor-timestamp", "moved")
def _():
    start = datetime(2026, 12, 9, 7, 0, 0, tzinfo=UTC)
    assert core.reset_at(start, "2027-01-02T10:43:14.745Z") == datetime(2027, 1, 2, 10, 43, 14, 745000, tzinfo=UTC)


@check("keys.firecrawl", "moved")
def _():
    info = core.base_pools()["pools"]["firecrawl"]
    assert info["env"] == "FIRECRAWL_API_KEY" and "acct" in re.compile(info["pattern"]).groupindex
    assert core.USAGE_URLS["firecrawl"][0].endswith("credit-usage")

    def get(url, headers, timeout=15.0):
        assert "credit-usage" in url
        reply = {"remainingCredits": 940, "planCredits": 1000, "billingPeriodEnd": "2026-12-01T00:00:00Z"}
        return 200, json.dumps({"data": reply}).encode()

    fields = core.usage_fields("firecrawl", "fcsecretvalue123", get)
    assert fields == (60, 1000, "2026-12-01T00:00:00Z", "940 credits left"), fields
    assert "fcsecretvalue123" not in core.usage_cells(*fields)
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "Firecrawl.env").write_text("FIRECRAWL_API_KEY=fcsecretvalue123\n", encoding="utf-8")
        dotenv = core.get_dotenv_map(Path(tmp))
        pool = core.get_pool(dotenv, "firecrawl")
        assert pool and "fcsecretvalue123" in pool.values(), pool


@check("keys.firecrawl-errors", "moved")
def _():
    assert core.classify("firecrawl", status=402, code="402") == "out_of_credit"
    assert core.classify("firecrawl", status=401, code="401") == "bad_key"
    assert core.classify("firecrawl", status=429, code="429") == "rate_limit"


@check("keys.only-service-env-files", "moved")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "Tavily.env").write_text("A_TAVILY_API_KEY=secret123\n", encoding="utf-8")
        (tmp / "GitHub.env").write_text("GITHUB_TOKEN=other\n", encoding="utf-8")
        files = core.env_files(tmp)
        assert [f.name for f, _ in files] == ["Tavily.env"], files
        dotenv = core.get_dotenv_map(tmp)
        assert "GITHUB_TOKEN" not in dotenv
        assert core.get_pool(dotenv, "tavily")


# ---------------------------------------------------------------- new: data and documents (N1 to N3)


@check("rotate.pools-schema", "N1")
def _():
    base = core.base_pools()
    assert base["schema"] == 1 and base["services"] == sorted(base["pools"]) and len(base["services"]) == 8
    required = ("env", "pattern", "reset", "reset_source", "mcp", "tool_aliases", "section_aliases", "errors", "unverified", "usage", "verify")
    for name, pool in base["pools"].items():
        assert all(k in pool for k in required), (name, [k for k in required if k not in pool])
        assert "acct" in re.compile(pool["pattern"]).groupindex, name
        assert pool["mcp"]["kind"] == "env" and pool["mcp"]["env"] == pool["env"], name
        assert pool["reset"] in ("monthly", "unknown") or core._vendor_reset(pool["reset"]), name
        bad = pool["errors"]["bad_key"]
        assert set(bad) >= {"status", "text", "verified"} and isinstance(bad["verified"], bool), name
        assert set(pool["verify"]) <= {"usage", "probe"} and pool["tool_aliases"], name
    credit = core.credit_regex()
    assert credit.search("HTTP 402: insufficient credits") and not credit.search("ok, 402 rows")


@check("rotate.doc-tables-match-pools", "N2")
def _():
    text = (SKILL / "references" / "rotation.md").read_text(encoding="utf-8")
    assert TABLE_BEGIN in text and TABLE_END in text, "rotation.md lacks the table markers"
    block = text.split(TABLE_BEGIN, 1)[1].split(TABLE_END, 1)[0]
    found = parse_tables(block)
    want = [[list(header), *rows] for header, rows in render_tables()]
    want = [[[cell.replace("\\|", "|") for cell in row] for row in table] for table in want]
    assert found == want, "rotation.md tables differ from pools.json: regenerate them from render_markdown()"


@check("rotate.failures-md-consistent", "N3")
def _():
    text = (LADDER / "references" / "failures.md").read_text(encoding="utf-8").lower()
    assert "rotation/pools.json" in text, "failures.md does not point at pools.json"
    expected = (
        ("apify", "token-not-provided", "bad_key"),
        ("apify", "rate-limit-exceeded", "rate_limit"),
        ("apify", "not-enough-usage-to-run-paid-actor", "out_of_credit"),
        ("brightdata", "Bright Data didn't accept the credentials", "bad_key"),
        ("tavily", "failed to fetch url", "blocked"),
        ("exa", "source_not_available", "blocked"),
    )
    for pool, signature, cls in expected:
        assert signature.lower() in text, f"failures.md no longer lists {signature}"
        assert core.classify(pool, None, signature) == cls, (pool, signature)
    for pool, row in core.base_pools()["pools"].items():
        for phrase in row["errors"]["bad_key"]["text"]:
            for other, other_row in core.base_pools()["pools"].items():
                for cls in ("out_of_credit", "rate_limit", "blocked"):
                    assert phrase.lower() not in [str(x).lower() for x in other_row["errors"].get(cls, [])], (pool, phrase, other, cls)


def _classify_pool(pool):
    def run():
        fixture = core.load_fixtures()["pools"][pool]
        row = core.base_pools()["pools"][pool]
        assert fixture["source"] and fixture["verified"] is row["errors"]["bad_key"]["verified"], pool
        for case in fixture["classify"]:
            got = core.classify(pool, case["status"], case["code"])
            assert got == case["expect"], (pool, case, got)
        assert core.classify_text(pool, fixture["credit_text"], "mcp", True) == "credit", pool
        if "credit_captured" in fixture:  # a live vendor credit error, verbatim
            assert core.classify_text(pool, fixture["credit_captured"], "mcp", True) == "credit", (pool, "credit_captured")

    return run


for _letter, _pool in zip("abcdefgh", core.base_pools()["services"], strict=True):
    check(f"rotate.classify-{_pool}", f"N4{_letter}")(_classify_pool(_pool))


# ---------------------------------------------------------------- new: guards, stores, profile (N5 to N15)


@check("rotate.mcp-success-402-no-rotation", "N5")
def _():
    for pool in core.base_pools()["services"]:
        for text in ("ok, 402 rows returned", "Payment Required is the heading of the page you asked for", "HTTP 402: insufficient credits"):
            assert core.classify_text(pool, text, "mcp", flagged_error=False) == "unknown", (pool, text)
    assert core.classify_text("exa", "Payment Required", "mcp", flagged_error=True) == "credit"


@check("rotate.call-started-once", "N6")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = zz(tmp)
        with env(ROTATE_PROFILE=str(z.profile)):
            started = int(time.time() * 1000) - 5
            barrier, answers = threading.Barrier(4), []

            def caller():
                barrier.wait()
                answers.append(failure(z, call_started=started))

            threads = [threading.Thread(target=caller) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            reasons = sorted(a["reason"] for a in answers)
            assert reasons == ["already-rotated"] * 3 + ["rotated"], reasons
            assert gen_of(z) == 1 and active_of(z) == "B", (gen_of(z), active_of(z))


@check("rotate.if-generation-serializes", "N7")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = zz(tmp)
        with env(ROTATE_PROFILE=str(z.profile)):
            barrier, answers = threading.Barrier(4), []

            def caller():
                barrier.wait()
                answers.append(core.rotate_service("zzrot", 0, "credit"))

            threads = [threading.Thread(target=caller) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            assert sorted(a["reason"] for a in answers) == ["already-rotated"] * 3 + ["rotated"], answers
            assert gen_of(z) == 1
            code, out, _err = cli(["rotate", "--service", "zzrot", "--if-generation", "1"])
            answer = json.loads(out)
            assert code == 0 and answer["rotated"] and gen_of(z) == 2, (code, out)
            code, out, _err = cli(["rotate", "--service", "zzrot", "--if-generation", "1"])
            assert json.loads(out)["reason"] == "already-rotated" and gen_of(z) == 2


@check("rotate.unreadable-profile-exit-3", "N8")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        broken = tmp / "broken.json"
        broken.write_text("{not json", encoding="utf-8")
        state = tmp / "state"
        state.mkdir()
        for profile in (str(tmp / "missing.json"), str(broken), "[1]"):
            with env(ROTATE_PROFILE=profile):
                for argv in (["pools", "--json"], ["--fingerprints"], ["state", "--json", "--state-root", str(state)], ["classify", "--service", "exa", "--code", "401"], ["--service", "tavily", "--next", "--state-root", str(state)]):
                    code, out, err = cli(argv)
                    assert code == 3 and out == "", (profile, argv, code, out)
                    assert "unreadable" in err
        assert list(state.iterdir()) == [] and sorted(p.name for p in tmp.iterdir()) == ["broken.json", "state"]


class _Tripwire:
    def __init__(self):
        self.calls = []

    def __call__(self, *args, **kwargs):
        self.calls.append(args)
        raise AssertionError("a file-store profile touched the registry")


@check("rotate.file-store-no-registry-writes", "N9")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = zz(tmp)
        wire = _Tripwire()
        saved = core.set_user, core.broadcast_change, core.get_user, core.winreg
        core.set_user = core.broadcast_change = core.get_user = wire
        core.winreg = SimpleNamespace(CreateKey=wire, OpenKey=wire, SetValueEx=wire, QueryValueEx=wire)
        try:
            with env(ROTATE_PROFILE=str(z.profile), ZZROT_API_KEY=None):
                assert failure(z, call_started=int(time.time() * 1000) - 5)["rotated"]
                _code, out, _err = cli(["--service", "zzrot", "--set", "C"])
                assert "-> C(" in out and active_of(z) == "C", out
                assert "ZZROT_API_KEY" not in os.environ, "a file store must not set the process environment"
        finally:
            core.set_user, core.broadcast_change, core.get_user, core.winreg = saved
        assert not wire.calls, wire.calls


@check("rotate.winreg-none", "N10")
def _():
    saved = core.winreg, core.get_user, core.set_user, core.broadcast_change
    core.winreg = None
    core.get_user, core.set_user, core.broadcast_change = REAL_REGISTRY
    try:
        with env(ROTATE_N10_PROBE="from-process-env"):
            assert core.get_user("ROTATE_N10_PROBE") is None
            assert core.set_user("ROTATE_N10_PROBE", "x") is None and core.broadcast_change() is None
            assert core.get_active_value("ROTATE_N10_PROBE") == "from-process-env"
            assert core.get_active_value("ROTATE_N10_ABSENT") is None
    finally:
        core.winreg, core.get_user, core.set_user, core.broadcast_change = saved


@check("rotate.manual-records-rotated-at", "N11")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = zz(tmp)
        with env(ROTATE_PROFILE=str(z.profile)):
            cli(["--service", "zzrot", "--next", "--dry-run"])
            assert not z.state.exists(), "--dry-run wrote state"
            before = int(time.time() * 1000)
            cli(["--service", "zzrot", "--next"])
            first = core.KeyState(z.state).rotated_at_ms("zzrot")
            assert first >= before and active_of(z) == "B" and gen_of(z) == 0
            time.sleep(0.01)
            cli(["--service", "zzrot", "--set", "C"])
            assert core.KeyState(z.state).rotated_at_ms("zzrot") > first and active_of(z) == "C" and gen_of(z) == 0


@check("rotate.stale-child", "N12")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = zz(tmp)
        with env(ROTATE_PROFILE=str(z.profile)):
            core.register_child(z.state_root, "zzrot", "claude", z.fp["A"])
            assert core.rotate_service("zzrot", 0, "credit")["rotated"] and active_of(z) == "B" and gen_of(z) == 1
            answer = failure(z, call_started=int(time.time() * 1000) - 60_000)
            assert answer["reason"] == "stale-child" and not answer["rotated"], answer
            assert gen_of(z) == 1 and active_of(z) == "B", "a stale child must not move the active key on"
            core.register_child(z.state_root, "zzrot", "claude", z.fp["B"], pid=os.getpid())
            assert failure(z, call_started=int(time.time() * 1000) + 60_000)["reason"] == "rotated", "a child on the active key lets the rotation go ahead"


@check("rotate.child-registry", "N13")
def _():
    procs = []
    with tempfile.TemporaryDirectory() as tmp:
        z = zz(tmp)
        try:
            with env(ROTATE_PROFILE=str(z.profile)):
                live = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
                procs.append(live)
                path = core.register_child(z.state_root, "zzrot", "claude", z.fp["A"], pid=live.pid)
                assert [e["pid"] for e in core.live_children(z.state_root, "zzrot")] == [live.pid]
                assert live.poll() is None, "the liveness check must not kill the process it inspects"
                assert core.live_children(z.state_root, "zzrot", "opencode") == [] and len(core.live_children(z.state_root, "zzrot", "claude")) == 1
                assert live.poll() is None and path.exists()
                entry = json.loads(path.read_text(encoding="utf-8"))
                entry["created"] = (entry["created"] or 0) + 1
                path.write_text(json.dumps(entry), encoding="utf-8")
                assert core.live_children(z.state_root, "zzrot") == [] and not path.exists(), "a pid with another creation time is a reused pid"
                assert live.poll() is None
                dying = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
                procs.append(dying)
                gone = core.register_child(z.state_root, "zzrot", "claude", z.fp["A"], pid=dying.pid)
                dying.kill()
                dying.wait()
                assert core.live_children(z.state_root, "zzrot") == [] and not gone.exists(), "a dead pid is ignored and pruned"
                seen = []

                def fake_run(command, env=None, check=False):
                    folder = core.children_dir(z.state_root, "zzrot")
                    seen.extend(json.loads(p.read_text(encoding="utf-8")) for p in folder.glob("*.json"))
                    return SimpleNamespace(returncode=0)

                code, _out, _err = cli(["--service", "zzrot", "--client", "opencode", "--run", "probe"], run=fake_run)
                folder = core.children_dir(z.state_root, "zzrot")
                assert code == 0 and [e["client"] for e in seen] == ["opencode"] and seen[0]["started_fp"] == z.fp["A"], seen
                assert seen[0]["pid"] == os.getpid() and list(folder.glob("*.json")) == [], "a launch entry is removed on exit"

                def failing_run(command, env=None, check=False):
                    raise RuntimeError("probe-only launch died")

                code, _out, _err = cli(["--service", "zzrot", "--client", "opencode", "--run", "probe"], run=failing_run)
                assert code == 1 and list(folder.glob("*.json")) == [], "a probe launch that fails leaves no entry"
                assert core.rotate_service("zzrot", 0, "credit")["rotated"]
                core.register_child(z.state_root, "zzrot", "claude", z.fp["A"])
                answer = failure(z, route="bash", min_interval=0)
                assert answer["reason"] == "rotated", "an idle MCP child on the old key must not block a Bash failure"
        finally:
            for proc in procs:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()


@check("rotate.bash-credit-text-classifies", "N14")
def _():
    text = "Error: 402 Payment Required"
    assert core.classify_text("tavily", text, "bash", flagged_error=False) == "credit"
    assert core.classify_text("tavily", text, "mcp", flagged_error=False) == "unknown"
    assert core.classify_text("tavily", text, "mcp", flagged_error=True) == "credit"
    assert core.classify_text("tavily", "all good", "bash", flagged_error=False) == "unknown"


@check("rotate.isolated-launch", "N15")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = zz(tmp)
        planted = "zzplanted-secret-value-123456"
        profile = json.loads(z.profile.read_text(encoding="utf-8"))
        profile["extra_accounts"] = {"zzrot": {"PLANTED": planted}}
        z.profile.write_text(json.dumps(profile), encoding="utf-8")
        child_env = {**os.environ, "ROTATE_PROFILE": str(z.profile)}
        script = str(SKILL / "rotate.py")
        for argv in (["pools", "--json"], ["state", "--json", "--service", "zzrot"], ["--fingerprints", "--service", "zzrot"]):
            proc = subprocess.run([sys.executable, "-I", script, *argv], capture_output=True, text=True, cwd=tmp, env=child_env, check=False)
            assert proc.returncode == 0, (argv, proc.returncode, proc.stderr[-200:])
            assert planted not in proc.stdout and all(v not in proc.stdout for v in z.values.values()), argv
        listing = json.loads(subprocess.run([sys.executable, "-I", script, "pools", "--json"], capture_output=True, text=True, cwd=tmp, env=child_env, check=False).stdout)
        assert "zzrot" in listing["pools"] and "tavily" in listing["pools"]


# ---------------------------------------------------------------- new: bad-key verification (N16 to N26)


@check("rotate.bad-key-verification-matrix", "N16")
def _():
    def fresh(tmp, sub, **kw):
        z = zz(Path(tmp) / sub, **kw)
        return z

    with tempfile.TemporaryDirectory() as tmp:
        confirmed = fresh(tmp, "confirmed", verified=True)
        with env(ROTATE_PROFILE=str(confirmed.profile)):
            reads = Reads(usage_code=401)
            answer = failure(confirmed, cls="bad_key", **reads.kw)
            assert answer["reason"] == "rotated" and gen_of(confirmed) == 1 and reads.calls == ["usage"], (answer, reads.calls)
            entry = json.loads(confirmed.state.read_text(encoding="utf-8"))["keys"]["zzrot"][confirmed.fp["A"]]
            assert entry["reset"] == "unknown", "a bad key is marked with reset unknown"
            only = fresh(tmp, "only", verified=True)
        with env(ROTATE_PROFILE=str(only.profile)):
            reads = Reads(usage_code=401)
            assert failure(only, cls="bad_key", verify_only=True, **reads.kw) == {"verdict": "confirmed"}
            assert gen_of(only) == 0 and active_of(only) == "A" and not json.loads(only.state.read_text(encoding="utf-8"))["keys"], "--verify-only rotates and marks nothing"
        credit = fresh(tmp, "credit", verified=True, reset="monthly")
        with env(ROTATE_PROFILE=str(credit.profile)):
            reads = Reads(usage_code=401)
            assert failure(credit, cls="credit", **reads.kw)["reason"] == "rotated" and reads.calls == [], "credit does no verification read"
            assert json.loads(credit.state.read_text(encoding="utf-8"))["keys"]["zzrot"][credit.fp["A"]]["reset"] == "monthly"
        valid = fresh(tmp, "valid", verified=True)
        with env(ROTATE_PROFILE=str(valid.profile)):
            answer = failure(valid, cls="bad_key", **Reads(usage_code=200).kw)
            assert answer["reason"] == "key-valid" and gen_of(valid) == 0 and active_of(valid) == "A"
        no403 = fresh(tmp, "no403", verified=True)
        with env(ROTATE_PROFILE=str(no403.profile)):
            reads = Reads(usage_code=403, probe_code=200)
            assert failure(no403, cls="bad_key", **reads.kw)["reason"] == "key-valid" and reads.calls == ["usage", "probe"], "a 403 is inconclusive and moves to the probe"
        alone = fresh(tmp, "alone", verified=True, verify=("usage",))
        with env(ROTATE_PROFILE=str(alone.profile)):
            assert failure(alone, cls="bad_key", **Reads(usage_code=403).kw)["reason"] == "unverifiable" and gen_of(alone) == 0, "a 403 does not confirm by default"
        shape = fresh(tmp, "shape", verified=True, verify=("usage",), status=(401, 403), fixture="vendor-403")
        with env(ROTATE_PROFILE=str(shape.profile)):
            assert failure(shape, cls="bad_key", **Reads(usage_code=403).kw)["reason"] == "rotated", "a 403 confirms for a pool with a body-anchored fixture"
        fall = fresh(tmp, "fall", verified=True)
        with env(ROTATE_PROFILE=str(fall.profile)):
            reads = Reads(usage_code=403, probe_code=401)
            assert failure(fall, cls="bad_key", **reads.kw)["reason"] == "rotated" and reads.calls == ["usage", "probe"], "a permission 403 falls through to the probe"
        assert 403 not in core.base_pools()["pools"]["brightdata"]["errors"]["bad_key"]["status"] and core.base_pools()["pools"]["brightdata"]["verify"] == ["usage", "probe"]
        flaky = fresh(tmp, "flaky", verified=True)
        with env(ROTATE_PROFILE=str(flaky.profile)):
            for code in (None, 500, 503):
                other = fresh(tmp, f"flaky{code}", verified=True)
                with env(ROTATE_PROFILE=str(other.profile)):
                    answer = failure(other, cls="bad_key", **Reads(usage_code=code, probe_code=code).kw)
                    assert answer["reason"] == "unverifiable" and gen_of(other) == 0, code
        startup = fresh(tmp, "startup", verified=True)
        with env(ROTATE_PROFILE=str(startup.profile)):
            assert startup and core.classify_text("zzrot", "any vendor text at all", "mcp", True) == "unknown", "verified with empty text never rotates on tool-failure text"
            assert failure(startup, cls="bad_key", **Reads(usage_code=401).kw)["reason"] == "rotated", "verified with empty text rotates on the startup path"
        unverified = fresh(tmp, "unverified", verified=False)
        with env(ROTATE_PROFILE=str(unverified.profile)):
            reads = Reads(usage_code=401)
            answer = failure(unverified, cls="bad_key", **reads.kw)
            assert answer["reason"] == "unverifiable" and not reads.calls and gen_of(unverified) == 0, answer


@check("rotate.bad-key-text-mcp-only", "N17")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = zz(tmp, verified=True, text=("zz-key-rejected",))
        loose = zz(Path(tmp) / "loose", verified=False, text=("zz-key-rejected",))
        with env(ROTATE_PROFILE=str(z.profile)):
            assert core.classify_text("zzrot", "Tool said ZZ-KEY-REJECTED for you", "mcp", True) == "bad_key"
            assert core.classify_text("zzrot", "Tool said zz-key-rejected for you", "bash", False) == "unknown"
            assert core.classify_text("zzrot", "Error: 402 Payment Required zz-key-rejected", "bash", False) == "credit"
            assert core.classify_text("zzrot", "zz-key-rejected", "mcp", False) == "unknown"
            assert core.classify_text("zzrot", "HTTP 401 Unauthorized", "mcp", True) == "unknown"
        with env(ROTATE_PROFILE=str(loose.profile)):
            assert core.classify_text("zzrot", "zz-key-rejected", "mcp", True) == "unknown", "an unverified pool never classifies bad_key"


@check("rotate.extra-accounts-decoy", "N18")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        secrets_dir = tmp / "secrets"
        secrets_dir.mkdir()
        (secrets_dir / "Tavily.env").write_text("ONE_TAVILY_API_KEY=tvreal-one-0000000001\nTWO_TAVILY_API_KEY=tvreal-two-0000000002\n", encoding="utf-8")
        store = tmp / "active.json"
        store.write_text(json.dumps({"TAVILY_API_KEY": "tvreal-one-0000000001"}), encoding="utf-8")
        profile = tmp / "profile.json"
        profile.write_text(
            json.dumps(
                {
                    "pools": {"tavily": {"secrets_dir": str(secrets_dir), "state_root": str(tmp / "state"), "store": {"kind": "file", "path": str(store)}}},
                    "extra_accounts": {"tavily": {"DECOY": "tvdecoy-not-a-real-key-000"}},
                }
            ),
            encoding="utf-8",
        )
        digest = lambda: hashlib.sha256(b"".join(p.read_bytes() for p in sorted(secrets_dir.iterdir()))).hexdigest()  # noqa: E731
        before = digest()
        with env(ROTATE_PROFILE=str(profile)):
            _code, out, _err = cli(["--fingerprints", "--service", "tavily"])
            accounts = [line.split("\t")[2] for line in out.splitlines()]
            assert accounts == ["DECOY", "ONE", "TWO"], accounts
            cli(["--service", "tavily", "--set", "DECOY"])
            assert json.loads(store.read_text(encoding="utf-8"))["TAVILY_API_KEY"] == "tvdecoy-not-a-real-key-000"
            _code, out, _err = cli(["--fingerprints", "--service", "tavily"])
            assert [line.split("\t")[3] for line in out.splitlines()] == ["active", "-", "-"], out
            cli(["--service", "tavily", "--set", "ONE"])
            assert json.loads(store.read_text(encoding="utf-8"))["TAVILY_API_KEY"] == "tvreal-one-0000000001"
        assert digest() == before, "the secrets directory must not be written"


@check("rotate.backup-restore-pool", "N19")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = zz(tmp)
        with env(ROTATE_PROFILE=str(z.profile)):
            core.KeyState(z.state).mark_exhausted("other", "fpother000000", reset="monthly")
            core.KeyState(z.state).bump_generation("other")
            assert core.rotate_service("zzrot", 0, "credit")["rotated"]
            core.KeyState(z.state).store_verdict("zzrot", z.fp["B"], 1, "key-valid", 1)
            sections = lambda name: {s: json.dumps(core.KeyState(z.state).data[s].get(name), sort_keys=True) for s in core.SECTIONS}  # noqa: E731
            backup = Path(tmp) / "backup.json"
            code, _out, _err = cli(["state", "--backup-pool", str(backup), "--service", "zzrot", "--state-root", str(z.state_root)])
            text = backup.read_text(encoding="utf-8")
            assert code == 0 and not any(v in text for v in z.values.values()), "a backup holds no key value"
            want_zz, want_other = sections("zzrot"), sections("other")
            assert json.loads(text)["present"]["generation"] == 1
            assert core.rotate_service("zzrot", 1, "credit")["rotated"] and gen_of(z) == 2
            core.KeyState(z.state).bump_generation("other")
            other_after = sections("other")
            code, _out, _err = cli(["state", "--restore-pool", str(backup), "--service", "zzrot", "--state-root", str(z.state_root)])
            assert code == 0 and sections("zzrot") == want_zz and gen_of(z) == 1, "the pool section round-trips, generation included"
            assert sections("other") == other_after != want_other, "another pool's section is left byte-identical"


@check("rotate.negative-fixtures", "N20")
def _():
    calls = []
    real = core.handle_failure
    core.handle_failure = lambda *a, **k: calls.append(a) or {"rotated": False}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            armed = {n: {"errors": {"bad_key": {"verified": True}}} for n in core.base_pools()["services"]}
            profile = tmp / "profile.json"
            profile.write_text(json.dumps({"pool_overrides": armed}), encoding="utf-8")
            fixtures = core.load_fixtures()["pools"]
            for profile_env in (None, str(profile)):
                with env(ROTATE_PROFILE=profile_env):
                    for pool in core.base_pools()["services"]:
                        negatives = fixtures[pool]["negative"]
                        assert {n["label"] for n in negatives} == {"target-site 401", "target-site 403", "bare unauthorized"}, pool
                        for item in negatives:
                            cls = core.classify_text(pool, item["text"], "mcp", flagged_error=True)
                            assert cls == "unknown", (pool, item["label"], cls)
                            assert core.classify(pool, None, item["text"]) != "bad_key", (pool, item["label"])
            assert not calls, "a negative fixture reached handle-failure"
            state = tmp / "state"
            with env(ROTATE_PROFILE=str(profile)):
                for pool in core.base_pools()["services"]:
                    assert core.state_report(pool, env_path=tmp / "none", state_root=state)["generation"] == 0
            assert not state.exists(), "a negative fixture wrote state"
    finally:
        core.handle_failure = real


@check("rotate.pools-lint", "N21")
def _():
    assert core.lint_pools(core.base_pools()["pools"], core.load_fixtures()) == []
    good = {"errors": {"bad_key": {"status": [401], "text": ["vendor-anchored-phrase"], "verified": False}}, "verify": ["usage"], "usage": {"url": "u"}}

    def problems(**bad):
        pool = {**good, "errors": {"bad_key": {**good["errors"]["bad_key"], **bad}}}
        return core.lint_pools({"p": pool})

    assert problems() == []
    for phrase in ("40100000", "short", "unauthorized", "Unauthorized", "forbidden", "invalid", "denied", "401"):
        assert problems(text=[phrase]), phrase
    assert problems(status=[401, 403]) and not problems(status=[401, 403], fixture="shape")
    assert core.lint_pools({"p": {"errors": {"bad_key": {"status": [], "text": [], "verified": True}}, "verify": []}})
    assert core.lint_pools({"p": {"errors": {"bad_key": {"status": [], "text": [], "verified": True}}, "verify": ["probe"]}})
    for pool in core.base_pools()["pools"].values():
        bad = pool["errors"]["bad_key"]
        assert all(s == 401 or bad.get("fixture") for s in bad["status"]), "403 appears only with a fixture"


@check("rotate.credit-failure-from-old-key-server", "N25")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = zz(tmp)
        credits = {"left": 5}
        with env(ROTATE_PROFILE=str(z.profile)):
            get = lambda url, headers: (200, json.dumps({"balance": credits["left"]}).encode())  # noqa: E731
            assert failure(z)["rotated"] and active_of(z) == "B"
            started = int(time.time() * 1000) + 1
            answer = failure(z, call_started=started, headroom=True, get=get)
            assert answer["reason"] == "already-rotated" and not answer["rotated"] and active_of(z) == "B" and gen_of(z) == 1, "a failure from a server still on the old key must not spend the new one"
            credits["left"] = 0
            assert failure(z, call_started=started + 1, headroom=True, get=get)["rotated"] and active_of(z) == "C", "a really spent key still rotates"


@check("rotate.clear-mark", "N26")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = zz(tmp)
        with env(ROTATE_PROFILE=str(z.profile)):
            assert failure(z)["rotated"] and active_of(z) == "B"
            before = z.store.read_text(encoding="utf-8")
            assert not core.KeyState(z.state).is_available("zzrot", z.fp["A"])
            code, out, _err = cli(["--service", "zzrot", "--clear-mark", "A"])
            assert code == 0 and "cleared" in out and core.KeyState(z.state).is_available("zzrot", z.fp["A"]), out
            assert z.store.read_text(encoding="utf-8") == before and gen_of(z) == 1, "the active key and generation are untouched"
            assert cli(["--service", "zzrot", "--clear-mark", "NOPE"])[0] == 1


@check("rotate.captured-bad-key-phrases", "N24")
def _():
    generic = "<html><head><title>401 Unauthorized</title></head><body><h1>Unauthorized</h1><p>The server could not verify that you are authorized.</p></body></html>"
    fixtures = core.load_fixtures()["pools"]
    for pool, row in core.base_pools()["pools"].items():
        bad = row["errors"]["bad_key"]
        assert bad["verified"] == ("captured" in fixtures[pool]), pool
        if bad["verified"]:
            assert core.classify_text(pool, fixtures[pool]["captured"], "mcp", True) == "bad_key", pool
            assert core.classify_text(pool, generic, "mcp", True) == "unknown", pool


@check("usage.spent-dollars-and-balances", "N27")
def _():
    assert usage._spent("$5.07", "$5.00") and not usage._spent("$0.01", "$5.00"), "a dollar limit is a limit"
    assert usage._spent(1000, 1000) and not usage._spent(224, 1000) and not usage._spent(0, 0)
    assert usage._spent("n/a", "n/a", "balance $-0.01, credit $0") and usage._spent("n/a", "n/a", "balance $0, credit $0")
    assert not usage._spent("n/a", "n/a", "balance $2, credit $0") and not usage._spent(471, 500, "29 credits left")


@check("usage.cli-never-inherits-stdin", "N28")
def _():
    seen = {}
    real = usage.subprocess.run
    usage.subprocess.run = lambda argv, **kw: seen.update(kw) or subprocess.CompletedProcess(argv, 0, b"", b"")
    try:
        usage.run_on_path(["uv", "--version"], capture_output=True, timeout=5)
    finally:
        usage.subprocess.run = real
    assert seen.get("stdin") is subprocess.DEVNULL, "a vendor CLI must never inherit stdin: under --follow it is the MCP host pipe"


@check("rotate.leak-scan", "N22")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = zz(tmp, keys="AB")
        value = "zz/le+ak=va\\lue-1234567890"
        profile = json.loads(z.profile.read_text(encoding="utf-8"))
        profile["extra_accounts"] = {"zzrot": {"PLANT": value}}
        z.profile.write_text(json.dumps(profile), encoding="utf-8")
        tmp = Path(tmp)
        files = {
            "plain": value,
            "url": urllib.parse.quote(value, safe=""),
            "plus": urllib.parse.quote_plus(value),
            "json": json.dumps({"key": value}),
            "real": z.values["B"],
            "clean": "0b2c1c4e-91a7-4c1e-8f40-6d7a2b9e5f33 toolu_01ABCdefGHIjklMNOpqrSTUv msg_01XyZ0123456789abcdefghi",
        }
        for name, text in files.items():
            (tmp / f"{name}.txt").write_text(text, encoding="utf-8")
        with env(ROTATE_PROFILE=str(z.profile)):
            for name in files:
                code, out, err = cli(["leak-scan", str(tmp / f"{name}.txt")])
                want = 0 if name == "clean" else 1
                assert code == want and out.split("\t")[-1].strip() == ("no-hit" if want == 0 else "hit"), (name, code, out)
                assert value not in out + err and z.values["B"] not in out + err, "leak-scan echoed a match"
            code, out, _err = cli(["leak-scan", str(tmp / "clean.txt"), str(tmp / "plain.txt")])
            assert code == 1 and [line.split("\t")[1] for line in out.splitlines()] == ["no-hit", "hit"]


@check("rotate.evaluation-order-single-flight", "N24")
def _():
    assert core.VERIFY_WAIT == 20.0 and core.VERIFY_METHOD_TIMEOUT == 5.0 and core.VERIFY_CHAIN_BUDGET == 12.0
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        stale = zz(tmp / "stale", verified=True)
        with env(ROTATE_PROFILE=str(stale.profile)):
            core.register_child(stale.state_root, "zzrot", "claude", stale.fp["A"])
            assert core.rotate_service("zzrot", 0, "credit")["rotated"]
            reads = Reads(usage_code=200)
            assert failure(stale, cls="bad_key", **reads.kw)["reason"] == "stale-child" and not reads.calls, "stale-child answers before any vendor call"
            assert failure(stale, cls="bad_key", route="bash", call_started=1, **reads.kw)["reason"] == "already-rotated" and not reads.calls, "already-rotated answers before any vendor call"
        many = zz(tmp / "many", verified=True)
        with env(ROTATE_PROFILE=str(many.profile)):
            reads, barrier, answers = Reads(usage_code=401, delay=0.3), threading.Barrier(6), []
            started = int(time.time() * 1000) - 5

            def caller():
                barrier.wait()
                answers.append(failure(many, cls="bad_key", call_started=started, **reads.kw))

            threads = [threading.Thread(target=caller) for _ in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            assert reads.calls == ["usage"], reads.calls
            assert sorted(a["reason"] for a in answers) == ["already-rotated"] * 5 + ["rotated"] and gen_of(many) == 1
        cache = zz(tmp / "cache", verified=True)
        with env(ROTATE_PROFILE=str(cache.profile)):
            reads, t0 = Reads(usage_code=200), 1_000_000
            assert failure(cache, cls="bad_key", now_ms=t0, **reads.kw)["reason"] == "key-valid"
            assert failure(cache, cls="bad_key", now_ms=t0 + 1000, **reads.kw)["reason"] == "key-valid" and len(reads.calls) == 1, "the stored verdict is reused"
            assert failure(cache, cls="bad_key", now_ms=t0 + 600_000 - 1000, **reads.kw)["reason"] == "key-valid" and len(reads.calls) == 1
            assert failure(cache, cls="bad_key", now_ms=t0 + 601_000, **reads.kw)["reason"] == "key-valid" and len(reads.calls) == 2, "key-valid expires after 10 minutes"
            cache.store.write_text(json.dumps({"ZZROT_API_KEY": cache.values["B"]}), encoding="utf-8")
            failure(cache, cls="bad_key", now_ms=t0 + 602_000, **reads.kw)
            assert len(reads.calls) == 3, "a changed fingerprint is re-verified"
        flaky = zz(tmp / "flaky", verified=True, verify=("usage",))
        with env(ROTATE_PROFILE=str(flaky.profile)):
            reads, t0 = Reads(usage_code=None), 5_000_000
            assert failure(flaky, cls="bad_key", now_ms=t0, **reads.kw)["reason"] == "unverifiable" and len(reads.calls) == 1
            assert failure(flaky, cls="bad_key", now_ms=t0 + 30_000, **reads.kw)["reason"] == "unverifiable" and len(reads.calls) == 1
            assert failure(flaky, cls="bad_key", now_ms=t0 + 61_000, **reads.kw)["reason"] == "unverifiable" and len(reads.calls) == 2, "unverifiable is retried only after 60 s"
        waiter = zz(tmp / "waiter", verified=True)
        with env(ROTATE_PROFILE=str(waiter.profile)):
            saved, state = core.VERIFY_WAIT, core.KeyState(waiter.state)
            core.VERIFY_WAIT = 0.4
            try:
                with core.file_lock(state.lock_dir / "verify-zzrot.lock", timeout=1.0):
                    started = time.monotonic()
                    reads = Reads(usage_code=401)
                    answer = failure(waiter, cls="bad_key", **reads.kw)
                    assert answer["reason"] == "unverifiable" and not reads.calls and time.monotonic() - started < 5, answer
            finally:
                core.VERIFY_WAIT = saved
            assert gen_of(waiter) == 0


@check("rotate.verify-chains-declared", "N25")
def _():
    pools = core.base_pools()["pools"]
    for name, pool in pools.items():
        chain = pool["verify"]
        assert chain and set(chain) <= {"usage", "probe"}, name
        assert all(pool.get(method) for method in chain), (name, "a method in the chain has no declaration")
    assert pools["exa"]["verify"] == ["probe"] and pools["exa"]["usage"] is None
    for name in ("brightdata", "tinyfish", "tavily"):
        assert pools[name]["verify"] == ["usage", "probe"], name
    for name in ("apify", "firecrawl", "scrapegraph", "zenrows"):
        assert pools[name]["verify"] == ["usage"], name


@check("rotate.pool-overrides-arm-phrase", "N26")
def _():
    pools_json = core.POOLS_PATH.read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        secrets_dir = tmp / "secrets"
        secrets_dir.mkdir()
        (secrets_dir / "Exa.env").write_text("ONE_EXA_API_KEY=exreal-one-0000000001\nTWO_EXA_API_KEY=exreal-two-0000000002\n", encoding="utf-8")
        store = tmp / "active.json"
        store.write_text(json.dumps({"EXA_API_KEY": "exreal-one-0000000001"}), encoding="utf-8")

        def profile_with(override):
            path = tmp / f"p{rnd.token_hex(3)}.json"
            body = {"pools": {"exa": {"secrets_dir": str(secrets_dir), "state_root": str(tmp / "state"), "store": {"kind": "file", "path": str(store)}}}, "pool_overrides": {"exa": {"errors": {"bad_key": override}}}}
            path.write_text(json.dumps(body), encoding="utf-8")
            return path

        armed = profile_with({"text": ["exa-armed-phrase-one"], "verified": True})
        with env(ROTATE_PROFILE=None):
            assert core.classify_text("exa", "exa-armed-phrase-one", "mcp", True) == "unknown"
        with env(ROTATE_PROFILE=str(armed)):
            assert core.classify_text("exa", "the call said EXA-ARMED-PHRASE-ONE", "mcp", True) == "bad_key"
            _code, out, _err = cli(["classify", "--service", "exa", "--route", "mcp", "--text-stdin"], stdin="exa-armed-phrase-one")
            assert json.loads(out) == {"class": "bad_key"}
            _code, out, _err = cli(["pools", "--json"])
            listing = json.loads(out)["pools"]
            assert listing["exa"].get("armed-by-profile") is True and not any(row.get("armed-by-profile") for n, row in listing.items() if n != "exa")
            answer = core.handle_failure("exa", client="claude", route="mcp", cls="bad_key", headroom=False, probe_read=lambda p, k: 401)
            assert answer["reason"] == "rotated" and answer["to"] == "TWO", answer
        assert core.POOLS_PATH.read_bytes() == pools_json, "an override must not write pools.json"
        for override in ({"text": ["unauthorized"], "verified": True}, {"text": ["401401401"], "verified": True}, {"status": [401, 403], "verified": True}, {"text": ["short"], "verified": True}):
            with env(ROTATE_PROFILE=str(profile_with(override))):
                code, out, err = cli(["pools", "--json"])
                assert code == 3 and out == "" and "lint" in err, (override, code)
        unknown = tmp / "unknown.json"
        unknown.write_text(json.dumps({"pool_overrides": {"nosuchpool": {}}}), encoding="utf-8")
        with env(ROTATE_PROFILE=str(unknown)):
            assert cli(["pools", "--json"])[0] == 3


@check("rotate.install-doctor", "N23")
def _install_doctor():
    """`install` copies with a backup, `doctor` sees drift after a one-byte edit, `--dry-run` writes nothing, a missing rotate.py fails."""
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp) / "home"
        log = []
        run = lambda command, argv, **kw: core.install_command(command, argv, environ={}, here=SKILL, home=home, out=log.append, **kw)  # noqa: E731
        assert run("install", ["--hooks", "--ladder", "--plugin", "--gate", "--dry-run"]) == 0 and not home.exists(), "--dry-run wrote files"
        assert run("doctor", []) == 1, "doctor must flag the files that are not installed"
        hook = home / ".claude" / "hooks" / "key-rotate.mjs"
        hook.parent.mkdir(parents=True)
        hook.write_text("old hook\n", encoding="utf-8")
        assert run("install", ["--hooks", "--ladder", "--plugin", "--gate"]) == 0
        assert hook.with_name("key-rotate.mjs.bak").read_text(encoding="utf-8") == "old hook\n", "the old file was not saved"
        for kind, src, dst in core.client_pairs(SKILL, home, core.CLIENT_FILES, LADDER):
            assert dst.read_bytes() == src.read_bytes(), f"{kind} copy differs"
        assert not (home / ".config" / "opencode" / "plugins" / "mcp-key-rotate.js.bak").exists(), "a fresh install must not make a backup"
        assert run("doctor", []) == 0
        before = hook.stat().st_mtime_ns
        assert run("install", ["--hooks"]) == 0 and hook.stat().st_mtime_ns == before, "an unchanged file was rewritten"
        hook.write_bytes(hook.read_bytes() + b" ")
        assert run("doctor", []) == 1 and any("DRIFT" in line and "key-rotate.mjs" in line for line in log), "doctor missed a one-byte edit"
        bare = Path(tmp) / "bare"
        bare.mkdir()
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = core.install_command("install", ["--hooks"], environ={}, here=bare, home=bare, out=log.append)
        assert code != 0 and "rotate.py not found" in err.getvalue(), "install ran without a rotate.py"
        assert not (bare / ".claude").exists()


@check("rotate.install-ladder-source", "N23")
def _install_ladder_source():
    """`--ladder` copies ladder-gate from the web-mcp-routing skill found by name; with none found `install` fails clearly and `doctor` reports `missing-source`."""
    names = [name for name, _dest in core.CLIENT_FILES["ladder"]]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        skill = root / "skills" / "mcp-key-rotation"
        (skill / "hooks").mkdir(parents=True)
        (skill / "rotate.py").write_text("", encoding="utf-8")
        for _kind, src, _dst in core.client_pairs(SKILL, root / "unused", ["hooks"]):
            (skill / "hooks" / src.name).write_bytes(src.read_bytes())
        home = root / "home"
        log = []
        run = lambda command, argv: core.install_command(command, argv, environ={}, here=skill, home=home, out=log.append)  # noqa: E731
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run("install", ["--ladder"]) == 1, "install --ladder ran without the web-mcp-routing skill"
            assert core.LADDER_SKILL in err.getvalue() and "ladder-gate.mjs" in err.getvalue(), err.getvalue()
        assert not (home / ".claude").exists(), "a failed --ladder install wrote files"
        assert core.ladder_dir(skill, home) is None
        assert run("install", ["--hooks"]) == 0
        log.clear()
        assert run("doctor", []) == 1
        missing = [line for line in log if line.split("\t")[0] == "ladder"]
        assert len(missing) == len(names) and all(line.endswith("missing-source") for line in missing), log
        sibling = skill.parent / core.LADDER_SKILL
        (sibling / "hooks").mkdir(parents=True)
        for name in names:
            (sibling / "hooks" / name).write_text(f"sibling {name}\n", encoding="utf-8")
        assert core.ladder_dir(skill, home) == sibling
        assert run("install", ["--ladder"]) == 0
        for name in names:
            assert (home / ".claude" / "hooks" / name).read_text(encoding="utf-8") == f"sibling {name}\n"
        agents = home / ".agents" / "skills" / core.LADDER_SKILL
        (agents / "hooks").mkdir(parents=True)
        for name in names:
            (agents / "hooks" / name).write_text(f"agents {name}\n", encoding="utf-8")
        assert core.ladder_dir(skill, home) == agents, "~/.agents/skills must win over the sibling"
        claude = home / ".claude" / "skills" / core.LADDER_SKILL
        (claude / "hooks").mkdir(parents=True)
        for name in names:
            (claude / "hooks" / name).write_text(f"claude {name}\n", encoding="utf-8")
        assert core.ladder_dir(skill, home) == claude, "~/.claude/skills must win first"
        log.clear()
        assert run("doctor", []) == 1 and any("DRIFT" in line and "ladder-gate.mjs" in line for line in log), log


from rotation import selfcheck_follow  # noqa: E402,F401 - registers the F1 to F19 `--follow` checks
from rotation import selfcheck_live  # noqa: E402,F401 - registers the live harness's offline checks

# ---------------------------------------------------------------- runner


@contextlib.contextmanager
def isolated():
    """No check may read or write the real registry or pick up a real key from the environment."""
    wire = _Tripwire()
    saved = (core.set_user, core.broadcast_change, core.get_user)
    names = [info["env"] for info in core.base_pools()["pools"].values()]
    roots = (core.DEFAULT_STATE_ROOT, core.DEFAULT_SECRETS)
    core.set_user = core.broadcast_change = wire
    core.get_user = lambda name: None
    with tempfile.TemporaryDirectory() as sandbox:
        core.DEFAULT_STATE_ROOT, core.DEFAULT_SECRETS = Path(sandbox) / "state", Path(sandbox) / "secrets"
        try:
            with env(ROTATE_PROFILE=None, **dict.fromkeys(names)):
                yield
            assert not core.DEFAULT_STATE_ROOT.exists(), "a check wrote the default state root"
        finally:
            core.set_user, core.broadcast_change, core.get_user = saved
            core.DEFAULT_STATE_ROOT, core.DEFAULT_SECRETS = roots


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--list", action="store_true", help="print every check name")
    ap.add_argument("-k", metavar="SUBSTR", help="run checks whose name contains SUBSTR (the full suite is the bar)")
    args = ap.parse_args(argv)
    if args.list:
        for name, source, _fn in CHECKS:
            print(f"{name} [{source}]")
        return 0
    selected = [c for c in CHECKS if not args.k or args.k in c[0]]
    if not selected:
        print(f"selfcheck: no check matches {args.k!r}", file=sys.stderr)
        return 2
    failed = 0
    started = time.perf_counter()
    with isolated():
        for name, _source, fn in selected:
            try:
                fn()
            except Exception as exc:  # noqa: BLE001 - a failed check is reported, not raised
                failed += 1
                print(f"FAIL {name}: {' '.join(str(exc).split())[:300]}")
            else:
                print(f"PASS {name}")
    print(f"\n{len(selected) - failed}/{len(selected)} checks passed in {time.perf_counter() - started:.2f}s")
    return 1 if failed else 0
