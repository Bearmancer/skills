"""Key rotation core: pools, secrets, the active-key store, keystate, classification,
`handle-failure`, the child registry and the `rotate.py` command line.

Rotation is the only reader of the secrets files. Nothing here prints a key: output carries
account names and 12-hex fingerprints only.
"""

import argparse
import contextlib
import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

from rotation import usage
from rotation.usage import default_get, http_request, run_on_path, usage_cells, usage_fields, usage_rows

try:
    import winreg
except ImportError:
    winreg = None

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

ROOT = Path(__file__).resolve().parent
POOLS_PATH = ROOT / "pools.json"
FIXTURES_PATH = ROOT / "fixtures" / "errors.json"
DEFAULT_STATE_ROOT = Path.home() / ".rigor"
DEFAULT_SECRETS = Path.home() / ".secrets"
UNKNOWN_WINDOW = timedelta(hours=24)
ERROR_CLASSES = ("bad_key", "out_of_credit", "blocked", "rate_limit")
UNAVAILABLE = "unavailable"
UNAVAILABLE_MARKERS = ("not available in session", "connection closed", "transport closed", "socket hang up", "econnreset", "econnrefused", "timed out")
CLIENTS = ("claude", "opencode", "cli")
SECTIONS = ("keys", "generation", "unknown", "rotated_at_ms", "verify", "startup_verify_at_ms")
KEY_VALID_TTL_MS = 600_000
UNVERIFIABLE_TTL_MS = 60_000
VERIFY_METHOD_TIMEOUT = 5.0
VERIFY_CHAIN_BUDGET = 12.0
VERIFY_WAIT = 20.0
DEFAULT_MIN_INTERVAL = 10.0
RECENT_ROTATION_MS = 60_000  # a credit failure this soon after a rotation may come from a server still on the old key
DENYLIST = ("401", "403", "unauthorized", "forbidden", "invalid", "denied")
MIN_PHRASE = 8
PROFILE_POOL_FIELDS = ("env", "pattern", "secrets_dir", "state_root", "store", "reset", "usage", "verify", "probe", "tool_aliases", "section_aliases", "mcp", "unverified")


class ProfileError(Exception):
    pass


class PoolExhausted(RuntimeError):
    pass


# ---------------------------------------------------------------- registry store (HKCU) and active value


def get_user(name):
    if winreg is None:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, _ = winreg.QueryValueEx(key, name)
            return str(value)
    except OSError:
        return None


def set_user(name, value):
    if winreg is None:
        return
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
        winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)


def broadcast_change():
    if winreg is None:
        return
    try:
        result = ctypes.c_ulong()
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, "Environment", 2, 1000, ctypes.byref(result))
    except (AttributeError, OSError) as exc:
        print(f"warning: WM_SETTINGCHANGE broadcast failed: {exc}", file=sys.stderr)


def _read_store(store):
    try:
        data = json.loads(Path(store["path"]).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def get_active_value(name, store=None):
    """HKCU, then the process environment; a file store (profile only) never falls back to either."""
    if store:
        return _read_store(store).get(name)
    return get_user(name) or os.environ.get(name)


def set_active(info, value):
    store = info.get("store")
    if store:
        data = _read_store(store)
        data[info["env"]] = value
        path = Path(store["path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        _replace(tmp, path)
        return
    set_user(info["env"], value)
    os.environ[info["env"]] = value
    broadcast_change()


def fingerprint(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


# ---------------------------------------------------------------- time, locks, atomic replace


def _parse(ts):
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def _stamp(dt):
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _vendor_reset(reset):
    try:
        return datetime.fromisoformat(reset.replace("Z", "+00:00")).astimezone(UTC)
    except (AttributeError, ValueError):
        return None


def reset_at(exhausted_at, reset):
    if reset == "monthly":
        year, month = (exhausted_at.year + 1, 1) if exhausted_at.month == 12 else (exhausted_at.year, exhausted_at.month + 1)
        return exhausted_at.replace(year=year, month=month, day=1, hour=0, minute=0, second=0, microsecond=0)
    return _vendor_reset(reset) or exhausted_at + UNKNOWN_WINDOW


def _now_ms():
    return int(time.time() * 1000)


class LockTimeout(TimeoutError):
    pass


def _try_lock(fh):
    if sys.platform == "win32":
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(fh):
    if sys.platform == "win32":
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


@contextlib.contextmanager
def file_lock(path, timeout=60.0, poll=0.05):
    path.parent.mkdir(parents=True, exist_ok=True)
    fh = path.open("a+b", buffering=0)
    try:
        deadline = time.monotonic() + timeout
        while True:
            try:
                _try_lock(fh)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise LockTimeout(f"lock {path.name} busy") from None
                time.sleep(poll)
        try:
            yield
        finally:
            _unlock(fh)
    finally:
        fh.close()


def _replace(src, dst, attempts=5):
    for i in range(attempts):
        try:
            src.replace(dst)
            return
        except PermissionError:
            if i == attempts - 1:
                raise
            time.sleep(0.02 * (i + 1))


# ---------------------------------------------------------------- keystate


class KeyState:
    def __init__(self, path):
        self.path = path
        self.lock_dir = path.parent / f"{path.stem}.locks"
        self.refresh()

    def _read(self):
        data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        for section in SECTIONS:
            data.setdefault(section, {})
        return data

    def _mutate(self, fn):
        with file_lock(self.lock_dir / "state.lock", timeout=10.0):
            self.data = self._read()
            result = fn(self.data)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=1, sort_keys=True), encoding="utf-8")
            _replace(tmp, self.path)
            return result

    def refresh(self):
        with file_lock(self.lock_dir / "state.lock", timeout=10.0):
            self.data = self._read()

    def mark_exhausted(self, pool, fp, now=None, reset="unknown"):
        stamp = _stamp(now or datetime.now(UTC))

        def mark(d):
            d["keys"].setdefault(pool, {})[fp] = {"exhausted_at": stamp, "reset": reset}

        self._mutate(mark)

    def clear_exhausted(self, pool, fp):
        self._mutate(lambda d: d["keys"].get(pool, {}).pop(fp, None))

    def is_available(self, pool, fp, now=None):
        entry = self.data["keys"].get(pool, {}).get(fp)
        if entry is None or "exhausted_at" not in entry:
            return True
        now = now or datetime.now(UTC)
        return now >= reset_at(_parse(entry["exhausted_at"]), entry.get("reset", "unknown"))

    def available(self, pool, fps, now=None):
        return [fp for fp in fps if self.is_available(pool, fp, now)]

    def pool_exhausted(self, pool, fps, now=None):
        return bool(fps) and not self.available(pool, fps, now)

    def generation(self, pool):
        return int(self.data["generation"].get(pool, 0))

    def rotated_at_ms(self, pool):
        return int(self.data["rotated_at_ms"].get(pool, 0))

    def bump_generation(self, pool, rotated_at_ms=None):
        stamp = _now_ms() if rotated_at_ms is None else rotated_at_ms

        def bump(d):
            d["generation"][pool] = int(d["generation"].get(pool, 0)) + 1
            d["unknown"].pop(pool, None)
            d["rotated_at_ms"][pool] = stamp

        self._mutate(bump)

    def record_rotated(self, pool, rotated_at_ms=None):
        stamp = _now_ms() if rotated_at_ms is None else rotated_at_ms
        self._mutate(lambda d: d["rotated_at_ms"].__setitem__(pool, stamp))

    def note_unknown_failure(self, pool, signature, url, threshold=2):
        ufp = fingerprint(url)

        def note(d):
            per_pool = d["unknown"].setdefault(pool, {})
            urls = per_pool.setdefault(signature, [])
            if ufp not in urls:
                urls.append(ufp)
            if len(urls) >= threshold:
                per_pool.pop(signature, None)
                return True
            return False

        return bool(self._mutate(note))

    def verify_entry(self, pool):
        return self.data["verify"].get(pool)

    def store_verdict(self, pool, fp, generation, verdict, at_ms):
        self._mutate(lambda d: d["verify"].__setitem__(pool, {"fp": fp, "generation": generation, "verdict": verdict, "at_ms": at_ms}))

    def backup_pool(self, pool):
        self.refresh()
        return {"schema": 1, "service": pool, "present": {s: self.data[s][pool] for s in SECTIONS if pool in self.data[s]}}

    def restore_pool(self, pool, backup):
        if backup.get("service") != pool:
            raise ValueError(f"backup is for {backup.get('service')}, not {pool}")
        present = backup.get("present", {})

        def restore(d):
            for section in SECTIONS:
                if section in present:
                    d[section][pool] = present[section]
                else:
                    d[section].pop(pool, None)

        with rotation_lock(self.lock_dir, pool):
            self._mutate(restore)


@contextlib.contextmanager
def rotation_lock(lock_dir, pool, timeout=60.0, poll=0.05):
    with file_lock(lock_dir / f"rotate-{pool}.lock", timeout=timeout, poll=poll):
        yield


def rotate_once(state_path, pool, seen_generation, rotate, timeout=60.0):
    lock_dir = KeyState(state_path).lock_dir
    with rotation_lock(lock_dir, pool, timeout=timeout):
        state = KeyState(state_path)
        if state.generation(pool) != seen_generation:
            return False
        rotate(state)
        state.bump_generation(pool)
        return True


# ---------------------------------------------------------------- pools: pools.json merged with the test profile


_CACHE = {}


def _profile_key():
    raw = os.environ.get("ROTATE_PROFILE")
    if not raw:
        return None
    if raw.lstrip().startswith("{"):
        return (raw, None)
    try:
        stat = Path(raw).stat()
    except OSError:
        return (raw, None)
    return (raw, (stat.st_mtime_ns, stat.st_size))


def load_profile():
    raw = os.environ.get("ROTATE_PROFILE")
    if not raw:
        return None
    try:
        text = raw if raw.lstrip().startswith("{") else Path(raw).read_text(encoding="utf-8")
        profile = json.loads(text)
        if not isinstance(profile, dict):
            raise ValueError("profile must be an object")
    except (OSError, ValueError) as exc:
        raise ProfileError(f"ROTATE_PROFILE is unreadable ({type(exc).__name__}); nothing was touched") from None
    return profile


def base_pools():
    return json.loads(POOLS_PATH.read_text(encoding="utf-8"))


def load_fixtures():
    return json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))


def lint_pools(pools, fixtures=None):
    """The N21 lint: every bad_key phrase is vendor-anchored, 403 needs a fixture, verified needs a verify method."""
    problems = []
    for name, pool in pools.items():
        bad = (pool.get("errors") or {}).get("bad_key") or {}
        for phrase in bad.get("text", []):
            text = str(phrase)
            if text.isdigit() or len(text) < MIN_PHRASE or text.lower() in DENYLIST:
                problems.append(f"{name}: bad_key text {text!r} is not vendor-anchored")
        statuses = [str(s) for s in bad.get("status", [])]
        for phrase in bad.get("text", []):
            if str(phrase) in statuses:
                problems.append(f"{name}: bad_key text {phrase!r} equals a numeric status")
        if "403" in statuses and not bad.get("fixture"):
            problems.append(f"{name}: bad_key status 403 needs a fixture reference")
        if bad.get("fixture") and fixtures is not None and bad["fixture"] not in fixtures.get("bad_key_bodies", {}):
            problems.append(f"{name}: bad_key fixture {bad['fixture']!r} is not recorded")
        if bad.get("verified"):
            chain = pool.get("verify") or []
            if not chain or not all(m in ("usage", "probe") and pool.get(m if m == "probe" else "usage") for m in chain):
                problems.append(f"{name}: verified pool has no definitive verify method")
    return problems


def _normalise(name, pool):
    pool = dict(pool)
    pool.setdefault("reset", "unknown")
    pool.setdefault("reset_source", "profile")
    pool.setdefault("section_aliases", [])
    pool.setdefault("tool_aliases", [name])
    pool.setdefault("unverified", [])
    pool.setdefault("usage", None)
    pool.setdefault("verify", [])
    pool.setdefault("mcp", {"kind": "env", "env": pool.get("env")})
    pool.setdefault("store", None)
    pool.setdefault("secrets_dir", None)
    pool.setdefault("state_root", None)
    errors = {k: (list(v) if isinstance(v, list) else dict(v)) for k, v in (pool.get("errors") or {}).items()}
    errors["bad_key"] = {"status": [], "text": [], "verified": False, **errors.get("bad_key", {})}
    pool["errors"] = errors
    pool["name"] = name
    return pool


def _build_services():
    base = base_pools()
    pools = {name: _normalise(name, pool) for name, pool in base["pools"].items()}
    profile = load_profile()
    if profile:
        for name, override in (profile.get("pools") or {}).items():
            merged = {**pools.get(name, {}), **override}
            errors = {**pools.get(name, {}).get("errors", {}), **(override.get("errors") or {})}
            merged["errors"] = errors
            for field in ("env", "pattern"):
                if field not in merged:
                    raise ProfileError(f"profile pool {name} needs {field}")
            pools[name] = _normalise(name, merged)
        for name, extra in (profile.get("extra_accounts") or {}).items():
            if name not in pools:
                raise ProfileError(f"extra_accounts names unknown pool {name}")
            pools[name]["extra_accounts"] = dict(extra)
        armed = []
        for name, override in (profile.get("pool_overrides") or {}).items():
            if name not in pools:
                raise ProfileError(f"pool_overrides names unknown pool {name}")
            bad = ((override.get("errors") or {}).get("bad_key")) or {}
            pools[name]["errors"]["bad_key"] = {**pools[name]["errors"]["bad_key"], **bad}
            pools[name]["armed-by-profile"] = True
            armed.append(name)
        problems = lint_pools({n: pools[n] for n in armed}, load_fixtures())
        if problems:
            raise ProfileError("pool_overrides fail the lint: " + "; ".join(problems))
    return pools, base


def _services():
    key = _profile_key()
    if key not in _CACHE:
        _CACHE.clear()
        try:
            _CACHE[key] = _build_services()
        except ProfileError:
            raise
    return _CACHE[key][0]


def credit_regex():
    spec = base_pools()["credit_signal"]
    return re.compile(spec["pattern"], re.IGNORECASE if "i" in spec.get("flags", "") else 0)


USAGE_URLS = {name: (p["usage"]["url"], p["usage"]["header"], p["usage"]["prefix"]) for name, p in base_pools()["pools"].items() if p["usage"] and "url" in p["usage"]}


def state_file(root=None):
    return Path(root).expanduser() / "keystate.json" if root else DEFAULT_STATE_ROOT / "keystate.json"


def state_root_for(info, state_root=None):
    if state_root:
        return Path(state_root).expanduser()
    if info.get("state_root"):
        return Path(info["state_root"]).expanduser()
    return DEFAULT_STATE_ROOT


def state_path_for(info, state_root=None):
    return state_root_for(info, state_root) / "keystate.json"


# ---------------------------------------------------------------- secrets


class DotEnv(dict):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.sections = {}


def _parse_assignment(line):
    line = line.removeprefix("export ")
    idx = line.find("=")
    if idx < 1:
        return None
    name = line[:idx].strip()
    val = line[idx + 1 :].strip()
    if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
        val = val[1:-1].strip()
    return (name, val) if name else None


def _section_service(title):
    key = re.sub(r"[^a-z0-9]", "", title.lower())
    services = _services()
    for name, info in services.items():
        if key == name or key in info["section_aliases"]:
            return name
    return None


def env_files(path):
    if path.is_file():
        return [(path, None)]
    for root in [path, path.parent]:
        if not root.is_dir():
            continue
        found = sorted(file for file in root.glob("*.env") if _section_service(file.stem) is not None)
        if found:
            return [(file, _section_service(file.stem)) for file in found]
    raise FileNotFoundError(f"env file not found: {path}")


def get_dotenv_map(path):
    env_map = DotEnv()
    for source, default_section in env_files(path):
        section = default_section
        lines = source.read_text(encoding="utf-8").splitlines()
        skipped = 0
        for line in lines:
            line = line.strip()
            if not line:
                continue
            if line[0] in "#;":
                heading = re.match(r"^(#+)\s*(.*)$", line)
                if heading and "=" not in heading.group(2):
                    if len(heading.group(1)) == 1:
                        section = None
                    elif len(heading.group(1)) == 2:
                        section = _section_service(heading.group(2))
                continue
            parsed = _parse_assignment(line)
            if not parsed:
                skipped += 1
                continue
            name, val = parsed
            env_map[name] = val
            if section:
                env_map.sections.setdefault(section, {})[name] = val
        if skipped:
            print(f"warning: {source}: {skipped} line(s) are not NAME=value assignments and were skipped", file=sys.stderr)
    return env_map


def get_pool(dotenv, svc):
    info = _services()[svc]
    pattern = re.compile(info["pattern"], re.IGNORECASE)
    pool = {}
    for k, v in dotenv.items():
        m = pattern.match(k)
        if m:
            acct = m.group("acct")
            if acct and v:
                pool[acct] = v
    for k, v in getattr(dotenv, "sections", {}).get(svc, {}).items():
        m = pattern.match(k)
        acct = m.group("acct") if m else k
        if acct and v:
            pool[acct] = v
    pool.update(info.get("extra_accounts") or {})
    return pool


def get_active_account(pool, active):
    return next((k for k, v in pool.items() if v == active), None) if active else None


def pool_accounts(svc, env_path=None, cache=None):
    """{account: value} for one pool from its secrets directory; an absent directory is an empty pool."""
    info = _services()[svc]
    path = Path(info["secrets_dir"] or env_path or DEFAULT_SECRETS).expanduser()
    try:
        if cache is not None and path in cache:
            dotenv = cache[path]
        else:
            dotenv = get_dotenv_map(path)
            if cache is not None:
                cache[path] = dotenv
    except FileNotFoundError:
        dotenv = DotEnv()
    return get_pool(dotenv, svc)


def show_pool_state(dotenv, svc):
    info = _services()[svc]
    pool = get_pool(dotenv, svc)
    active = get_active_value(info["env"], info.get("store"))
    active_acct = get_active_account(pool, active)
    parts = [f"{n}({fingerprint(pool[n])}{'*' if n == active_acct else ''})" for n in sorted(pool)]
    state = "active=" + (active_acct or ("NOT-IN-POOL" if active else "UNSET"))
    return f"{svc:<11} {state:<22} pool: {' '.join(parts)}"


def fingerprint_rows(dotenv, pools):
    rows = []
    for svc in pools:
        info = _services()[svc]
        pool = get_pool(dotenv, svc)
        active = get_active_account(pool, get_active_value(info["env"], info.get("store")))
        rows += ["\t".join([svc, fingerprint(pool[n]), n, "active" if n == active else "-"]) for n in sorted(pool)]
    return rows


def _dotenv_for(svc, env_path, cache):
    info = _services()[svc]
    path = Path(info["secrets_dir"] or env_path or DEFAULT_SECRETS).expanduser()
    if path not in cache:
        cache[path] = get_dotenv_map(path)
    return cache[path]


# ---------------------------------------------------------------- classification


def classify(service, status=None, code=None):
    info = _services().get(service)
    if info is None:
        raise ValueError(f"unknown service {service}")
    needles = {str(x).lower() for x in (status, code) if x not in (None, "", "-")}
    if any(marker in needle for marker in UNAVAILABLE_MARKERS for needle in needles):
        return UNAVAILABLE
    for cls in ERROR_CLASSES:
        if cls in info["unverified"]:
            continue
        entry = info["errors"].get(cls) or []
        if isinstance(entry, dict):
            exact = [str(p).lower() for p in entry.get("status", [])]
            if any(p == n for p in exact for n in needles) or any(str(p).lower() in n for p in entry.get("text", []) for n in needles):
                return cls
            continue
        for pattern in entry:
            p = str(pattern).lower()
            if any(p == n or p in n for n in needles):
                return cls
    return "unknown"


def classify_text(service, text, route="mcp", flagged_error=True):
    """The hook and plugin text classifier: `credit` or `bad_key`, else `unknown`.

    Bash looks for credit text even at exit 0. MCP looks only when the caller flagged an error, and only a
    verified pool's vendor-anchored phrase ever gives `bad_key`.
    """
    info = _services()[service]
    if route == "mcp" and not flagged_error:
        return "unknown"
    if credit_regex().search(text):
        return "credit"
    bad = info["errors"]["bad_key"]
    if route == "mcp" and bad.get("verified") and any(str(p).lower() in text.lower() for p in bad.get("text", [])):
        return "bad_key"
    return "unknown"


# ---------------------------------------------------------------- child registry


def process_created(pid):
    """Creation time of a LIVE process, 0 when it is alive but the platform gives no time, None when gone.

    `os.kill(pid, 0)` is forbidden on Windows (it calls TerminateProcess), so liveness there is
    OpenProcess, GetExitCodeProcess and GetProcessTimes.
    """
    if sys.platform == "win32":
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = ctypes.c_void_p
        k32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        k32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        k32.GetProcessTimes.argtypes = [ctypes.c_void_p, *[ctypes.POINTER(ctypes.c_ulonglong)] * 4]
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = k32.OpenProcess(0x1000, 0, int(pid))
        if not handle:
            return None
        try:
            code = ctypes.c_ulong()
            if not k32.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != 259:
                return None
            created, exited, kernel, user = (ctypes.c_ulonglong() for _ in range(4))
            if not k32.GetProcessTimes(handle, *map(ctypes.byref, (created, exited, kernel, user))):
                return None
            return created.value
        finally:
            k32.CloseHandle(handle)
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return None
    except PermissionError:
        pass
    try:
        rest = Path(f"/proc/{int(pid)}/stat").read_text(encoding="utf-8").rsplit(")", 1)[1].split()
        return int(rest[19])
    except (OSError, IndexError, ValueError):
        return 0


def children_dir(state_root, pool):
    return Path(state_root) / "children" / pool


def register_child(state_root, pool, client, started_fp, pid=None):
    pid = os.getpid() if pid is None else pid
    entry = {"pool": pool, "client": client, "pid": pid, "ppid": os.getppid(), "created": process_created(pid), "started_fp": started_fp}
    path = children_dir(state_root, pool) / f"{pid}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(entry), encoding="utf-8")
    return path


def child_is_live(entry):
    created = process_created(entry.get("pid", -1))
    return created is not None and created == entry.get("created")


def live_children(state_root, pool, client=None):
    """Live child entries for a pool (and client); dead or pid-reused entries are ignored and pruned."""
    live = []
    folder = children_dir(state_root, pool)
    if not folder.is_dir():
        return live
    for path in sorted(folder.glob("*.json")):
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            entry = None
        if not isinstance(entry, dict) or not child_is_live(entry):
            with contextlib.suppress(OSError):
                path.unlink()
            continue
        if client is None or entry.get("client") == client:
            live.append(entry)
    return live


# ---------------------------------------------------------------- rotation and handle-failure


def _active(info, accounts):
    value = get_active_value(info["env"], info.get("store"))
    acct = get_active_account(accounts, value)
    return value, acct, (fingerprint(value) if value else None)


def _pick_and_switch(info, pool, state, accounts, active_acct, reset, now, headroom=None):
    names = sorted(accounts)
    fps = {n: fingerprint(accounts[n]) for n in names}
    if active_acct:
        state.mark_exhausted(pool, fps[active_acct], now, reset)
        state.refresh()
    if state.pool_exhausted(pool, list(fps.values()), now):
        raise PoolExhausted(f"{len(fps)} keys exhausted")
    start = names.index(active_acct) if active_acct else -1
    order = [names[(start + offset) % len(names)] for offset in range(1, len(names) + 1)]
    usable = [n for n in order if n != active_acct and state.is_available(pool, fps[n], now)]
    if not usable:
        raise PoolExhausted("no available key")
    chosen, left = usable[0], None
    if headroom:
        best = max((n for n in usable if (headroom.get(n) or 0) > 0), key=lambda n: headroom[n], default=None)
        if best:
            chosen, left = best, headroom[best]
    set_active(info, accounts[chosen])
    return active_acct, chosen, left


def rotate_service(pool, if_generation, reason="credit", env_path=None, state_root=None, now=None):
    """`rotate --service S --if-generation N`: atomic pick, switch, generation bump."""
    info = _services()[pool]
    accounts = pool_accounts(pool, env_path)
    if not accounts:
        return {"rotated": False, "reason": "exhausted", "from": None, "to": None, "headroom": None}
    reset = info["reset"] if reason == "credit" else "unknown"
    moved = {}

    def do(state):
        _value, active_acct, _fp = _active(info, accounts)
        moved["from"], moved["to"], moved["headroom"] = _pick_and_switch(info, pool, state, accounts, active_acct, reset, now or datetime.now(UTC))

    try:
        done = rotate_once(state_path_for(info, state_root), pool, if_generation, do)
    except PoolExhausted:
        return {"rotated": False, "reason": "exhausted", "from": None, "to": None, "headroom": None}
    if not done:
        return {"rotated": False, "reason": "already-rotated", "from": None, "to": None, "headroom": None}
    return {"rotated": True, "reason": "rotated", "from": moved["from"], "to": moved["to"], "headroom": moved["headroom"]}


def _early_refusal(state, info, pool, client, route, call_started, min_interval, now_ms, state_root, active_fp):
    """Guards 1 and 2 on a read of the state; no vendor call, no lock."""
    if route == "mcp":
        children = live_children(state_root_for(info, state_root), pool, client)
        if children and all(c.get("started_fp") != active_fp for c in children):
            return "stale-child"
    rotated = state.rotated_at_ms(pool)
    if call_started is not None:
        if rotated >= call_started:
            return "already-rotated"
    elif rotated and now_ms - rotated < (DEFAULT_MIN_INTERVAL if min_interval is None else min_interval) * 1000:
        return "already-rotated"
    return None


def _definitive(info, status):
    if status == 401:
        return "confirmed"
    if status == 200:
        return "key-valid"
    bad = info["errors"]["bad_key"]
    if status == 403 and 403 in bad.get("status", []) and bad.get("fixture"):
        return "confirmed"
    return None


def _run_chain(pool, info, key, usage_read, probe_read, get, run, request):
    deadline = time.monotonic() + VERIFY_CHAIN_BUDGET
    for method in info["verify"]:
        if time.monotonic() >= deadline:
            break
        if method == "usage":
            read = usage_read or (lambda p, k: usage.usage_status(p, k, get or default_get, run or run_on_path, VERIFY_METHOD_TIMEOUT))
        else:
            read = probe_read or (lambda p, k: usage.probe_status(p, k, request or http_request, run or run_on_path, VERIFY_METHOD_TIMEOUT))
        try:
            verdict = _definitive(info, read(pool, key))
        except (OSError, subprocess.SubprocessError, TimeoutError):
            verdict = None
        if verdict:
            return verdict
    return "unverifiable"


def _cached(entry, fp, generation, now_ms):
    if not entry or entry.get("fp") != fp or entry.get("generation") != generation:
        return None
    verdict = entry.get("verdict")
    ttl = {"key-valid": KEY_VALID_TTL_MS, "unverifiable": UNVERIFIABLE_TTL_MS}.get(verdict)
    if verdict == "confirmed" or (ttl is not None and now_ms - entry.get("at_ms", 0) < ttl):
        return verdict
    return None


def verify_active(pool, info, state_path, key, fp, generation, now_ms, usage_read=None, probe_read=None, get=None, run=None, request=None, still_current=None, wait=None):
    """Step B: the verify chain for (fp, generation), once per generation, single-flight, outside rotation_lock."""
    state = KeyState(state_path)
    cached = _cached(state.verify_entry(pool), fp, generation, now_ms)
    if cached:
        return cached
    try:
        with file_lock(state.lock_dir / f"verify-{pool}.lock", timeout=VERIFY_WAIT if wait is None else wait):
            state.refresh()
            cached = _cached(state.verify_entry(pool), fp, generation, now_ms)
            if cached:
                return cached
            if still_current is not None and not still_current():
                return "already-rotated"
            verdict = _run_chain(pool, info, key, usage_read, probe_read, get, run, request)
            state.store_verdict(pool, fp, generation, verdict, now_ms)
            return verdict
    except LockTimeout:
        return "unverifiable"


def _answer(reason, **extra):
    return {"rotated": False, "reason": reason, "from": None, "to": None, "headroom": None, **extra}


def headroom_map(pool, accounts, state, now, get=None, run=None):
    """Account -> credits left for the keys that could take over (reads run in parallel, outside the lock)."""
    info = _services()[pool]
    if info["usage"] is None:
        return {}
    names = [n for n in sorted(accounts) if state.is_available(pool, fingerprint(accounts[n]), now)]
    if not names:
        return {}

    def read(name):
        try:
            used, limit, _reset, note, _drained = usage._usage_read(pool, accounts[name], get or default_get, run or run_on_path)
        except (OSError, subprocess.SubprocessError):
            return name, None
        return name, usage.headroom(used, limit, note)

    with ThreadPoolExecutor(max_workers=len(names)) as pool_exec:
        return dict(pool_exec.map(read, names))


def handle_failure(
    pool,
    *,
    client="cli",
    route="mcp",
    cls="credit",
    call_started=None,
    min_interval=None,
    verify_only=False,
    env_path=None,
    state_root=None,
    now_ms=None,
    usage_read=None,
    probe_read=None,
    get=None,
    run=None,
    request=None,
    headroom=True,
):
    """The only place a client decides to rotate. Order: A unlocked guards, B verify (bad_key), C lock and pick."""
    info = _services()[pool]
    now_ms = _now_ms() if now_ms is None else now_ms
    sp = state_path_for(info, state_root)
    accounts = pool_accounts(pool, env_path)
    value, active_acct, active_fp = _active(info, accounts)
    state = KeyState(sp)
    generation = state.generation(pool)
    if verify_only:
        if cls != "bad_key" or not value:
            return {"verdict": "unverifiable"}
        verdict = verify_active(pool, info, sp, value, active_fp, generation, now_ms, usage_read, probe_read, get, run, request)
        return {"verdict": verdict}
    refusal = _early_refusal(state, info, pool, client, route, call_started, min_interval, now_ms, state_root, active_fp)
    if refusal:
        return _answer(refusal)
    if cls == "bad_key":
        if not info["errors"]["bad_key"].get("verified") or not value:
            return _answer("unverifiable", note="pool is not verified" if value else "no active key")

        def still_current():
            fresh = KeyState(sp)
            return fresh.generation(pool) == generation and _early_refusal(fresh, info, pool, client, route, call_started, min_interval, _now_ms(), state_root, active_fp) is None

        verdict = verify_active(pool, info, sp, value, active_fp, generation, now_ms, usage_read, probe_read, get, run, request, still_current)
        if verdict == "already-rotated":
            return _answer("already-rotated")
        if verdict in ("key-valid", "unverifiable"):
            return _answer(verdict)
    if cls == "credit" and route == "mcp" and headroom and value and now_ms - state.rotated_at_ms(pool) < RECENT_ROTATION_MS:
        left = headroom_map(pool, {active_acct: value}, state, datetime.now(UTC), get, run).get(active_acct)
        if left is not None and left > 0:
            return _answer("already-rotated", note="the active key still has credits: the failure came from a server on the old key")
    ranking = headroom_map(pool, accounts, state, datetime.now(UTC), get, run) if headroom and accounts else {}
    reset = info["reset"] if cls == "credit" else "unknown"
    lock_dir = state.lock_dir
    with rotation_lock(lock_dir, pool):
        state = KeyState(sp)
        value, active_acct, active_fp = _active(info, accounts)
        if state.generation(pool) != generation:
            return _answer("already-rotated")
        refusal = _early_refusal(state, info, pool, client, route, call_started, min_interval, _now_ms(), state_root, active_fp)
        if refusal:
            return _answer(refusal)
        if not accounts:
            return _answer("exhausted")
        try:
            moved_from, moved_to, left = _pick_and_switch(info, pool, state, accounts, active_acct, reset, datetime.now(UTC), ranking)
        except PoolExhausted:
            return _answer("exhausted")
        state.bump_generation(pool)
    return {"rotated": True, "reason": "rotated", "from": moved_from, "to": moved_to, "headroom": left}


# ---------------------------------------------------------------- install and doctor

LADDER_SKILL = "web-mcp-routing"

CLIENT_FILES = {
    "gate": (("mcp_gate.py", ".mcp-servers/mcp_gate.py"),),
    "hooks": (
        ("key-rotate.mjs", ".claude/hooks/key-rotate.mjs"),
        ("key-rotate.test.mjs", ".claude/hooks/key-rotate.test.mjs"),
    ),
    "ladder": (
        ("ladder-gate.mjs", ".claude/hooks/ladder-gate.mjs"),
        ("ladder-gate.test.mjs", ".claude/hooks/ladder-gate.test.mjs"),
    ),
    "plugin": (("opencode-key-rotate.js", ".config/opencode/plugins/mcp-key-rotate.js"),),
}


def ladder_dir(here=None, home=None):
    """The web-mcp-routing skill that holds ladder-gate, resolved by name: ~/.claude/skills, ~/.agents/skills, then the sibling of this skill's folder."""
    here = ROOT.parent if here is None else Path(here)
    home = Path.home() if home is None else Path(home)
    candidates = [home / ".claude" / "skills" / LADDER_SKILL, home / ".agents" / "skills" / LADDER_SKILL, here.parent / LADDER_SKILL]
    return next((c for c in candidates if (c / "hooks" / CLIENT_FILES["ladder"][0][0]).is_file()), None)


def skill_dir(environ=None, here=None, home=None):
    """The skill directory `install` copies from (index 1h): KEY_ROTATE_CMD, MCP_KEY_ROTATION_DIR, this file's skill, home defaults."""
    environ = os.environ if environ is None else environ
    here = ROOT.parent if here is None else Path(here)
    home = Path.home() if home is None else Path(home)
    candidates = []
    for token in re.findall(r"[^\s\[\]\",]+", environ.get("KEY_ROTATE_CMD", "")):
        if re.split(r"[\\/]", token)[-1] == "rotate.py":
            candidates.append(Path(token).parent)
    if environ.get("MCP_KEY_ROTATION_DIR"):
        candidates.append(Path(environ["MCP_KEY_ROTATION_DIR"]))
    candidates += [here, home / ".claude" / "skills" / "mcp-key-rotation", home / ".agents" / "skills" / "mcp-key-rotation"]
    return next((c for c in candidates if (c / "rotate.py").is_file()), None)


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def client_pairs(source, home, kinds, ladder=None):
    """(kind, source file, host path) per client file; the `ladder` kind reads from the web-mcp-routing skill, so its source file is None when that skill was not found."""
    pairs = []
    for kind in kinds:
        root = ladder if kind == "ladder" else source
        for name, dest in CLIENT_FILES[kind]:
            pairs.append((kind, None if root is None else Path(root) / "hooks" / name, Path(home) / dest))
    return pairs


def install_files(source, home, kinds, dry_run=False, out=print, ladder=None):
    """Copy each client file to its host path, saving a differing existing file as `<name>.bak` first. Returns the copies made."""
    if "ladder" in kinds and ladder is None:
        raise ValueError(f"install source missing: the {LADDER_SKILL} skill (hooks/ladder-gate.mjs) is not in ~/.claude/skills, ~/.agents/skills or beside this skill")
    pairs = client_pairs(source, home, kinds, ladder)
    missing = [str(src) for _kind, src, _dst in pairs if not src.is_file()]
    if missing:
        raise ValueError(f"install source missing: {', '.join(missing)}")
    copied = 0
    for kind, src, dst in pairs:
        if dst.is_file() and _sha(dst) == _sha(src):
            out(f"{kind}\t{dst}\tunchanged")
            continue
        out(f"{kind}\t{dst}\t{'would copy' if dry_run else 'copied'}{' (backup .bak)' if dst.is_file() else ''}")
        copied += 1
        if dry_run:
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.is_file():
            shutil.copy2(dst, dst.with_name(dst.name + ".bak"))
        shutil.copy2(src, dst)
    return copied


def doctor_rows(source, home, ladder=None):
    rows = []
    for kind, src, dst in client_pairs(source, home, CLIENT_FILES, ladder):
        if src is None or not src.is_file():
            status = "missing-source"
        else:
            status = "missing" if not dst.is_file() else "ok" if _sha(dst) == _sha(src) else "DRIFT"
        rows.append((kind, dst, status))
    return rows


def install_command(command, argv, environ=None, here=None, home=None, out=print):
    parser = argparse.ArgumentParser(prog=f"rotate.py {command}")
    if command == "install":
        for kind in CLIENT_FILES:
            parser.add_argument(f"--{kind}", action="store_true", help=f"copy {', '.join(n for n, _ in CLIENT_FILES[kind])}")
        parser.add_argument("--dry-run", action="store_true", help="print what would be copied, write nothing")
    args = parser.parse_args(argv)
    source = skill_dir(environ, here, home)
    if source is None:
        print("rotate.py not found: set KEY_ROTATE_CMD or MCP_KEY_ROTATION_DIR, or install the mcp-key-rotation skill", file=sys.stderr)
        return 1
    home = Path.home() if home is None else Path(home)
    ladder = ladder_dir(here, home)
    if command == "doctor":
        rows = doctor_rows(source, home, ladder)
        for kind, dst, status in rows:
            out(f"{kind}\t{dst}\t{status}")
        bad = [r for r in rows if r[2] != "ok"]
        out(f"doctor: {len(rows) - len(bad)}/{len(rows)} installed copies match {source / 'hooks'}")
        return 1 if bad else 0
    kinds = [kind for kind in CLIENT_FILES if getattr(args, kind)]
    if not kinds:
        parser.error("name what to install: --gate, --hooks, --ladder, --plugin")
    try:
        install_files(source, home, kinds, args.dry_run, out, ladder)
    except ValueError as exc:
        print(f"rotate.py install: {exc}", file=sys.stderr)
        return 1
    return 0


# ---------------------------------------------------------------- command line


def _json_out(data):
    print(json.dumps(data, sort_keys=True))


def pools_report():
    out = {}
    for name, info in sorted(_services().items()):
        row = {
            "env": info["env"],
            "pattern": info["pattern"],
            "reset": info["reset"],
            "reset_source": info["reset_source"],
            "mcp": info["mcp"],
            "tool_aliases": info["tool_aliases"],
            "verify": info["verify"],
            "has_usage": info["usage"] is not None,
            "errors": info["errors"],
            "unverified": info["unverified"],
        }
        if info.get("armed-by-profile"):
            row["armed-by-profile"] = True
        out[name] = row
    return {"schema": 1, "credit_signal": base_pools()["credit_signal"], "pools": out}


def state_report(pool, env_path=None, state_root=None, cache=None):
    info = _services()[pool]
    accounts = pool_accounts(pool, env_path, cache)
    sp = state_path_for(info, state_root)
    state = KeyState(sp) if sp.exists() else None
    value, active_acct, active_fp = _active(info, accounts)
    now = datetime.now(UTC)
    fps = []
    for name in sorted(accounts):
        fp = fingerprint(accounts[name])
        available = True if state is None else state.is_available(pool, fp, now)
        fps.append({"fp": fp, "account": name, "active": name == active_acct, "available": available})
    return {
        "pool": pool,
        "fingerprints": fps,
        "active": active_fp,
        "generation": 0 if state is None else state.generation(pool),
        "rotated_at_ms": 0 if state is None else state.rotated_at_ms(pool),
        "exhausted": bool(fps) and not any(f["available"] for f in fps),
    }


def leak_scan(files, env_path=None):
    """'hit' or 'no-hit' per file against the real key values, their 12-character prefixes, and the URL-encoded and JSON-escaped forms."""
    values = set()
    cache = {}
    for name, info in _services().items():
        values.update(pool_accounts(name, env_path, cache).values())
        active = get_active_value(info["env"], info.get("store"))
        if active:
            values.add(active)
    needles = set()
    for value in values:
        if len(value) < 8:
            continue
        for form in {value, value[:12]}:  # a 12-character prefix of a key is a hit too (every longer prefix contains it)
            needles |= {form, urllib.parse.quote(form, safe=""), urllib.parse.quote_plus(form), json.dumps(form)[1:-1]}
    results = []
    for file in files:
        text = Path(file).read_bytes().decode("utf-8", "replace")
        results.append((file, any(n in text for n in needles)))
    return results


def _add_common(parser):
    parser.add_argument("--env-path", default=None, help="secrets directory or file (default: ~/.secrets)")
    parser.add_argument("--state-root", type=Path, default=None, help="where keystate.json lives (default: ~/.rigor)")


SUBCOMMANDS = ("pools", "classify", "state", "rotate", "handle-failure", "leak-scan", "install", "doctor", "selfcheck")


def _services_choice():
    return [*sorted(_services()), "all"]


def _need_service(parser, args):
    if args.service not in _services():
        parser.error(f"--service must be one of {', '.join(sorted(_services()))}")


def sub_main(argv):
    command, rest = argv[0], argv[1:]
    if command in ("install", "doctor"):
        try:
            sys.exit(install_command(command, rest))
        except (ValueError, OSError) as exc:
            print(str(exc), file=sys.stderr)
            sys.exit(1)
    parser = argparse.ArgumentParser(prog=f"rotate.py {command}")
    if command == "pools":
        parser.add_argument("--json", action="store_true", required=True)
    elif command == "classify":
        parser.add_argument("--service", required=True)
        parser.add_argument("--status")
        parser.add_argument("--code")
        parser.add_argument("--route", choices=("mcp", "bash"))
        parser.add_argument("--text-stdin", action="store_true", help="classify the text on stdin (credit_signal, then a verified pool's bad_key phrases)")
    elif command == "state":
        parser.add_argument("--json", action="store_true")
        parser.add_argument("--service")
        parser.add_argument("--backup-pool", type=Path)
        parser.add_argument("--restore-pool", type=Path)
        _add_common(parser)
    elif command == "rotate":
        parser.add_argument("--service", required=True)
        parser.add_argument("--if-generation", type=int, required=True)
        parser.add_argument("--reason", choices=("credit", "unknown"), default="credit")
        _add_common(parser)
    elif command == "handle-failure":
        parser.add_argument("--service", required=True)
        parser.add_argument("--client", choices=CLIENTS, default="cli")
        parser.add_argument("--route", choices=("mcp", "bash"), required=True)
        parser.add_argument("--class", dest="cls", choices=("credit", "bad_key"), required=True)
        when = parser.add_mutually_exclusive_group()
        when.add_argument("--call-started", type=int, help="epoch milliseconds when the failed call began")
        when.add_argument("--min-interval", type=float, help="seconds; skip when a rotation is newer (default 10)")
        parser.add_argument("--text-stdin", action="store_true", help="read the failure text on stdin and refuse unless it classifies as --class")
        parser.add_argument("--verify-only", action="store_true", help="with --class bad_key: print the verdict of the active key, rotate nothing")
        _add_common(parser)
    elif command == "leak-scan":
        parser.add_argument("files", nargs="+")
        _add_common(parser)
    elif command == "selfcheck":
        parser.add_argument("--list", action="store_true")
        parser.add_argument("-k", metavar="SUBSTR")
    args = parser.parse_args(rest)
    try:
        _services()
    except ProfileError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(3)
    try:
        return _run_sub(command, args, parser)
    except ProfileError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(3)
    except (ValueError, OSError, LockTimeout) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)


def _run_sub(command, args, parser):
    if command == "selfcheck":
        from rotation import selfcheck

        sys.exit(selfcheck.main(["--list"] if args.list else (["-k", args.k] if args.k else [])))
    if command == "pools":
        _json_out(pools_report())
    elif command == "classify":
        _need_service(parser, args)
        if args.text_stdin:
            _json_out({"class": classify_text(args.service, sys.stdin.read(), args.route or "mcp")})
        else:
            _json_out({"class": classify(args.service, args.status, args.code)})
    elif command == "state":
        if args.backup_pool or args.restore_pool:
            _need_service(parser, args)
            info = _services()[args.service]
            state = KeyState(state_path_for(info, args.state_root))
            if args.backup_pool:
                args.backup_pool.write_text(json.dumps(state.backup_pool(args.service), indent=1, sort_keys=True), encoding="utf-8")
            else:
                state.restore_pool(args.service, json.loads(args.restore_pool.read_text(encoding="utf-8")))
            return
        if not args.json:
            parser.error("state needs --json, --backup-pool or --restore-pool")
        cache = {}
        if args.service in (None, "all"):
            _json_out({"pools": {n: state_report(n, args.env_path, args.state_root, cache) for n in sorted(_services())}})
        else:
            _need_service(parser, args)
            _json_out(state_report(args.service, args.env_path, args.state_root, cache))
    elif command == "rotate":
        _need_service(parser, args)
        _json_out(rotate_service(args.service, args.if_generation, args.reason, args.env_path, args.state_root))
    elif command == "handle-failure":
        _need_service(parser, args)
        if args.text_stdin and classify_text(args.service, sys.stdin.read(), args.route) != args.cls:
            _json_out(_answer("no-signal"))
            return
        _json_out(
            handle_failure(
                args.service,
                client=args.client,
                route=args.route,
                cls=args.cls,
                call_started=args.call_started,
                min_interval=args.min_interval,
                verify_only=args.verify_only,
                env_path=args.env_path,
                state_root=args.state_root,
            )
        )
    elif command == "leak-scan":
        hit = False
        for file, found in leak_scan(args.files, args.env_path):
            print(f"{file}\t{'hit' if found else 'no-hit'}")
            hit = hit or found
        sys.exit(1 if hit else 0)


def main(argv=None, get=default_get, run=run_on_path):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in SUBCOMMANDS:
        return sub_main(argv)
    parser = argparse.ArgumentParser(
        prog="rotate.py",
        description="Rotate a masked pool of API keys. The active key is the User-scope environment variable each CLI and MCP launch reads.",
        epilog=f"subcommands: {', '.join(SUBCOMMANDS)} (rotate.py <subcommand> --help)",
    )
    parser.add_argument("--service")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--usage", action="store_true", help="show each key's vendor-reported used, limit and reset (n/a when not reported) and keystate mark; pools without a usage read are left out")
    parser.add_argument("--mark", action="store_true", help="with --usage: mark each key the vendor reports spent, until its reset, so --next and rotation skip it")
    parser.add_argument("--state-root", type=Path, default=None, help="where keystate.json lives (default: ~/.rigor)")
    parser.add_argument("--fingerprints", action="store_true", help="print pool, fingerprint, account, active flag per key")
    parser.add_argument("--set", dest="set_account", default=None)
    parser.add_argument("--next", action="store_true")
    parser.add_argument("--clear-mark", metavar="ACCOUNT", default=None, help="forget the exhausted mark of that account's key (a false mark); the active key is untouched")
    parser.add_argument("--env-path", default=str(DEFAULT_SECRETS))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--client", choices=CLIENTS, default="cli", help="the client the launched child serves; recorded in the child registry")
    parser.add_argument("--follow", action="store_true", help="with --run: relay the child's stdio and respawn it on the new key when the active key changes (an MCP server launch entry)")
    parser.add_argument("--run", nargs=argparse.REMAINDER, help="run the rest of the line with --service's key read afresh; reports set or unset")
    cut = argv.index("--run") if "--run" in argv else len(argv)
    args = parser.parse_args(argv[:cut])
    if cut < len(argv):
        args.run = argv[cut + 1 :]
    try:
        services = _services()
    except ProfileError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(3)
    if args.service is not None and args.service not in [*services, "all"]:
        parser.error(f"--service must be one of {', '.join(sorted(services))}, all")
    if args.run is not None and (args.service in (None, "all") or not args.run):
        parser.error("--run needs one --service and a command after it")
    if args.follow and args.run is None:
        parser.error("--follow goes with --run")
    clashes = [
        flag
        for flag, on in (
            ("--list", args.list),
            ("--usage", args.usage),
            ("--fingerprints", args.fingerprints),
            ("--set", args.set_account is not None),
            ("--next", args.next),
            ("--dry-run", args.dry_run),
        )
        if on
    ]
    if args.run is not None and clashes:
        parser.error(f"--run takes only --service before it; drop {' '.join(clashes)}")
    if args.usage and args.service not in (None, "all") and services[args.service]["usage"] is None:
        parser.error(f"--usage leaves out {args.service}")
    if args.service is None:
        if not (args.fingerprints or args.usage):
            parser.error("--service is required")
        args.service = "all"

    try:
        if args.run:
            return _launch(args, services, run)
        cache = {}

        def dotenv_of(svc):
            return _dotenv_for(svc, args.env_path, cache)

        targets = sorted(services) if args.service == "all" else [args.service]
        if args.usage:
            for svc in targets:
                info = services[svc]
                for row in usage_rows(dotenv_of(svc), [svc], get=get, state_path=state_path_for(info, args.state_root), run=run, mark=args.mark):
                    print(row)
            sys.exit(0)
        if args.fingerprints:
            for svc in targets:
                for row in fingerprint_rows(dotenv_of(svc), [svc]):
                    print(row)
            sys.exit(0)
        if args.clear_mark:
            if args.service == "all":
                raise ValueError("--clear-mark needs one --service")
            accounts = pool_accounts(args.service, args.env_path)
            if args.clear_mark not in accounts:
                raise ValueError(f"account '{args.clear_mark}' not in {args.service} pool: {', '.join(sorted(accounts))}")
            KeyState(state_path_for(services[args.service], args.state_root)).clear_exhausted(args.service, fingerprint(accounts[args.clear_mark]))
            print(f"{args.service}: cleared the exhausted mark of {args.clear_mark}({fingerprint(accounts[args.clear_mark])})")
            sys.exit(0)
        if args.service == "all":
            if args.set_account or args.next:
                raise ValueError("'-all' supports listing only (no -Set/-Next)")
            for svc in services:
                print(show_pool_state(dotenv_of(svc), svc))
            sys.exit(0)
        if args.list or (not args.set_account and not args.next):
            print(show_pool_state(dotenv_of(args.service), args.service))
            sys.exit(0)
        _switch(args, services[args.service], dotenv_of(args.service))
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001 - CLI entry point: any failure is exit 1
        print(str(exc), file=sys.stderr)
        sys.exit(1)


def _launch(args, services, run):
    info = services[args.service]
    env_var = info["env"]
    value = get_active_value(env_var, info.get("store"))
    print(f"{env_var}: {'set' if value else 'unset'}", file=sys.stderr, flush=True)
    env = {**os.environ, env_var: value} if value else None
    entry = None
    try:
        entry = register_child(state_root_for(info, args.state_root), args.service, args.client, fingerprint(value) if value else None)
    except OSError as exc:
        print(f"warning: child registry write failed: {type(exc).__name__}", file=sys.stderr)
    try:
        if args.follow:
            code = _follow(args, info, services, entry)
        else:
            code = run(args.run, env=env, check=False).returncode
    finally:
        if entry is not None:
            with contextlib.suppress(OSError):
                entry.unlink()
    sys.exit(code)


def _follow(args, info, services, entry):
    from rotation import follow

    cmd = [usage.resolve_on_path(args.run[0]), *args.run[1:]]
    root = state_root_for(info, args.state_root)
    return follow.run_follow(cmd, info=info, pool=args.service, client=args.client, state_root=root, state_path=root / "keystate.json", env_path=args.env_path)


def _switch(args, info, dotenv):
    env_var = info["env"]
    pool = get_pool(dotenv, args.service)
    if not pool:
        raise ValueError(f"pool empty for {args.service}: move to next chain step")
    names = sorted(pool.keys())
    active = get_active_value(env_var, info.get("store"))
    active_acct = get_active_account(pool, active)
    sp = state_path_for(info, args.state_root)
    target_acct = args.set_account
    if not target_acct:
        state = KeyState(sp)
        start = names.index(active_acct) if active_acct else -1
        order = [names[(start + offset) % len(names)] for offset in range(1, len(names) + 1)]
        usable = [n for n in order if state.is_available(args.service, fingerprint(pool[n]))]
        if not usable:
            raise ValueError(f"every {args.service} account is spent until its reset")
        target_acct = usable[0]
    if target_acct not in pool:
        raise ValueError(f"account '{target_acct}' not in {args.service} pool: {', '.join(names)}")
    target_fp = fingerprint(pool[target_acct])
    if active_acct == target_acct:
        print(f"{args.service}: already active {target_acct}({target_fp})")
        sys.exit(0)
    if args.dry_run:
        print(f"{args.service}: WHATIF -> {target_acct}({target_fp}). (no write)")
        return
    set_active(info, pool[target_acct])
    KeyState(sp).record_rotated(args.service)
    from_desc = f"{active_acct}({fingerprint(pool[active_acct])})" if active_acct else "UNSET"
    print(f"{args.service}: {from_desc} -> {target_acct}({target_fp}). User env var {env_var} updated; CLIs and POST scripts read it on their next start.")
