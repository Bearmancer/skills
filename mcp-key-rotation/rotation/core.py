"""Key rotation core: secrets reader, marks, usage-decided gate, spawn, and the four commands.

The live key of a vendor is the first readable line of `~/.secrets/<vendor>.env` whose fingerprint has no live mark.
A key switches only when its usage reply decides it (`check`), or, in follow mode, when a reply matches the vendor's `spent_reply` (`mark_spent_reply`). Vendor facts live in `vendors.json`, never here.
No function prints or stores a key value: output carries labels and 12-hex fingerprints only.
"""

import argparse
import contextlib
import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import NamedTuple

# The interpreter and the skill path every client entry names. SKILL.md is their home; `safety.interpreter-matches-skill-md` keeps the two equal.
PYTHON = r"C:\Users\Lance\AppData\Local\Python\pythoncore-3.15-64\python.exe"
SKILL_PATH = r"C:\Users\Lance\.agents\skills\mcp-key-rotation\rotate.py"
SKILL_DIR = Path(__file__).resolve().parent.parent
MARK_DAYS = 7
CHECK_INTERVAL = 120
USAGE_DEADLINE = 10
KEPT_BYTES = 256 * 1024
FIELDS = {"env", "command", "fixed_env", "usage", "spent_below"}
SOURCE_FIELDS = {"url", "header", "prefix", "remaining", "used", "limit", "reset", "source"}
CHECK_LOCK = threading.Lock()
LOGGED = set()


def utcnow():
    return datetime.now(UTC)


def iso(moment):
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(value):
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


# ---------------------------------------------------------------- paths


def home():
    return Path.home()


def secrets_file(vendor):
    folder = home() / ".secrets"
    with contextlib.suppress(OSError):
        return next((f for f in sorted(folder.iterdir()) if f.suffix.lower() == ".env" and f.stem.lower() == vendor and f.is_file()), None)
    return None


def marks_dir(vendor):
    return home() / ".rigor" / "marks" / vendor


def checks_dir(vendor):
    return home() / ".rigor" / "checks" / vendor


def follow_log_path():
    return home() / ".rigor" / "follow.log"


def app_configs():
    return {"claude_code": home() / ".claude.json", "opencode": home() / ".config" / "opencode" / "opencode.jsonc"}


# ---------------------------------------------------------------- vendors.json


def load_vendors():
    return json.loads((SKILL_DIR / "vendors.json").read_text(encoding="utf-8"))


def rotates(vendor):
    return load_vendors()[vendor].get("rotate", True)


def is_number(value):
    return isinstance(value, int | float) and not isinstance(value, bool)


def lint_vendors(vendors):
    problems = []
    if sorted(vendors) != ["apify", "brightdata", "exa", "firecrawl", "tavily", "zenrows"]:
        problems.append(f"vendors are {sorted(vendors)}, want the six kept vendors")
    for name, entry in vendors.items():
        if not FIELDS <= set(entry) <= FIELDS | {"rotate"} | ({"spent_reply"} if name == "exa" else set()):
            problems.append(f"{name}: fields are {sorted(entry)}, want {sorted(FIELDS)}")
            continue
        if not isinstance(entry.get("rotate", True), bool):
            problems.append(f"{name}: rotate must be true or false")
        if "spent_reply" in entry:
            try:
                re.compile(entry["spent_reply"])
            except (TypeError, re.PatternError):
                problems.append(f"{name}: spent_reply must be a string that compiles")
        if not is_number(entry["spent_below"]) or entry["spent_below"] < 0:
            problems.append(f"{name}: spent_below must be a number of at least 0")
        command = entry["command"]
        if not command or any("latest" in part for part in command) or not any(part.rpartition("@")[2][:1].isdigit() for part in command):
            problems.append(f"{name}: command must pin @<version>, never latest")
        if not entry["usage"]:
            problems.append(f"{name}: usage lists no source")
        for source in entry["usage"]:
            if set(source) != SOURCE_FIELDS:
                problems.append(f"{name}: usage source fields are {sorted(source)}, want {sorted(SOURCE_FIELDS)}")
            elif not source["source"]:
                problems.append(f"{name}: a usage source has an empty source")
    return problems


# ---------------------------------------------------------------- secrets


class KeyLine(NamedTuple):
    line: int
    label: str
    key: str
    fp: str


def fingerprint(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


def read_secrets(vendor):
    """(keys in file order, unreadable line numbers). Trim only: no quote or `export` handling."""
    path = secrets_file(vendor)
    if path is None:
        return [], []
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return [], []
    keys, unreadable = [], []
    for number, raw in enumerate(lines, 1):
        text = raw.strip()
        if not text or text.startswith("#"):
            continue
        label, sep, key = text.partition("=")
        key = key.strip()
        if not sep or not key:
            unreadable.append(number)
            continue
        keys.append(KeyLine(number, label.strip(), key, fingerprint(key)))
    return keys, unreadable


# ---------------------------------------------------------------- marks


def write_atomic(path, text):
    """Temp file in the same folder, then `os.replace` with retries; on final failure log once and return False (the key stays live)."""
    tmp = path.with_name(f"{path.name}.tmp{os.getpid()}")
    for attempt in range(5):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, path)
            return True
        except OSError:
            if attempt < 4:
                time.sleep(0.05)
    with contextlib.suppress(OSError):
        tmp.unlink()
    print(f"rotate: could not write {path.parent.name}/{path.name}", file=sys.stderr)
    return False


def is_live_mark(mark, now):
    until = parse_iso(mark["until"])
    return mark["kind"] == "unreadable" or (until is not None and until > now)


def read_mark(vendor, fp, now=None):
    """The live mark `{"kind", "until"}` or None. An unreadable file counts as live (kind `unreadable`); an expired one is deleted."""
    if not rotates(vendor):
        return None
    now = now or utcnow()
    path = marks_dir(vendor) / fp
    unreadable = {"kind": "unreadable", "until": None}
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError:
        return unreadable
    try:
        data = json.loads(raw)
        mark = {"kind": data["kind"], "until": data["until"]}
        if mark["kind"] not in ("credit", "bad_key") or parse_iso(mark["until"]) is None:
            return unreadable
    except (ValueError, KeyError, TypeError):
        return unreadable
    if not is_live_mark(mark, now):
        with contextlib.suppress(OSError):
            path.unlink()
        return None
    return mark


def write_mark(vendor, fp, kind, until):
    return write_atomic(marks_dir(vendor) / fp, json.dumps({"kind": kind, "until": iso(until)}))


def clear_mark(vendor, fp):
    with contextlib.suppress(OSError):
        (marks_dir(vendor) / fp).unlink()


def orphan_marks(vendor, fps):
    """Delete marks and check stamps whose fingerprint matches no secrets line; returns the names deleted."""
    removed = []
    for folder in (marks_dir(vendor), checks_dir(vendor)):
        with contextlib.suppress(OSError):
            for path in folder.iterdir():
                if path.name not in fps:
                    path.unlink()
                    removed.append(path.name)
    return removed


def credit_until(usage, now):
    """MARK_DAYS from now, or the usage reply's first future reset when that is sooner."""
    cap = now + timedelta(days=MARK_DAYS)
    return min(usage.reset, cap) if usage.reset is not None and usage.reset > now else cap


def resolve(vendor, now=None):
    return next((kl for kl in read_secrets(vendor)[0] if read_mark(vendor, kl.fp, now) is None), None)


def earliest_reset(vendor, now=None):
    untils = []
    for kl in read_secrets(vendor)[0]:
        mark = read_mark(vendor, kl.fp, now)
        if mark and (until := parse_iso(mark["until"])):
            untils.append(until)
    return min(untils, default=None)


# ---------------------------------------------------------------- usage


class Usage(NamedTuple):
    status: int | None
    spent: bool | None
    remaining: list
    limit: list
    reset: datetime | None
    error: str | None
    bodies: tuple = ()  # per source: masked first 200 characters of a non-2xx reply body, else None


class _Refuse(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None  # a 3xx stays a non-2xx reply: the key header never follows a redirect


NO_REDIRECT = urllib.request.build_opener(_Refuse)


def usage_call(source, key, timeout):
    """One GET with the source's header and prefix: (status, body bytes); (None, b"") when the vendor cannot be reached."""
    headers = {"User-Agent": "rotate.py", "Accept": "application/json", source["header"]: source["prefix"] + key}
    request = urllib.request.Request(source["url"], headers=headers, method="GET")  # noqa: S310 - https vendor URLs from vendors.json
    try:
        with NO_REDIRECT.open(request, timeout=timeout) as reply:  # noqa: S310
            return reply.status, reply.read(2_000_000)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(2_000_000)
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):
        return None, b""


def dig(data, path):
    for part in path.split("."):
        if not isinstance(data, dict) or part not in data:
            return None
        data = data[part]
    return data


def source_name(source):
    return urllib.parse.urlsplit(source["url"]).path.lstrip("/")


def has_balance(source):
    """False for an explicit "no balance" source (remaining, used and limit all null): its 2xx proves a key good, never spent."""
    return bool(source["remaining"] or source["used"] or source["limit"])


def read_source(source, data):
    """(remaining, limit, reset) of one 2xx reply; remaining is None when the reply does not give a number."""
    limit = dig(data, source["limit"]) if source["limit"] else None
    limit = limit if is_number(limit) else None
    if source["remaining"]:
        remaining = dig(data, source["remaining"])
    else:
        used = dig(data, source["used"]) if source["used"] else None
        remaining = limit - used if limit is not None and is_number(used) else None
    reset = parse_iso(dig(data, source["reset"])) if source["reset"] else None
    return (remaining if is_number(remaining) else None), limit, reset


def usage_read(entry, key, deadline=USAGE_DEADLINE):
    """Read every source in file order within one total deadline, then apply the read rules (first match wins). A source answering 402 counts as spent."""
    start = time.monotonic()
    statuses, remaining, limits, resets, bodies, spent_by, error = [], [], [], [], [], [], None
    for source in entry["usage"]:
        left = deadline - (time.monotonic() - start)
        status, body = (None, b"") if left < 1 else usage_call(source, key, left)
        value = lim = problem = excerpt = None
        if left < 1:
            problem = "deadline reached before the call"
        elif status is None:
            problem = "no reply"
        elif status == 402:
            excerpt = mask(" ".join(body.decode("utf-8", "replace").split()))[:200]
        elif not 200 <= status < 300:
            problem = "key lacks permission" if status in (401, 403) else "refused"
            excerpt = mask(" ".join(body.decode("utf-8", "replace").split()))[:200]
        else:
            try:
                data = json.loads(body.decode("utf-8", "replace"))
            except ValueError:
                data = None
            value, lim, reset = read_source(source, data) if isinstance(data, dict) else (None, None, None)
            if reset is not None:
                resets.append(reset)
            problem = None if value is not None or not has_balance(source) else "value does not parse"
        statuses.append(status)
        remaining.append(value)
        limits.append(lim)
        bodies.append(excerpt)
        spent_by.append(True if status == 402 else None if value is None else value <= entry["spent_below"])
        if problem and error is None:
            error = f"{source_name(source)} {status}: {problem}"
    if all(status == 401 for status in statuses):
        return Usage(401, None, remaining, limits, None, None, bodies)
    now = utcnow()
    reset = min((r for r in resets if r > now), default=None)
    failed = [s for s in statuses if s is None or not 200 <= s < 300]
    status = failed[0] if failed else statuses[0]
    if error is not None:
        return Usage(status, None, remaining, limits, reset, error, bodies)
    spent = None if None in spent_by else all(spent_by)  # a no-balance 2xx source leaves it unknown: never spent
    return Usage(status, spent, remaining, limits, reset, None, bodies)


def is_bad_key(usage):
    return usage.status == 401 and usage.error is None


def is_spent(usage):
    return usage.spent is True


# ---------------------------------------------------------------- log and gate


def mask(text):
    keys = {kl.key for vendor in load_vendors() for kl in read_secrets(vendor)[0]}
    for key in sorted(keys, key=len, reverse=True):
        text = text.replace(key, "[masked]")
    return text


def log_event(event, vendor, keyline, text=None, outcome=None):
    """`<ISO> <vendor> start|rotated|spent|checked|exit <label> <fp> [<outcome>] [masked text]` appended to follow.log; never raises."""
    detail = " ".join(part for part in (outcome, " ".join(mask(text).split()) if text else None) if part)
    if event == "checked":
        if (detail, outcome) in LOGGED:
            return
        LOGGED.add((detail, outcome))
    label = "_".join(keyline.label.split()) if keyline else "-"
    line = f"{iso(utcnow())} {vendor} {event} {label} {keyline.fp if keyline else '-'}" + (f" {detail[:500]}" if detail else "")
    with contextlib.suppress(OSError):
        path = follow_log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(mask(line) + "\n")


def flagged_text_mcp(reply):
    """The JSON text of an `error` object or of a `result` with `isError`; None for any other reply. Only called on `tools/call` replies."""
    if reply.get("error") is not None:
        return json.dumps(reply["error"], ensure_ascii=False)
    result = reply.get("result")
    if isinstance(result, dict) and result.get("isError") is True:
        return json.dumps(result, ensure_ascii=False)
    return None


def mark_spent_reply(vendor, keyline, reply):
    """A vendor with no balance to read names `spent_reply`: a match in the first text block of an `isError` result writes a
    credit mark with no usage call. True when the mark was written."""
    pattern = load_vendors()[vendor].get("spent_reply")
    result = reply.get("result")
    if not pattern or not isinstance(result, dict) or result.get("isError") is not True:
        return False
    content = result.get("content")
    block = content[0] if isinstance(content, list) and content else None
    text = block.get("text") if isinstance(block, dict) and block.get("type") == "text" else None
    if not isinstance(text, str) or not re.match(pattern, text):
        return False
    if not write_mark(vendor, keyline.fp, "credit", utcnow() + timedelta(days=MARK_DAYS)):
        return False
    log_event("checked", vendor, keyline, text, "credit")
    return True


def flagged_text_script(returncode, stderr, stdout):
    """None when the script succeeded; else its stderr, plus stdout when the whole stdout is a JSON object with an `error` key."""
    if returncode == 0:
        return None
    text = stderr.strip()
    with contextlib.suppress(ValueError):
        data = json.loads(stdout)
        if isinstance(data, dict) and "error" in data:
            text = f"{text}\n{stdout.strip()}".strip()
    return text


def usage_mark(usage, now):
    """The one classification of a usage reply, shared by the gate and `state`: (kind, until) to write, or (None, None)."""
    if is_bad_key(usage):
        return "bad_key", now + timedelta(days=MARK_DAYS)
    if is_spent(usage):
        return "credit", credit_until(usage, now)
    return None, None


def apply_usage(vendor, fp, usage, now):
    """Write the mark a usage reply decides, unless the key already holds one that stands (a credit mark replaces a bad_key mark). Returns the kind written or None."""
    kind, until = usage_mark(usage, now)
    if kind is None or not rotates(vendor):
        return None
    mark = read_mark(vendor, fp, now)
    if mark is not None and mark["kind"] != "unreadable" and not (kind == "credit" and mark["kind"] == "bad_key"):
        return None
    return kind if write_mark(vendor, fp, kind, until) else None


def check(vendor, keyline, text, deadline=USAGE_DEADLINE):
    """One usage call for a flagged error, at most once per (vendor, fingerprint) per CHECK_INTERVAL across processes.
    Returns the mark kind written (`bad_key` or `credit`) or None."""
    if not rotates(vendor):
        return None
    with CHECK_LOCK:
        stamp = checks_dir(vendor) / keyline.fp
        with contextlib.suppress(OSError):
            if time.time() - stamp.stat().st_mtime < CHECK_INTERVAL:
                return None
        write_atomic(stamp, "")
        usage = usage_read(load_vendors()[vendor], keyline.key, deadline)
        kind = apply_usage(vendor, keyline.fp, usage, utcnow())
        log_event("checked", vendor, keyline, text, kind or ("none" if usage.spent is False or usage.error is None and usage.status is not None and 200 <= usage.status < 300 else "unknown"))
        return kind


# ---------------------------------------------------------------- spawn and commands


def child_env(vendor, key):
    vendors = load_vendors()
    env = dict(os.environ)
    for entry in vendors.values():
        env.pop(entry["env"], None)
    env[vendors[vendor]["env"]] = key
    env.update(vendors[vendor]["fixed_env"])
    return env


def spawn(argv, env, stdin, windows=os.name == "nt", **streams):
    """The one process launcher. `windows` is the one test seam: on Windows only .exe and .com run (cmd.exe would interpret arguments such as &)."""
    exe = shutil.which(argv[0])
    if exe is None:
        raise FileNotFoundError(f"command not found: {argv[0]}")
    if windows and Path(exe).suffix.lower() not in (".exe", ".com"):
        raise OSError(f"refusing to run {exe}: only .exe or .com, because cmd.exe would interpret arguments such as &")
    return subprocess.Popen([exe, *argv[1:]], env=env, stdin=stdin, **streams)  # noqa: S603


def tee(pipe, sink, kept, tail):
    while chunk := pipe.read1(65536):
        with contextlib.suppress(OSError, ValueError):  # a closed sink must not stop the drain: the child would block on a full pipe
            sink.write(chunk)
            sink.flush()
        tail[0] = chunk[-1:]
        kept.extend(chunk[: KEPT_BYTES - len(kept)])


def outcome_line(**fields):
    print(json.dumps(fields), file=sys.stderr, flush=True)


def spent_exit(vendor):
    resets = earliest_reset(vendor)
    log_event("spent", vendor, None)
    outcome_line(vendor=vendor, outcome="spent", resets=iso(resets) if resets else None)
    return 69


def cmd_run(vendor, follow, argv):
    if follow:
        from rotation import follow as proxy

        return proxy.run_follow(vendor)
    keyline = resolve(vendor)
    if keyline is None:
        return spent_exit(vendor)
    log_event("start", vendor, keyline)
    try:
        proc = spawn(argv, child_env(vendor, keyline.key), subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as exc:
        print(f"rotate: {exc}", file=sys.stderr)
        return 127
    out, err, tails = bytearray(), bytearray(), ([b"\n"], [b"\n"])
    threads = [
        threading.Thread(target=tee, args=(proc.stdout, sys.stdout.buffer, out, tails[0]), daemon=True),
        threading.Thread(target=tee, args=(proc.stderr, sys.stderr.buffer, err, tails[1]), daemon=True),
    ]
    for thread in threads:
        thread.start()
    code = proc.wait()
    for thread in threads:
        thread.join()
    text = flagged_text_script(code, err.decode("utf-8", "replace"), out.decode("utf-8", "replace"))
    if text is None:
        return code
    log_event("exit", vendor, keyline, f"code {code}")
    if tails[1][0] != b"\n":
        sys.stderr.write("\n")
    if check(vendor, keyline, text) is None:
        return code
    nxt = resolve(vendor)
    if nxt is None:
        return spent_exit(vendor)
    log_event("rotated", vendor, nxt)
    outcome_line(vendor=vendor, outcome="rotated", label=nxt.label, fingerprint=nxt.fp)
    return 75


def key_json(keyline):
    return {"label": keyline.label, "fingerprint": keyline.fp} if keyline else None


def cmd_next(vendor):
    if not rotates(vendor):
        print(f"rotate: {vendor} does not rotate keys; nothing was changed", file=sys.stderr)
        return 1
    live = resolve(vendor)
    until = None
    if live is not None:
        until = utcnow() + timedelta(days=MARK_DAYS)
        write_mark(vendor, live.fp, "credit", until)
    print(json.dumps({"vendor": vendor, "from": key_json(live), "to": key_json(resolve(vendor)), "resets": iso(until) if until else None}, indent=2))
    return 0


def strip_jsonc(text):
    """Comments and trailing commas removed, string contents untouched (stdlib only)."""
    out, i, in_str = [], 0, False
    while i < len(text):
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < len(text):
                out.append(text[i + 1])
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
            out.append(c)
        elif text.startswith("//", i):
            i = text.find("\n", i) - 1 if "\n" in text[i:] else len(text)
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = len(text) if end < 0 else end + 1
        else:
            out.append(c)
        i += 1
    clean, kept, i, in_str = "".join(out), [], 0, False
    while i < len(clean):
        c = clean[i]
        if in_str:
            kept.append(c)
            if c == "\\":
                kept.append(clean[i + 1 : i + 2])
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
            kept.append(c)
        elif not (c == "," and clean[i + 1 :].lstrip()[:1] in ("}", "]")):
            kept.append(c)
        i += 1
    return "".join(kept)


def app_servers(app, path):
    try:
        data = json.loads(strip_jsonc(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    if app == "claude_code":
        servers = data.get("mcpServers", {})
    else:
        mcp = data.get("mcp", {})
        servers = mcp.get("servers", {}) if isinstance(mcp, dict) else {}
    return servers if isinstance(servers, dict) else {}


def expected_entry(app, vendor):
    argv = ["-I", SKILL_PATH, "run", vendor, "--follow"]
    return {"type": "stdio", "command": PYTHON, "args": argv} if app == "claude_code" else {"type": "local", "command": [PYTHON, *argv]}


def check_apps(vendors):
    """Per app and vendor `ok`, `missing` or `differs`, plus `unexpected[]`: a keyed entry that carries a key route of its own."""
    report, unexpected = {}, []
    for app, path in app_configs().items():
        servers = app_servers(app, path)
        report[app] = {v: "missing" if v not in servers else "ok" if servers[v] == expected_entry(app, v) else "differs" for v in vendors}
        for name, entry in servers.items():
            if name not in load_vendors():
                continue
            text = json.dumps(entry)
            reasons = [f"carries {f}" for f in ("env", "environment", "headers", "headersHelper") if isinstance(entry, dict) and f in entry]
            reasons += [f"carries {t}" for t in ("{env:", "${") if t in text]
            if reasons:
                unexpected.append(f"{app} {name}: {'; '.join(dict.fromkeys(reasons))}")
    report["unexpected"] = unexpected
    return report


def usage_json(usage):
    return {"status": usage.status, "spent": usage.spent, "remaining": usage.remaining, "limit": usage.limit, "reset": iso(usage.reset) if usage.reset else None, "error": usage.error, "body": list(usage.bodies)}


def state_vendor(vendor, entry):
    keys, unreadable = read_secrets(vendor)
    orphan_marks(vendor, {kl.fp for kl in keys})
    rows = []
    for kl in keys:
        usage = usage_read(entry, kl.key)
        now = utcnow()
        mark, changed = read_mark(vendor, kl.fp, now), None
        if apply_usage(vendor, kl.fp, usage, now):
            changed = "marked"
        elif mark is not None and (usage.spent is False or mark["kind"] in ("bad_key", "unreadable") and usage.error is None and 200 <= usage.status < 300):
            clear_mark(vendor, kl.fp)
            changed = "cleared"
        rows.append({"line": kl.line, "label": kl.label, "fingerprint": kl.fp, "mark": read_mark(vendor, kl.fp), "usage": usage_json(usage), "changed": changed})
    live = resolve(vendor)
    for row in rows:
        row["live"] = live is not None and row["fingerprint"] == live.fp
    return {"keys": rows, "unreadable_lines": unreadable}


def cmd_state(vendor):
    vendors = load_vendors()
    names = [vendor] if vendor else sorted(vendors)
    report = {"vendors": {name: state_vendor(name, vendors[name]) for name in names}, "apps": check_apps(names)}
    print(json.dumps(report, indent=2))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog="rotate.py", description="Key rotation for the keyed MCP servers: run, next, state, selfcheck.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="launch a vendor's server (--follow) or a program (-- <program> [args]) with its live key")
    run.add_argument("vendor")
    run.add_argument("--follow", action="store_true")
    run.add_argument("program", nargs="*")
    nxt = sub.add_parser("next", help="mark the live key spent for 7 days")
    nxt.add_argument("vendor")
    state = sub.add_parser("state", help="one usage call per key; apply marks; check both apps")
    state.add_argument("vendor", nargs="?")
    check_cmd = sub.add_parser("selfcheck", help="offline cases under a temp HOME")
    check_cmd.add_argument("--list", action="store_true")
    check_cmd.add_argument("-k", dest="substr", default="")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "selfcheck":
        from rotation import selfcheck

        return selfcheck.run(args.list, args.substr)
    if args.vendor is not None and args.vendor not in load_vendors():
        parser.error(f"unknown vendor: {args.vendor}")
    if args.command == "next":
        return cmd_next(args.vendor)
    if args.command == "state":
        return cmd_state(args.vendor)
    program = args.program
    if args.follow == bool(program):
        parser.error("give --follow or -- <program> [args], not both and not neither")
    return cmd_run(args.vendor, args.follow, program)
