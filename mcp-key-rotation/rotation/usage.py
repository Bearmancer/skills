"""Vendor reads for rotation: usage rows, headroom, and the verification reads of `handle-failure`.

Nothing here prints a key. A read returns used, limit, reset and a note, or an HTTP status for
the verify chain; the key travels only in a request header (or the child's environment).
"""

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

HEADROOM_NOTES = (
    re.compile(r"\((-?[\d.]+) credits left\)"),
    re.compile(r"wallet balance (-?[\d.]+)"),
    re.compile(r"balance \$(-?[\d.]+)"),
)


def _core():
    from rotation import core

    return core


def resolve_on_path(name):
    """The program a bare PATH name resolves to; a path, a missing program or (Windows) a non-.exe raises."""
    if Path(name).name != name:
        raise FileNotFoundError(f"give a program name found on PATH, not a path: {name}")
    dirs = (Path(d) for d in os.environ.get("PATH", "").split(os.pathsep) if d)
    found = next((f for d in dirs if d.is_absolute() and (f := shutil.which(d / name))), None)
    if found is None:
        raise FileNotFoundError(f"command not found on PATH: {name}")
    if sys.platform == "win32" and Path(found).suffix.lower() not in (".exe", ".com"):
        raise OSError(f"refusing to run {found}: only .exe, because cmd.exe would interpret arguments such as &")
    return str(found)


def run_on_path(command, check=False, **kwargs):
    """A vendor CLI never inherits stdin: under --follow that is the MCP host pipe, and a CLI that reads it hangs the verify."""
    kwargs.setdefault("stdin", subprocess.DEVNULL)
    return subprocess.run([resolve_on_path(command[0]), *command[1:]], check=check, **kwargs)


def http_request(method, url, headers, body=None, timeout=15.0):
    """(status, body bytes); (None, b"") when the vendor cannot be reached."""
    data = None if body is None else json.dumps(body).encode("utf-8")
    send = {"User-Agent": "rotate.py", **headers, **({} if data is None else {"Content-Type": "application/json"})}
    request = urllib.request.Request(url, data=data, headers=send, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as reply:  # noqa: S310 - https vendor URLs from pools.json
            return reply.status, reply.read(2_000_000)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(2_000_000)
    except (urllib.error.URLError, OSError, ValueError):
        return None, b""


def default_get(url, headers, timeout=15.0):
    return http_request("GET", url, headers, None, timeout)


def _json(body):
    try:
        data = json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _amount(value):
    try:
        return float(str(value).lstrip("$"))
    except (TypeError, ValueError):
        return None


def _spent(used, limit, note=""):
    """Used up to a positive limit (credits or dollars), or a balance/credits-left note at or below zero."""
    used, limit = _amount(used), _amount(limit)
    left = headroom(None, None, note)
    return (used is not None and limit is not None and limit > 0 and used >= limit) or (left is not None and left <= 0)


def _usage_read(service, key, get=default_get, run=run_on_path):
    used = limit = reset = None
    note = ""
    drained = False
    spec = _core()._services()[service]["usage"]
    if spec is None:
        return used, limit, reset, "no usage read", drained
    if "cli" in spec:
        try:
            proc = run(spec["cli"], env={**os.environ, spec["env"]: key}, capture_output=True, timeout=30, check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            return used, limit, reset, type(exc).__name__, drained
        if proc.returncode:
            return used, limit, reset, f"exit {proc.returncode}", drained
        data = _json(proc.stdout)
        if data.get("available_balance") is not None:
            note = f"wallet balance {data['available_balance']} {data.get('currency', '')}".rstrip()
        return used, limit, reset, note, drained
    code, body = get(spec["url"], {spec["header"]: spec["prefix"] + key})
    if code != 200:
        denied = service == "brightdata" and code == 403
        note = "403: token lacks account-read permission" if denied else f"HTTP {code}"
        return used, limit, reset, note, drained
    data = _json(body)
    if service == "tavily":
        account = data.get("account") or {}
        used, limit = account.get("plan_usage"), account.get("plan_limit")
    elif service == "scrapegraph":
        used = data.get("used")
        if data.get("remaining") is not None:
            note = f"{data['remaining']} credits left"
            if isinstance(used, int) and isinstance(data["remaining"], int):
                limit = used + data["remaining"]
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
        drained = data["balance"] == 0 and (data.get("credit") or 0) == 0
    return used, limit, reset, note, drained


def usage_fields(service, key, get=default_get, run=run_on_path):
    return _usage_read(service, key, get, run)[:4]


def usage_cells(used=None, limit=None, reset=None, note=""):
    cells = " ".join(f"{name}={'n/a' if value is None else value}" for name, value in (("used", used), ("limit", limit), ("reset", reset)))
    return f"{cells} ({note})" if note else cells


def headroom(used, limit, note):
    """Credits left as a number, or None when the vendor does not say (the order the hook used)."""
    for pattern in HEADROOM_NOTES:
        found = pattern.search(f"({note})" if note else "")
        if found:
            return float(found.group(1))
    try:
        return float(str(limit).lstrip("$")) - float(str(used).lstrip("$"))
    except (TypeError, ValueError):
        return None


def keystate_mark(state_path, pool, fp):
    try:
        data = json.loads(Path(state_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "none"
    entry = (data.get("keys") or {}).get(pool, {}).get(fp)
    if not entry:
        return "none"
    return f"exhausted_at={entry.get('exhausted_at')} reset={entry.get('reset')}"


def usage_rows(dotenv, services, get=default_get, state_path=None, run=run_on_path, mark=False):
    core = _core()
    rows = []
    for svc in services:
        info = core._services()[svc]
        if info["usage"] is None:
            continue
        pool = core.get_pool(dotenv, svc)
        if not pool:
            rows.append(f"{svc:<12} {usage_cells(note='pool empty')}")
            continue
        for n in sorted(pool):
            fp = core.fingerprint(pool[n])
            used, limit, reset, note, drained = _usage_read(svc, pool[n], get, run)
            if mark and state_path and (_spent(used, limit, note) or drained):
                core.KeyState(state_path).mark_exhausted(svc, fp, reset=reset or info["reset"])
            state_mark = keystate_mark(state_path, svc, fp) if state_path else "none"
            rows.append(f"{svc:<12} {n}({fp})  {usage_cells(used, limit, reset, note)}  state: {state_mark}")
    return rows


def usage_status(service, key, get=default_get, run=run_on_path, timeout=5.0):
    """HTTP status of the pool's usage read, for the verify chain; None when it says nothing."""
    spec = _core()._services()[service]["usage"]
    if spec is None:
        return None
    if "cli" in spec:
        return _cli_status(spec, key, run, timeout)
    code, _body = get(spec["url"], {spec["header"]: spec["prefix"] + key}, timeout)
    return code


def probe_status(service, key, request=http_request, run=run_on_path, timeout=5.0):
    """HTTP status of the pool's minimal authenticated probe; None when it says nothing."""
    spec = _core()._services()[service].get("probe")
    if spec is None:
        return None
    if "cli" in spec:
        return _cli_status(spec, key, run, timeout)
    code, _body = request(spec["method"], spec["url"], {spec["header"]: spec["prefix"] + key}, spec.get("body"), timeout)
    return code


def _cli_status(spec, key, run, timeout):
    """A vendor CLI answers by exit code: 0 is valid, a 401 in its own output confirms, the rest says nothing."""
    try:
        proc = run(spec["cli"], env={**os.environ, spec["env"]: key}, capture_output=True, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode == 0:
        return 200
    text = (getattr(proc, "stderr", b"") or b"") + (getattr(proc, "stdout", b"") or b"")
    return 401 if re.search(rb"\b401\b", text) else None
