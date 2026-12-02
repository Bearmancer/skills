import argparse
import contextlib
import ctypes
import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import registry

try:
    import winreg
except ImportError:
    winreg = None

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

UNKNOWN_WINDOW = timedelta(hours=24)
UNKNOWN_URLS_TO_ROTATE = 2
RETRY, NEXT_SURFACE, RATE_LIMITED, GIVE_UP = (
    "retry",
    "next_surface",
    "rate_limited",
    "give_up",
)
ROTATE_CLASSES = ("out_of_credit", "bad_key")
SECTION_ALIASES = {"scrapegraphai": "scrapegraph"}
USAGE_URLS = {
    "tavily": ("https://api.tavily.com/usage", "Authorization", "Bearer "),
    "scrapegraph": ("https://v2-api.scrapegraphai.com/api/credits", "SGAI-APIKEY", ""),
    "zenrows": ("https://api.zenrows.com/v1/subscriptions/self/details", "X-API-Key", ""),
    "apify": ("https://api.apify.com/v2/users/me/limits", "Authorization", "Bearer "),
    "firecrawl": ("https://api.firecrawl.dev/v2/team/credit-usage", "Authorization", "Bearer "),
    "brightdata": ("https://api.brightdata.com/customer/balance", "Authorization", "Bearer "),
}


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
        ctypes.windll.user32.SendMessageTimeoutW(
            0xFFFF, 0x1A, 0, "Environment", 2, 1000, ctypes.byref(result)
        )
    except (AttributeError, OSError) as exc:
        print(f"warning: WM_SETTINGCHANGE broadcast failed: {exc}", file=sys.stderr)


def get_active_value(name):
    return get_user(name) or os.environ.get(name)


def fingerprint(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


def _parse(ts):
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def _stamp(dt):
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def reset_at(exhausted_at, reset):
    if reset == "monthly":
        year, month = (
            (exhausted_at.year + 1, 1)
            if exhausted_at.month == 12
            else (exhausted_at.year, exhausted_at.month + 1)
        )
        return exhausted_at.replace(
            year=year, month=month, day=1, hour=0, minute=0, second=0, microsecond=0
        )
    return exhausted_at + UNKNOWN_WINDOW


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


class KeyState:
    def __init__(self, path):
        self.path = path
        self.lock_dir = path.parent / f"{path.stem}.locks"
        self.refresh()

    def _read(self):
        data = (
            json.loads(self.path.read_text(encoding="utf-8"))
            if self.path.exists()
            else {}
        )
        for section in ("keys", "generation", "unknown"):
            data.setdefault(section, {})
        return data

    def _mutate(self, fn):
        with file_lock(self.lock_dir / "state.lock", timeout=10.0):
            self.data = self._read()
            result = fn(self.data)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(self.data, indent=1, sort_keys=True), encoding="utf-8"
            )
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

    def is_available(self, pool, fp, now=None):
        entry = self.data["keys"].get(pool, {}).get(fp)
        if entry is None or "exhausted_at" not in entry:
            return True
        now = now or datetime.now(UTC)
        return now >= reset_at(
            _parse(entry["exhausted_at"]), entry.get("reset", "unknown")
        )

    def available(self, pool, fps, now=None):
        return [fp for fp in fps if self.is_available(pool, fp, now)]

    def pool_exhausted(self, pool, fps, now=None):
        return bool(fps) and not self.available(pool, fps, now)

    def generation(self, pool):
        return int(self.data["generation"].get(pool, 0))

    def bump_generation(self, pool):
        def bump(d):
            d["generation"][pool] = int(d["generation"].get(pool, 0)) + 1
            d["unknown"].pop(pool, None)

        self._mutate(bump)

    def note_unknown_failure(self, pool, signature, url):
        ufp = fingerprint(url)

        def note(d):
            per_pool = d["unknown"].setdefault(pool, {})
            urls = per_pool.setdefault(signature, [])
            if ufp not in urls:
                urls.append(ufp)
            if len(urls) >= UNKNOWN_URLS_TO_ROTATE:
                per_pool.pop(signature, None)
                return True
            return False

        return bool(self._mutate(note))


@contextlib.contextmanager
def rotation_lock(lock_dir, pool, timeout=60.0, poll=0.05):
    with file_lock(lock_dir / f"rotate-{pool}.lock", timeout=timeout, poll=poll):
        yield


def rotate_once(
    state_path,
    pool,
    seen_generation,
    rotate,
    timeout=60.0,
):
    lock_dir = KeyState(state_path).lock_dir
    with rotation_lock(lock_dir, pool, timeout=timeout):
        state = KeyState(state_path)
        if state.generation(pool) != seen_generation:
            return False
        rotate(state)
        state.bump_generation(pool)
        return True


def once(run_dir, step, reply, handle, exhausted=None):
    from .driver import PoolExhausted

    seen = run_dir / f"{step}-{fingerprint(repr(reply))}.handled"
    if seen.exists():
        return seen.read_text(encoding="utf-8").split()
    try:
        decisions = handle()
    except PoolExhausted:
        if exhausted is None:
            seen.write_text(RETRY, encoding="utf-8")
            raise
        decisions = [exhausted]
    seen.write_text(" ".join(decisions), encoding="utf-8")
    return decisions


def _utcnow():
    return datetime.now(UTC)


def _no_evidence(status, code):
    return all(
        value is None or str(value).strip() in ("", "-", "None")
        for value in (status, code)
    )


def _signature(status, code):
    token = re.split(r"[\s(]", str(code or "").strip(), maxsplit=1)[0]
    return f"{status}:{token}"


class KeyManager:
    def __init__(
        self,
        reg,
        state_path,
        *,
        run=subprocess.run,
        skill_dir=registry.ROOT,
        now=_utcnow,
        reconnect_wait=5.0,
        sleep=time.sleep,
    ):
        self.reg = reg
        self.state_path = state_path
        self.run = run
        self.skill_dir = skill_dir
        self.now = now
        self.reconnect_wait = reconnect_wait
        self.sleep = sleep
        self._unkeyed_unknown = set()

    def _switch(self, *args):
        proc = self.run(
            [sys.executable, "-m", "scripts.keys", *args],
            cwd=self.skill_dir,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"keys {' '.join(args)} failed ({proc.returncode}): {(proc.stderr or '')[:200]}"
            )
        return proc.stdout

    def _pool(self, server):
        srv = self.reg["servers"].get(server)
        if srv is None:
            raise registry.RegistryError(f"unknown server {server}")
        return srv.get("pool") if srv.get("keyed") else None

    def fingerprints(self, pool):
        out = {}
        for line in self._switch("--fingerprints", "--service", pool).splitlines():
            cols = line.rstrip("\r\n").split("\t")
            if len(cols) == 4 and cols[0] == pool:
                out[cols[1]] = {"account": cols[2], "active": cols[3] == "active"}
        return out

    def generation(self, pool):
        return KeyState(self.state_path).generation(pool)

    def guard(self, server):
        from .driver import PoolExhausted

        pool = self._pool(server)
        if pool is None:
            return
        if KeyState(self.state_path).pool_exhausted(
            pool, list(self.fingerprints(pool)), self.now()
        ):
            raise PoolExhausted(pool, "every key is inside its reset window")

    def _rotate(self, pool, state, reset=None):
        from .driver import PoolExhausted

        rows = self.fingerprints(pool)
        fps = list(rows)
        active = next((i for i, fp in enumerate(fps) if rows[fp]["active"]), None)
        reset = reset or registry.key_info(self.reg, pool)["reset"]
        if active is not None:
            state.mark_exhausted(pool, fps[active], self.now(), reset)
            state.refresh()
        if state.pool_exhausted(pool, fps, self.now()):
            raise PoolExhausted(pool, f"{len(fps)} keys exhausted")
        start = active if active is not None else -1
        for offset in range(1, len(fps) + 1):
            idx = (start + offset) % len(fps)
            if state.is_available(pool, fps[idx], self.now()):
                if offset == 1 and active is not None:
                    self._switch("--service", pool, "--next")
                else:
                    self._switch("--service", pool, "--set", rows[fps[idx]]["account"])
                return
        raise PoolExhausted(pool, "no available key")

    def _rotation_decision(self, server, pool, seen_generation, reset=None):
        if not self.fingerprints(pool):
            return NEXT_SURFACE
        rotate_once(
            self.state_path,
            pool,
            seen_generation,
            lambda state: self._rotate(pool, state, reset),
        )
        self.sleep(self.reconnect_wait)
        self.guard(server)
        return RETRY

    def on_failure(
        self,
        server,
        *,
        status=None,
        code=None,
        url="",
        seen_generation=0,
    ):
        pool = self._pool(server)
        if _no_evidence(status, code):
            return NEXT_SURFACE
        cls = registry.classify_error(self.reg, server, status, code)
        if cls == "blocked":
            return NEXT_SURFACE
        if cls == "rate_limit":
            return RATE_LIMITED
        if cls in ROTATE_CLASSES:
            return (
                GIVE_UP
                if pool is None
                else self._rotation_decision(server, pool, seen_generation)
            )
        signature = _signature(status, code)
        if pool is None:
            key = (server, signature, url)
            if key in self._unkeyed_unknown:
                return NEXT_SURFACE
            self._unkeyed_unknown.add(key)
            return RETRY
        if KeyState(self.state_path).note_unknown_failure(pool, signature, url):
            return self._rotation_decision(
                server, pool, seen_generation, reset="unknown"
            )
        return RETRY


@functools.cache
def _services():
    reg = registry.load()
    return {pool: registry.key_info(reg, pool) for pool in registry.pools(reg)}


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
    if len(val) >= 2 and (
        (val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")
    ):
        val = val[1:-1].strip()
    return (name, val) if name else None


def _section_service(title):
    key = re.sub(r"[^a-z0-9]", "", title.lower())
    key = SECTION_ALIASES.get(key, key)
    return key if key in _services() else None


def env_files(path):
    if path.is_file():
        return [(path, None)]
    for root in [path, path.parent]:
        if not root.is_dir():
            continue
        found = sorted(
            file
            for file in root.glob("*.env")
            if _section_service(file.stem) is not None
        )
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
            print(
                f"warning: {source}: {skipped} line(s) are not NAME=value assignments and were skipped",
                file=sys.stderr,
            )
    return env_map


def get_pool(dotenv, svc):
    pattern = re.compile(_services()[svc]["pattern"], re.IGNORECASE)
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
    return pool


def get_active_account(pool, active):
    if not active:
        return None
    for k, v in pool.items():
        if v == active:
            return k
    return None


def show_pool_state(dotenv, svc):
    pool = get_pool(dotenv, svc)
    active = get_active_value(_services()[svc]["env"])
    active_acct = get_active_account(pool, active)
    parts = []
    for n in sorted(pool.keys()):
        fp = fingerprint(pool[n])
        parts.append(f"{n}({fp})*" if n == active_acct else f"{n}({fp})")
    if active_acct:
        state = f"active={active_acct}"
    elif active:
        state = "active=NOT-IN-POOL"
    else:
        state = "active=UNSET"
    return f"{svc:<11} {state:<22} pool: {' '.join(parts)}"


def run_on_path(command, check=False, **kwargs):
    name = command[0]
    if Path(name).name != name:
        raise FileNotFoundError(f"give a program name found on PATH, not a path: {name}")
    dirs = (Path(d) for d in os.environ.get("PATH", "").split(os.pathsep) if d)
    found = next((f for d in dirs if d.is_absolute() and (f := shutil.which(d / name))), None)
    if found is None:
        raise FileNotFoundError(f"command not found on PATH: {name}")
    if sys.platform == "win32" and Path(found).suffix.lower() not in (".exe", ".com"):
        raise OSError(f"refusing to run {found}: only .exe, because cmd.exe would interpret arguments such as &")
    return subprocess.run([str(found), *command[1:]], check=check, **kwargs)


BEARER_APPS = ("claude.exe", "opencode.exe", "codex.exe", "chatgpt.exe", "kilo.exe", "cline.exe")
BEARER_SHELLS = (
    "powershell.exe",
    "pwsh.exe",
    "cmd.exe",
    "bash.exe",
    "wt.exe",
    "conhost.exe",
    "windowsterminal.exe",
)


def parse_process_csv(text):
    rows = []
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) == 5 and parts[4].isdigit():
            rows.append({"pid": parts[4], "ppid": parts[3], "name": parts[2].lower(), "created": parts[1]})
    return rows


def process_rows():
    proc = run_on_path(
        ["wmic", "process", "get", "Name,ProcessId,ParentProcessId,CreationDate", "/format:csv"],
        capture_output=True,
        text=True,
    )
    return parse_process_csv(proc.stdout)


def stale_bearers(rows):
    by_pid = {r["pid"]: r for r in rows}
    hits = []
    for app in rows:
        if app["name"] not in BEARER_APPS:
            continue
        shell, seen, node = None, {app["pid"]}, app
        while (node := by_pid.get(node["ppid"])) is not None and node["pid"] not in seen:
            seen.add(node["pid"])
            if node["name"] in BEARER_SHELLS:
                shell = node
        hits.append((app, shell))
    return hits


def _clock(created):
    return f"{created[:4]}-{created[4:6]}-{created[6:8]} {created[8:10]}:{created[10:12]}:{created[12:14]}"


def report_stale_bearers(env_var):
    try:
        hits = stale_bearers(process_rows())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"  could not list live processes ({exc}); restart anything that was already running")
        return
    if not hits:
        return
    print(
        f"  {len(hits)} process(es) started before this write, so they still carry the value"
        f" {env_var} had before it:"
    )
    for app, shell in hits:
        via = f" under {shell['name']} {shell['pid']} ({_clock(shell['created'])})" if shell else ""
        print(
            f"    {app['name']} {app['pid']} ({_clock(app['created'])}){via}"
            " - restart the shell first: a relaunch from an old shell re-reads the old value"
        )


def default_get(url, headers, timeout=15.0):
    from .fetch import http_fetch

    r = http_fetch(url, headers, timeout)
    return r.status, r.body


def _json(body):
    try:
        data = json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def usage_fields(service, key, get=default_get, run=run_on_path):
    used = limit = reset = None
    note = ""
    if service == "tinyfish":
        try:
            proc = run(
                ["tinyfish", "wallet", "status"],
                env={**os.environ, "TINYFISH_API_KEY": key},
                capture_output=True,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return used, limit, reset, type(exc).__name__
        if proc.returncode:
            return used, limit, reset, f"exit {proc.returncode}"
        data = _json(proc.stdout)
        if data.get("available_balance") is not None:
            note = f"wallet balance {data['available_balance']} {data.get('currency', '')}".rstrip()
        return used, limit, reset, note
    url, header, prefix = USAGE_URLS[service]
    code, body = get(url, {header: prefix + key})
    if code != 200:
        denied = service == "brightdata" and code == 403
        return used, limit, reset, "403: token lacks account-read permission" if denied else f"HTTP {code}"
    data = _json(body)
    if service == "tavily":
        account = data.get("account") or {}
        used, limit = account.get("plan_usage"), account.get("plan_limit")
    elif service == "scrapegraph":
        used = data.get("used")
        if data.get("remaining") is not None:
            note = f"{data['remaining']} credits left"
    elif service == "zenrows":
        used, limit, reset = (data.get(f) for f in ("usage_credits", "credit_limit", "period_ends_at"))
    elif service == "apify":
        data = data.get("data") or {}
        used = (data.get("current") or {}).get("monthlyUsageUsd")
        limit = (data.get("limits") or {}).get("maxMonthlyUsageUsd")
        used, limit = (None if v is None else f"${float(v):.2f}" for v in (used, limit))
        reset = (data.get("monthlyUsageCycle") or {}).get("endAt")
    elif service == "firecrawl":
        data = data.get("data") or {}
        limit, reset = data.get("planCredits"), data.get("billingPeriodEnd")
        if (left := data.get("remainingCredits")) is not None:
            note = f"{left} credits left"
            used = None if limit is None else limit - left
    elif data.get("balance") is not None:
        note = f"balance ${data['balance']}"
        if data.get("credit") is not None:
            note += f", credit ${data['credit']}"
    return used, limit, reset, note


def usage_cells(used=None, limit=None, reset=None, note=""):
    cells = " ".join(
        f"{name}={'n/a' if value is None else value}"
        for name, value in (("used", used), ("limit", limit), ("reset", reset))
    )
    return f"{cells} ({note})" if note else cells


def keystate_mark(state_path, pool, fp):
    try:
        data = json.loads(Path(state_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "none"
    entry = (data.get("keys") or {}).get(pool, {}).get(fp)
    if not entry:
        return "none"
    return f"exhausted_at={entry.get('exhausted_at')} reset={entry.get('reset')}"


def usage_rows(dotenv, services, get=default_get, state_path=None, run=run_on_path):
    rows = []
    for svc in services:
        if svc == "exa":
            continue
        pool = get_pool(dotenv, svc)
        if not pool:
            rows.append(f"{svc:<12} {usage_cells(note='pool empty')}")
            continue
        for n in sorted(pool):
            fp = fingerprint(pool[n])
            mark = keystate_mark(state_path, svc, fp) if state_path else "none"
            cells = usage_cells(*usage_fields(svc, pool[n], get, run))
            rows.append(f"{svc:<12} {n}({fp})  {cells}  state: {mark}")
    return rows


def fingerprint_rows(dotenv, pools):
    rows = []
    for svc in pools:
        pool = get_pool(dotenv, svc)
        active = get_active_account(pool, get_active_value(_services()[svc]["env"]))
        rows += [
            "\t".join(
                [svc, fingerprint(pool[n]), n, "active" if n == active else "-"]
            )
            for n in sorted(pool)
        ]
    return rows


def main(argv=None, get=default_get, run=run_on_path):
    from . import workspace

    services = _services()
    parser = argparse.ArgumentParser(
        description=(
            "Rotate a masked pool of API keys. The active key is the User-scope "
            "environment variable each CLI and POST script reads."
        )
    )
    parser.add_argument("--service", choices=[*sorted(services), "all"])
    parser.add_argument("--list", action="store_true")
    parser.add_argument(
        "--usage",
        action="store_true",
        help="show each key's vendor-reported used, limit and reset (n/a when not reported) and keystate mark; exa is left out",
    )
    parser.add_argument(
        "--state-root",
        type=Path,
        default=workspace.keystate_file().parent,
        help="where keystate.json lives (default: ~/.rigor)",
    )
    parser.add_argument(
        "--fingerprints",
        action="store_true",
        help="print pool, fingerprint, account, active flag per key",
    )
    parser.add_argument("--set", dest="set_account", default=None)
    parser.add_argument("--next", action="store_true")
    parser.add_argument("--env-path", default=str(Path.home() / ".secrets"))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--run",
        nargs=argparse.REMAINDER,
        help="run the rest of the line with --service's key read afresh; reports set or unset",
    )
    argv = list(sys.argv[1:] if argv is None else argv)
    cut = argv.index("--run") if "--run" in argv else len(argv)
    args = parser.parse_args(argv[:cut])
    if cut < len(argv):
        args.run = argv[cut + 1 :]
    if args.run is not None and (args.service in (None, "all") or not args.run):
        parser.error("--run needs one --service and a command after it")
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
    if args.usage and args.service == "exa":
        parser.error("--usage leaves out exa")
    if args.service is None:
        if not (args.fingerprints or args.usage):
            parser.error("--service is required")
        args.service = "all"

    try:
        if args.run:
            env_var = services[args.service]["env"]
            value = get_active_value(env_var)
            print(f"{env_var}: {'set' if value else 'unset'}", file=sys.stderr, flush=True)
            env = {**os.environ, env_var: value} if value else None
            sys.exit(run(args.run, env=env, check=False).returncode)

        dotenv = get_dotenv_map(Path(args.env_path))

        if args.usage:
            targets = sorted(services) if args.service == "all" else [args.service]
            for row in usage_rows(
                dotenv,
                targets,
                get=get,
                state_path=workspace.keystate_file(args.state_root),
                run=run,
            ):
                print(row)
            sys.exit(0)

        if args.fingerprints:
            targets = sorted(services) if args.service == "all" else [args.service]
            for row in fingerprint_rows(dotenv, targets):
                print(row)
            sys.exit(0)

        if args.service == "all":
            if args.set_account or args.next:
                raise ValueError("'-all' supports listing only (no -Set/-Next)")
            for svc in services:
                print(show_pool_state(dotenv, svc))
            sys.exit(0)

        if args.list or (not args.set_account and not args.next):
            print(show_pool_state(dotenv, args.service))
            sys.exit(0)

        env_var = services[args.service]["env"]
        pool = get_pool(dotenv, args.service)
        if not pool:
            raise ValueError(f"pool empty for {args.service}: move to next chain step")
        names = sorted(pool.keys())
        active = get_active_value(env_var)
        active_acct = get_active_account(pool, active)

        target_acct = args.set_account
        if not target_acct:
            if active_acct:
                i = names.index(active_acct)
                target_acct = names[(i + 1) % len(names)]
            else:
                target_acct = names[0]
        if target_acct not in pool:
            raise ValueError(
                f"account '{target_acct}' not in {args.service} pool: {', '.join(names)}"
            )

        target_fp = fingerprint(pool[target_acct])
        if active_acct == target_acct:
            print(f"{args.service}: already active {target_acct}({target_fp})")
            sys.exit(0)

        if args.dry_run:
            print(f"{args.service}: WHATIF -> {target_acct}({target_fp}). (no write)")
        else:
            set_user(env_var, pool[target_acct])
            os.environ[env_var] = pool[target_acct]
            broadcast_change()
            if active_acct:
                from_desc = f"{active_acct}({fingerprint(pool[active_acct])})"
            else:
                from_desc = "UNSET"
            print(
                f"{args.service}: {from_desc} -> {target_acct}({target_fp}). "
                f"User env var {env_var} updated; CLIs and POST scripts read it on their next start."
            )
            report_stale_bearers(env_var)
    except Exception as exc:  # noqa: BLE001 - CLI entry point: any failure is exit 1
        print(str(exc), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
