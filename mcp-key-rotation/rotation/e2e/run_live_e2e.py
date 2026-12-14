"""LIVE acceptance harness: the 8 keyed MCP servers, real keys, Claude Code and OpenCode (rotation-03b-live-e2e.md).

    uv run mcp-key-rotation/rotation/e2e/run_live_e2e.py --window-confirmed [--server S ...] [--client claude|opencode|both]
        [--cells positive,negative,armed] [--arm SERVER=PHRASE ...] [--capture] [--no-disruption] [--report FILE] [--keep]
    uv run mcp-key-rotation/rotation/e2e/run_live_e2e.py --selftest

Run it from a PLAIN terminal, never as a tool call inside a Claude Code session, with the coordinating session
making no MCP calls to the 8 keyed servers until it prints DONE. It uses the production locator (the installed
skill, no KEY_ROTATE_CMD, no MCP_KEY_ROTATION_DIR), the production hook, plugin and server entries. A synthetic
DECOY key (ZZDECOY, only ever in a temp ROTATE_PROFILE) is made the active key of the pool under test; the
original active account and the pool's keystate section are restored in a `finally` (Ctrl-C included).

It never loads a key value: secrets are read only by `rotate.py`, and every captured artifact is checked with
`rotate.py leak-scan`. Output carries 12-hex fingerprints, account names and outcomes only. `--selftest` runs
the offline checks (fakes, no network, no real state) that selfcheck also runs.
"""

import argparse
import contextlib
import json
import os
import re
import secrets as rnd
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent.parent
sys.path.insert(0, str(SKILL))
from rotation import core, usage  # noqa: E402 - liveness of child entries (never os.kill on Windows); the credits-left parse

SERVERS_FILE = HERE / "live_servers.json"
KEYED = ("apify", "brightdata", "exa", "firecrawl", "scrapegraph", "tavily", "tinyfish", "zenrows")
CLAUDE_MODEL = "claude-haiku-5-5"
OPENCODE_MODEL = "alibaba-token-plan/qwen3.8-flash#xhigh"
DECOY_ACCOUNT = "ZZDECOY"
# every OpenCode run may use only the MCP tool under test (a real incident: the model ran a shell command and printed a key prefix)
DENIED_TOOLS = ("bash", "shell", "edit", "read", "write", "webfetch", "websearch", "task", "execute", "codemode", "glob", "grep", "list", "patch", "todowrite", "todoread", "skill")
GENERIC = ("unauthorized", "forbidden", "invalid", "denied", "error", "failed", "request", "status", "http", "https", "response", "code", "target", "site", "key", "api", "token", "bad", "the", "a")
OUTCOMES = ("PASS", "FAIL", "SKIPPED-NO-HEADROOM", "SKIPPED-NOT-RESTORABLE", "NOT-EXERCISED", "NO-ERROR-SURFACE", "CONTAMINATED", "INCONCLUSIVE")
MIN_HEADROOM = 100.0  # credits a real key needs before a billable negative or armed cell may run on it
MIN_MONEY = 0.5  # the same floor for a pool that reports dollars (apify, brightdata, tinyfish)
UNAVAILABLE = re.compile(r"No tool named .* is currently available")  # OpenCode before the MCP server finished connecting: the tool never ran
USAGE_ROW = re.compile(r"^\S+\s+(\S+)\(\w{12}\)\s+used=(\S+) limit=(\S+) reset=\S+(?: \((.*?)\))?\s+state:")
RECOVERY_RULE = "the coordinating session must make no MCP calls to the keyed servers until the harness reports DONE"
SELFTESTS = []


def selftest(fn):
    SELFTESTS.append((fn.__name__, fn))
    return fn


class Abort(Exception):
    """The run stops (a leak, a failed precondition, a foreign abort); the finally blocks restore first."""


# ---------------------------------------------------------------- pure helpers


def posix(path):
    return str(path).replace("\\", "/")


def load_servers(path=SERVERS_FILE):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def decoy_value(conf, rng=rnd):
    """`rotate-e2e-decoy-` plus 32 random characters; a vendor-shaped prefix may be set per server in live_servers.json."""
    alphabet = "abcdefghijklmnopqrstuvwxyz0123456789"
    return conf.get("decoy_prefix", "rotate-e2e-decoy-") + "".join(rng.choice(alphabet) for _ in range(32))


def build_profile(pool, decoy=None, phrase=None):
    """The temp ROTATE_PROFILE: the decoy as an extra account of a REAL pool (index 1e) and an optional ARMED candidate phrase."""
    profile = {}
    if decoy:
        profile["extra_accounts"] = {pool: {DECOY_ACCOUNT: decoy}}
    if phrase:
        profile["pool_overrides"] = {pool: {"errors": {"bad_key": {"text": [phrase], "status": [401], "verified": True}}}}
    return profile


def tool_names(conf, kind, server):
    """(Claude Code name, OpenCode name) of a server's positive or negative tool."""
    tool = conf["servers"][server][kind]["tool"]
    return f"mcp__{server}__{tool}", f"{server}_{tool}"


def call_args(conf, kind, server, target=None):
    target = target or conf["negative_target"]
    return json.loads(json.dumps(conf["servers"][server][kind]["args"]).replace("{target}", target))


def prompt_for(kind, tool, args, client):
    shown = json.dumps(args)
    load = " The tool may be deferred: load it with ToolSearch first." if client == "claude" else ""
    load += f" Call exactly the tool named `{tool}`; do not use `execute` or any other tool in its place."
    if client == "opencode":
        load += " If the result says the tool is not available, its server is still starting: call it again, up to 3 more times."
    if kind == "positive":
        return f"Call the tool `{tool}` with arguments `{shown}`. If the tool result tells you to retry, call it once more with the same arguments. After each call say OK or ERROR and quote the first 200 characters of the result.{load}"
    return f"Call the tool `{tool}` with arguments `{shown}` once. Report OK or ERROR and quote the first 200 characters.{load}"


def redact(text, *values):
    """Capture text for a human: the given values and any long token-like run removed (this is NOT the leak scan)."""
    for value in values:
        if value:
            text = text.replace(value, "<decoy>")
    return re.sub(r"[A-Za-z0-9_\-]{24,}", "<redacted>", text)


def pick_phrase(text):
    """A non-generic substring of a tool error, at least 8 characters, to arm as a candidate (the N21 lint decides on load)."""
    best = ""
    for segment in re.split(r"[^A-Za-z0-9_ \-]+", text or ""):
        segment = segment.strip()
        words = re.findall(r"[a-z]+", segment.lower())
        if len(segment) < 8 or segment.isdigit() or "httpbin" in segment.lower() or all(w in GENERIC for w in words):
            continue
        if len(segment) > 60:
            segment = segment[:60].rsplit(" ", 1)[0].strip()
        if len(segment) >= 8 and len(segment) > len(best):
            best = segment
    return best or None


def parse_fingerprints(text):
    """`pool<TAB>fp<TAB>account<TAB>active|-` rows to {pool: [(fp, account, active)]}."""
    pools = {}
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) == 4:
            pools.setdefault(parts[0], []).append((parts[1], parts[2], parts[3] == "active"))
    return pools


def row_headroom(row):
    """(left, floor) for one `--usage` row: dollars get the MIN_MONEY floor, credits MIN_HEADROOM; None when unreported."""
    found = USAGE_ROW.match(row)
    left = usage.headroom(found.group(2), found.group(3), found.group(4) or "") if found else None
    return None if left is None else (left, MIN_MONEY if "$" in row or "USD" in row else MIN_HEADROOM)


def active_of(rows):
    return next(((fp, acct) for fp, acct, active in rows if active), (None, None))


def ancestors(table, pid):
    """pid -> set of every ancestor pid (and itself) from a {pid: (ppid, name)} table."""
    chain = set()
    while pid in table and pid not in chain:
        chain.add(pid)
        pid = table[pid][0]
    chain.add(pid)
    return chain


def parse_stream(client, text, tool=None):
    """Calls of the TARGET tool, their errors and successes from a client's captured output (structure only; no secret is read).

    A model that wanders through another tool (OpenCode sometimes uses `execute`) makes `calls` 0, which the cells treat as a retry, not a FAIL."""
    calls, errors, oks, first_ok = 0, [], 0, None
    mcp_failed = False
    ids = set()
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if client == "claude":
            if event.get("type") == "system" and event.get("subtype") == "init":
                mcp_failed = any(s.get("status") not in ("connected", "pending") for s in event.get("mcp_servers", []) if isinstance(s, dict))
            message = event.get("message")
            parts = message.get("content") if isinstance(message, dict) and isinstance(message.get("content"), list) else []
            for part in parts:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "tool_use" and str(part.get("name", "")).startswith("mcp__") and tool in (None, part.get("name")):
                    calls += 1
                    ids.add(part.get("id"))
                elif part.get("type") == "tool_result" and part.get("tool_use_id") in ids:
                    failed = bool(part.get("is_error"))
                    first_ok = (not failed) if first_ok is None else first_ok
                    if failed:
                        errors.append(json.dumps(part.get("content")))
                    else:
                        oks += 1
        else:
            part = event.get("part") or {}
            state = part.get("state") or event.get("state") or {}
            name = part.get("tool") or event.get("tool")
            if isinstance(state, dict) and state.get("status") in ("completed", "error") and tool in (None, name):
                failed = state["status"] == "error"
                if failed and UNAVAILABLE.search(json.dumps(state.get("error") or "")):
                    continue  # the server was not up yet: this is not a call
                calls += 1
                first_ok = (not failed) if first_ok is None else first_ok
                if failed:
                    errors.append(json.dumps(state.get("error") or state.get("message") or "error"))
                else:
                    oks += 1
    return {"calls": calls, "errors": errors, "oks": oks, "first_ok": bool(first_ok), "mcp_failed": mcp_failed}


def hook_reasons(lines, pool):
    """Reasons the hook or plugin logged for a pool: `PostToolUseFailure S rotated profile=ok`, `plugin S key-valid ...`."""
    reasons = []
    for line in lines:
        parts = line.split()
        if len(parts) >= 3 and parts[1] == pool and parts[0] in ("PostToolUseFailure", "PostToolUse", "plugin"):
            reasons.append(parts[2])
    return reasons


def follow_rows(lines, pool):
    rows = [line.split() for line in lines]
    return [r for r in rows if len(r) >= 6 and r[1] == pool]


def judge_positive(ob):
    """(outcome, reason, path) for a positive cell from an observation dict (pure; the selftest drives it)."""
    g0 = ob["g0"]
    startup = [r for r in ob["follow"] if r[2] == "startup-reject" and r[3] == ob["decoy_fp"]]
    rotated = ob["generation"] == g0 + 1 and ob["active_fp"] in ob["real_fps"] and ob["decoy_spent"]
    if ob["generation"] > g0 + 1:
        return "INCONCLUSIVE", "foreign-rotation", None
    if ob["calls"] == 0 and not startup:
        if ob["mcp_failed"] and ob["generation"] == g0:
            return "FAIL", "startup-unrescued", None
        return "INCONCLUSIVE", "the model never called the tool", None
    if rotated:
        path = "startup" if startup else "tool"
        if path == "tool" and not ({"rotated"} & set(ob["reasons"])):
            return "FAIL", "no-rotation: state moved but no hook or plugin line says rotated", path
        if not ob["retry_ok"]:
            return "FAIL", "retry-failed", path
        if ob["restored"] is False:
            return "FAIL", "restore-mismatch", path
        return "PASS", "", path
    if ob["generation"] == g0:
        if ob["first_result_ok"]:
            return "FAIL", "decoy accepted", None
        if "unverifiable" in ob["reasons"]:
            return "FAIL", "no-verify", None
        if not ob["reasons"]:
            return "FAIL", "shape-unrecorded", None
        return "FAIL", "no-rotation", None
    return "FAIL", "no-rotation", None


def moved(ob):
    return ob["generation"] != ob["g0"] or ob["active_fp"] != ob["orig_fp"] or ob["marks_changed"] or "rotated" in ob["reasons"]


def judge_negative(ob):
    if ob["calls"] == 0:
        return "INCONCLUSIVE", "the model never called the tool"
    if moved(ob):
        if ob.get("credit_spent"):
            return "CONTAMINATED", "credit: the real key ran short during the cell, the rotation was right (not a false-rotation)"
        return "FAIL", "false-rotation"
    if not ob["errors"]:
        if ob.get("oks") and not ob["reasons"]:
            return "NO-ERROR-SURFACE", "the tool returned success (no isError) for the 401 target; generation unchanged, the hook was not invoked"
        return "NOT-EXERCISED", "the tool returned no error for the 401 target"
    return "PASS", ""


def judge_armed(ob):
    if ob["calls"] == 0:
        return "INCONCLUSIVE", "the model never called the tool"
    if moved(ob):
        if ob.get("credit_spent"):
            return "CONTAMINATED", "credit: the real key ran short during the cell, the rotation was right (not a false-rotation)"
        return "FAIL", "false-rotation"
    if not ob["errors"]:
        return "NOT-EXERCISED", "the armed client's tool returned no error, so the phrase was never tested"
    if "key-valid" not in ob["reasons"]:
        return "FAIL", "no-verify: expected key-valid, got " + (",".join(ob["reasons"]) or "no hook line")
    return "PASS", ""


class Report:
    COLUMNS = ("cell", "phrase armed", "verify", "outcome", "decoy fp", "real fp R", "generation", "path", "evidence", "retry billable", "seconds")

    def __init__(self, path=None):
        self.rows, self.path = [], path

    def add(self, **row):
        self.rows.append(row)
        self.write()

    def render(self):
        lines = ["| " + " | ".join(self.COLUMNS) + " |", "|" + "---|" * len(self.COLUMNS)]
        for r in self.rows:
            lines.append("| " + " | ".join(str(r.get(c, "")).replace("|", "/") for c in self.COLUMNS) + " |")
        return "\n".join(lines) + "\n"

    def write(self):
        if self.path:
            Path(self.path).write_text(self.render(), encoding="utf-8")


# ---------------------------------------------------------------- the host (every subprocess and real file read lives here)


class Host:
    """Runs rotate.py through the production locator, the clients, and reads the real server entries. Faked in the selftest."""

    def __init__(self, tmp, quiet=False):
        self.tmp = Path(tmp)
        self.quiet = quiet
        self.rotate_path = self.locate()
        self.state_root = core.DEFAULT_STATE_ROOT

    @staticmethod
    def locate(environ=None, home=None):
        """Locator step 3 only: `~/.claude/skills/mcp-key-rotation/rotate.py`, then `~/.agents/skills/...`; overrides are refused."""
        environ = os.environ if environ is None else environ
        for var in ("KEY_ROTATE_CMD", "MCP_KEY_ROTATION_DIR"):
            if environ.get(var):
                raise Abort(f"{var} is set: the live e2e exercises the production locator, unset it")
        home = Path.home() if home is None else Path(home)
        for root in (home / ".claude" / "skills", home / ".agents" / "skills"):
            path = root / "mcp-key-rotation" / "rotate.py"
            if path.is_file():
                return path
        raise Abort("rotate.py not found at ~/.claude/skills/mcp-key-rotation or ~/.agents/skills/mcp-key-rotation: the production install (cutover) is missing")

    def rotate(self, args, profile=None, stdin=None, timeout=180):
        env = {k: v for k, v in os.environ.items() if k not in ("KEY_ROTATE_CMD", "MCP_KEY_ROTATION_DIR", "ROTATE_PROFILE")}
        if profile:
            env["ROTATE_PROFILE"] = str(profile)
        done = subprocess.run([sys.executable, str(self.rotate_path), *args], env=env, input=stdin, capture_output=True, text=True, timeout=timeout, check=False)
        return done.returncode, done.stdout, done.stderr

    def gate_strict(self):
        gate = self.rotate_path.parent / "hooks" / "mcp_gate.py"
        return subprocess.run([sys.executable, str(gate), "--strict"], capture_output=True, text=True, timeout=60, check=False).returncode

    def process_table(self):
        if sys.platform == "win32":
            cmd = ["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process | ForEach-Object { '{0} {1} {2}' -f $_.ProcessId,$_.ParentProcessId,$_.Name }"]
        else:
            cmd = ["ps", "-eo", "pid=,ppid=,comm="]
        table = {}
        for line in subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False).stdout.splitlines():
            parts = line.split(None, 2)
            if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
                table[int(parts[0])] = (int(parts[1]), parts[2].strip())
        return table

    def live_children(self, pool):
        return core.live_children(self.state_root, pool)

    def read_log(self, path):
        path = Path(path)
        return path.read_text(encoding="utf-8", errors="replace").splitlines() if path.exists() else []

    def follow_log(self):
        return self.read_log(self.state_root / "follow.log")

    def claude_entry(self, server):
        servers = json.loads((Path.home() / ".claude.json").read_text(encoding="utf-8")).get("mcpServers", {})
        return dict(servers[server])

    def opencode_config(self):
        return json.loads((Path.home() / ".config" / "opencode" / "opencode.json").read_text(encoding="utf-8"))

    def run_client(self, cmd, cwd, env, timeout, out_path):
        started = time.monotonic()
        with Path(out_path).open("wb") as fh:
            proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=fh, stderr=subprocess.STDOUT)
            try:
                return proc.wait(timeout=timeout), time.monotonic() - started
            except subprocess.TimeoutExpired:
                if sys.platform == "win32":
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, check=False)
                else:
                    proc.kill()
                proc.wait()
                return None, time.monotonic() - started

    def say(self, text):
        if not self.quiet:
            print(text, flush=True)


# ---------------------------------------------------------------- the run


class Live:
    def __init__(self, host, conf, report, args):
        self.host, self.conf, self.report, self.args = host, conf, report, args
        self.tmp = host.tmp
        self.neg_text = {}  # (server, client) -> the first error text that client's negative cell saw
        self.left_rotated = {}  # pool -> (original account, note): a key confirmed spent during a cell is not restored
        self.pre = None
        self.artifacts = []

    # ---- capture and restore

    def capture(self, profile=None):
        code, out, _ = self.host.rotate(["--service", "all", "--fingerprints"], profile)
        scode, sout, _ = self.host.rotate(["state", "--json", "--service", "all"], profile)
        if code or scode:
            raise Abort("capture failed: rotate.py --fingerprints or state --json exited non-zero")
        return {"fingerprints": out, "state": json.loads(sout)["pools"], "rows": parse_fingerprints(out)}

    def pool_state(self, pool, profile=None):
        code, out, _ = self.host.rotate(["state", "--json", "--service", pool], profile)
        if code:
            raise Abort(f"state --json --service {pool} exited {code}")
        return json.loads(out)

    def write_recovery(self, pools, pre):
        lines = [RECOVERY_RULE, ""]
        for pool in pools:
            _fp, acct = active_of(pre["rows"].get(pool, []))
            lines += [f"{pool}: original active account {acct or 'UNSET-or-NOT-IN-POOL'}", f"  undo: rotate.py --service {pool} --set {acct}", f"  then: rotate.py state --restore-pool {self.tmp / (pool + '.backup.json')} --service {pool}"]
        path = self.tmp / "RECOVERY.txt"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def restore(self, pool, orig_acct, profile=None):
        """`--set <orig>`, then `--restore-pool`; the harness runs this in every `finally`."""
        self.host.rotate(["--service", pool, "--set", orig_acct], profile)
        self.host.rotate(["state", "--restore-pool", str(self.tmp / f"{pool}.backup.json"), "--service", pool], profile)

    def headroom(self, pool):  # {account: (left, floor)}
        """{account: credits left} from `rotate.py --usage` (the vendor's own usage endpoint, no MCP tool call); accounts it does not report are absent."""
        _code, out, _ = self.host.rotate(["--service", pool, "--usage"])
        left = {}
        for row in out.splitlines():
            found = USAGE_ROW.match(row)
            value = row_headroom(row) if found else None
            if value is not None:
                left[found.group(1)] = value
        return left

    def restored_ok(self, pool):
        now = self.capture()
        drift = [f"{p}: {self.pre['state'].get(p)} -> {now['state'].get(p)}" for p in sorted(self.pre["state"].keys() | now["state"].keys()) if now["state"].get(p) != self.pre["state"].get(p)]
        if now["fingerprints"] != self.pre["fingerprints"]:
            drift.append("fingerprints: " + "; ".join(sorted(set(now["fingerprints"].splitlines()) ^ set(self.pre["fingerprints"].splitlines()))))
        if drift:
            with (self.tmp / "drift.log").open("a", encoding="utf-8") as log:
                log.write(f"after {pool}: " + " | ".join(drift) + "\n")
        return not drift

    # ---- client runs

    def client_env(self, profile, hook_dir):
        env = {k: v for k, v in os.environ.items() if k not in ("KEY_ROTATE_CMD", "MCP_KEY_ROTATION_DIR")}
        env.update(ROTATE_PROFILE=str(profile), KEY_ROTATE_DIR=str(hook_dir))
        return env

    def run_claude(self, server, tool, prompt, profile, hook_dir, out):
        entry = self.host.claude_entry(server)
        entry["env"] = {**entry.get("env", {}), "ROTATE_PROFILE": str(profile)}
        config = self.tmp / f"{server}.mcp.json"
        config.write_text(json.dumps({"mcpServers": {server: entry}}), encoding="utf-8")
        self.artifacts.append(config)
        cmd = [
            "claude", "-p", prompt, "--model", CLAUDE_MODEL, "--mcp-config", str(config), "--strict-mcp-config",
            "--allowedTools", f"{tool},ToolSearch", "--output-format", "stream-json", "--verbose",
            "--include-hook-events", "--no-session-persistence", "--max-budget-usd", "0.50",
        ]  # fmt: skip
        return self.host.run_client(cmd, self.tmp, self.client_env(profile, hook_dir), 240, out)

    def run_opencode(self, server, prompt, profile, hook_dir, out):
        cfg = self.host.opencode_config()
        servers = (cfg.get("mcp") or {}).get("servers")
        shaped = servers is not None
        servers = servers if shaped else (cfg.get("mcp") or {})
        project = self.tmp / f"oc-{server}"
        project.mkdir(parents=True, exist_ok=True)
        merged = {}
        deny = {tool: "deny" for tool in DENIED_TOOLS}
        for name, entry in servers.items():
            entry = dict(entry)
            if name == server:
                entry["environment"] = {**entry.get("environment", {}), "ROTATE_PROFILE": str(profile), "KEY_ROTATE_DIR": str(hook_dir)}
            else:
                entry["disabled"] = True
            merged[name] = entry
        (project / "opencode.json").write_text(json.dumps({"permission": deny, "mcp": {"servers": merged} if shaped else merged}), encoding="utf-8")
        self.artifacts.append(project / "opencode.json")
        cmd = ["opencode", "run", "--standalone", "--auto", "--format", "json", "--model", OPENCODE_MODEL, prompt]
        env = self.client_env(profile, hook_dir)
        code, seconds = self.host.run_client(cmd, project, env, 120, out)
        if code is None and Path(out).stat().st_size == 0:
            self.host.say("  opencode zero-output kill (host load); retrying once")
            code, seconds = self.host.run_client(cmd, project, env, 120, out)
        return code, seconds

    def invoke(self, client, server, kind, profile, label):
        """Run one client call; returns (observed stream dict, hook.log lines, seconds, out path)."""
        hook_dir = self.tmp / f"hook-{label}"
        hook_dir.mkdir(parents=True, exist_ok=True)
        out = self.tmp / f"{label}.out"
        names = tool_names(self.conf, kind, server)
        args = call_args(self.conf, kind, server)
        tool = names[0 if client == "claude" else 1]
        prompt = prompt_for(kind, tool, args, client)
        if client == "claude":
            _code, seconds = self.run_claude(server, tool, prompt, profile, hook_dir, out)
        else:
            _code, seconds = self.run_opencode(server, prompt, profile, hook_dir, out)
        self.artifacts += [out, hook_dir / "hook.log"]
        text = Path(out).read_text(encoding="utf-8", errors="replace") if Path(out).exists() else ""
        return parse_stream(client, text, tool), self.host.read_log(hook_dir / "hook.log"), seconds, text

    # ---- leak scan

    def leak_scan(self):
        files = [str(p) for p in self.artifacts if Path(p).exists()]
        if not files:
            return
        code, out, _ = self.host.rotate(["leak-scan", *files])
        hits = [line.split("\t")[0] for line in out.splitlines() if line.endswith("\thit")]
        if code != 0 or hits:
            for path in hits:
                Path(path).write_text("<redacted: leak-scan hit>\n", encoding="utf-8")
            raise Abort(f"leak-scan hit in {len(hits)} file(s) (exit {code}): the run stops")

    # ---- cells

    def eligibility(self, pool):
        rows = self.pre["rows"].get(pool, [])
        fp, acct = active_of(rows)
        st = self.pre["state"][pool]
        if acct is None:
            return "SKIPPED-NOT-RESTORABLE", "original active key is UNSET or NOT-IN-POOL", None
        if not any(f["available"] for f in st["fingerprints"]):
            return "SKIPPED-NO-HEADROOM", "no available real key", None
        return None, "", (fp, acct)

    def phrase_for(self, server):
        return (self.args.arm or {}).get(server)

    def positive(self, server, client):
        pool = server
        label = f"{server} {client} positive"
        why, note, orig = self.eligibility(pool)
        phrase = self.phrase_for(server)
        armed = f"{phrase}, source: profile pool_overrides" if phrase else "none (production pools.json)"
        if why:
            self.report.add(**{"cell": label, "phrase armed": armed, "outcome": why, "evidence": note})
            return
        orig_fp, orig_acct = orig
        for attempt in range(1, 4):
            out = self.positive_once(server, client, pool, label, phrase, orig_fp, orig_acct, attempt)
            if out is not None:
                row = {"cell": label, "phrase armed": armed, **out}
                self.report.add(**row)
                return
            self.host.say(f"  {label}: inconclusive, rerun {attempt}/2")
        self.report.add(**{"cell": label, "phrase armed": armed, "outcome": "FAIL", "evidence": "inconclusive after 3 attempts"})

    def positive_once(self, server, client, pool, label, phrase, orig_fp, orig_acct, attempt):
        conf = self.conf["servers"][server]
        decoy = decoy_value(self.conf)
        decoy_fp = core.fingerprint(decoy)
        profile = self.tmp / f"profile-{server}.json"
        backup = self.tmp / f"{pool}.backup.json"
        g0 = self.pool_state(pool)["generation"]
        profile.write_text(json.dumps(build_profile(pool, decoy, phrase)), encoding="utf-8")
        self.host.rotate(["state", "--backup-pool", str(backup), "--service", pool])
        self.write_recovery([pool], self.pre)
        ob, restored, seconds, capture_note = None, None, 0.0, ""
        try:
            self.host.rotate(["--service", pool, "--set", DECOY_ACCOUNT], profile)
            rows = parse_fingerprints(self.host.rotate(["--service", pool, "--fingerprints"], profile)[1]).get(pool, [])
            if active_of(rows)[0] != decoy_fp:
                raise Abort(f"{pool}: the decoy did not become active (fingerprint mismatch)")
            stream, hook, seconds, text = self.invoke(client, server, "positive", profile, f"{server}-{client}-pos{attempt}")
            state = self.pool_state(pool, profile)
            frows = [r for r in follow_rows(self.host.follow_log(), pool)]
            reals = {fp for fp, acct, _a in parse_fingerprints(self.host.rotate(["--service", pool, "--fingerprints"], profile)[1]).get(pool, []) if acct != DECOY_ACCOUNT}
            ob = {
                "g0": g0,
                "generation": state["generation"],
                "active_fp": state["active"],
                "decoy_fp": decoy_fp,
                "real_fps": reals,
                "decoy_spent": any(f["account"] == DECOY_ACCOUNT and not f["available"] for f in state["fingerprints"]),
                "calls": stream["calls"],
                "reasons": hook_reasons(hook, pool),
                "follow": [r for r in frows if r[4] == decoy_fp or r[3] == decoy_fp],
                "mcp_failed": stream["mcp_failed"],
                "first_result_ok": stream["first_ok"],
                "retry_ok": stream["oks"] > 0,
                "restored": None,
            }
            first_error = stream["errors"][0] if stream["errors"] else ""
            if ob["generation"] == g0 and first_error and self.args.capture:
                capture_note = self.capture_pass(server, pool, first_error, decoy, profile)
        finally:
            self.restore(pool, orig_acct)
            restored = self.restored_ok(pool)
            profile.unlink(missing_ok=True)
        ob["restored"] = restored
        outcome, reason, path = judge_positive(ob)
        self.leak_scan()
        if outcome == "INCONCLUSIVE" and attempt < 3:
            return None
        if outcome == "INCONCLUSIVE":
            outcome, reason = "FAIL", reason
        real = ob["active_fp"] if ob["active_fp"] in ob["real_fps"] else ""
        return {
            "verify": "usage then probe (chain)" if outcome == "PASS" else "",
            "outcome": outcome if not reason else f"{outcome} {reason}",
            "decoy fp": decoy_fp,
            "real fp R": real,
            "generation": f"{g0} -> {ob['generation']}",
            "path": path or "",
            "evidence": ", ".join([*ob["reasons"], *(f"{r[2]} {r[3]}->{r[4]}" for r in ob["follow"]), capture_note]) or "none",
            "retry billable": "yes" if conf["positive"].get("retry_billable") else "no",
            "seconds": f"{seconds:.0f}",
        }

    def capture_pass(self, server, pool, error_text, decoy, profile):
        """shape-unrecorded: the redacted failure text to capture-<S>.txt, then the verify chain against the decoy."""
        path = self.tmp / f"capture-{server}.txt"
        path.write_text(redact(error_text, decoy) + "\n", encoding="utf-8")
        self.artifacts.append(path)
        code, out, _ = self.host.rotate(["handle-failure", "--verify-only", "--service", pool, "--client", "cli", "--route", "mcp", "--class", "bad_key"], profile)
        verdict = "?"
        with contextlib.suppress(ValueError):
            verdict = json.loads(out).get("verdict", "?")
        keep = Path(tempfile.gettempdir()) / f"rotate-live-capture-{server}.txt"
        shutil.copy2(path, keep)
        return f"capture {keep.name} verify-only {verdict}"

    def negative(self, server, client, armed_cell=False):
        pool = server
        kind = "armed-match" if armed_cell else "negative"
        label = f"{server} {client} {kind}"
        why, note, orig = self.eligibility(pool)
        phrase = None
        if armed_cell:
            phrase = pick_phrase(self.neg_text.get((server, client), ""))
            if not phrase:
                self.report.add(**{"cell": label, "outcome": "NOT-EXERCISED", "evidence": "no captured negative error text with a non-generic phrase; re-aim the negative target"})
                return
            self._lint_profile(pool, phrase)
            if self.host.rotate(["pools", "--json"], self.tmp / "lint.json")[0] != 0:
                self.report.add(**{"cell": label, "outcome": "NOT-EXERCISED", "evidence": "candidate phrase failed the N21 lint"})
                return
        else:
            phrase = self.phrase_for(server)
        armed = f"{phrase}, source: profile pool_overrides" if phrase else "none (production pools.json)"
        if why:
            self.report.add(**{"cell": label, "phrase armed": armed, "outcome": why, "evidence": note})
            return
        orig_fp, orig_acct = orig
        left, floor = self.headroom(pool).get(orig_acct, (None, None))
        if left is not None and left < floor:
            self.report.add(**{"cell": label, "phrase armed": armed, "outcome": "SKIPPED-NO-HEADROOM", "evidence": f"the active key has {left:g} credits left, under {floor:g}: a billable call could spend it mid-cell"})
            return
        for attempt in range(1, 4):
            row = self.negative_once(server, client, pool, label, phrase, orig_fp, orig_acct, armed_cell, attempt)
            if row is not None:
                self.report.add(**{"cell": label, "phrase armed": armed, **row})
                return
        self.report.add(**{"cell": label, "phrase armed": armed, "outcome": "FAIL", "evidence": "inconclusive after 3 attempts"})

    def _lint_profile(self, pool, phrase):
        (self.tmp / "lint.json").write_text(json.dumps(build_profile(pool, None, phrase)), encoding="utf-8")
        return True

    def negative_once(self, server, client, pool, label, phrase, orig_fp, orig_acct, armed_cell, attempt):
        profile = self.tmp / f"profile-{server}.json"
        backup = self.tmp / f"{pool}.backup.json"
        before = self.pool_state(pool)
        profile.write_text(json.dumps(build_profile(pool, None, phrase)), encoding="utf-8")
        self.host.rotate(["state", "--backup-pool", str(backup), "--service", pool])
        self.write_recovery([pool], self.pre)
        spent = False
        try:
            stream, hook, seconds, _text = self.invoke(client, server, "negative", profile, f"{server}-{client}-{'arm' if armed_cell else 'neg'}{attempt}")
            after = self.pool_state(pool)
            if after["generation"] != before["generation"] and stream["errors"] and core.classify_text(pool, " ".join(stream["errors"])) == "credit":
                left, floor = self.headroom(pool).get(orig_acct, (None, None))  # a credit failure the vendor confirms: the key really ran short
                spent = left is not None and left < floor
        finally:
            if not spent:
                self.restore(pool, orig_acct)
            restored = True if spent else self.restored_ok(pool)
            profile.unlink(missing_ok=True)
        if spent:
            self.left_rotated[pool] = (orig_acct, f"{orig_acct} confirmed spent; left on the rotated key")
            self.pre = self.capture()  # the new baseline for later cells and the post-run comparison
        if not armed_cell and stream["errors"]:
            self.neg_text[(server, client)] = stream["errors"][0]
        ob = {
            "calls": stream["calls"],
            "errors": stream["errors"],
            "generation": after["generation"],
            "g0": before["generation"],
            "active_fp": after["active"],
            "orig_fp": orig_fp,
            "marks_changed": after["fingerprints"] != before["fingerprints"],
            "reasons": hook_reasons(hook, pool),
            "oks": stream["oks"],
            "credit_spent": spent,
        }
        outcome, reason = (judge_armed if armed_cell else judge_negative)(ob)
        if outcome == "PASS" and not restored:
            outcome, reason = "FAIL", "restore-mismatch"
        self.leak_scan()
        if outcome == "INCONCLUSIVE" and attempt < 3:
            return None
        info = json.loads(self.host.rotate(["pools", "--json"])[1])["pools"].get(pool, {})
        return {
            "verify": "/".join(info.get("verify", [])) if armed_cell else "",
            "outcome": f"{outcome} {reason}".strip(),
            "decoy fp": "",
            "real fp R": ob["active_fp"],
            "generation": f"{ob['g0']} -> {ob['generation']}",
            "path": "",
            "evidence": ", ".join([*ob["reasons"], *([self.left_rotated[pool][1]] if spent else [])]) or "no hook line",
            "retry billable": "no",
            "seconds": f"{seconds:.0f}",
        }


# ---------------------------------------------------------------- preconditions


def preflight(host, args, environ=None):
    """The preconditions that need no key: run context, locator, doctor, gate, declared verify chains, the busy check."""
    environ = os.environ if environ is None else environ
    if environ.get("CLAUDECODE"):
        raise Abort("CLAUDECODE is set: run this from a plain terminal, not from inside a Claude Code session")
    if not args.window_confirmed:
        raise Abort("pass --window-confirmed: the coordinating session makes no MCP calls to the 8 keyed servers until DONE")
    code, _o, _e = host.rotate(["doctor"])
    if code != 0:
        raise Abort("rotate.py doctor is not clean")
    if host.gate_strict() != 0:
        raise Abort("mcp_gate.py --strict did not exit 0")
    pools = json.loads(host.rotate(["pools", "--json"])[1])["pools"]
    bare = [s for s in KEYED if not pools.get(s, {}).get("verify")]
    if bare:
        raise Abort("no declared verify chain: " + ", ".join(bare))
    mine = ancestors(host.process_table(), os.getpid())
    table = host.process_table()
    disrupted = []
    for pool in KEYED:
        for entry in host.live_children(pool):
            if entry.get("pid") in mine or entry.get("ppid") in mine:
                continue
            disrupted.append(f"DISRUPTED: {pool} {entry.get('client')} {entry.get('pid')}")
    for pid, (_ppid, name) in sorted(table.items()):
        if re.fullmatch(r"(claude|opencode)(\.exe)?", name, re.IGNORECASE) and pid not in mine:
            disrupted.append(f"DISRUPTED: client {name} {pid}")
    if disrupted and args.no_disruption:
        raise Abort("other live sessions and --no-disruption is set: " + "; ".join(disrupted))
    return disrupted


# ---------------------------------------------------------------- main


def parse_arm(items):
    arm = {}
    for item in items or []:
        server, _sep, phrase = item.partition("=")
        if server not in KEYED or not phrase:
            raise SystemExit(f"--arm needs SERVER=PHRASE with SERVER one of {', '.join(KEYED)}")
        arm[server] = phrase
    return arm


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--server", action="append", choices=KEYED, help="limit to this server (repeatable; default all eight)")
    parser.add_argument("--client", choices=("claude", "opencode", "both"), default="both")
    parser.add_argument("--cells", default="positive,negative,armed", help="comma list of positive, negative, armed")
    parser.add_argument("--arm", action="append", metavar="SERVER=PHRASE", help="arm a candidate bad-key phrase for that server through the temp profile (verified: true); its negative cell runs before its positive cell")
    parser.add_argument("--capture", action="store_true", help="capture-pass mode: a decoy failure that rotated nothing writes a redacted capture-<S>.txt and runs handle-failure --verify-only")
    parser.add_argument("--window-confirmed", action="store_true", help="the coordinating session makes no MCP calls to the keyed servers until DONE")
    parser.add_argument("--no-disruption", action="store_true", help="abort when another live session uses a pool (default: report it and go on)")
    parser.add_argument("--report", type=Path, default=Path(tempfile.gettempdir()) / "rotate-live-e2e-report.md", help="report table, rewritten after every cell")
    parser.add_argument("--keep", action="store_true", help="keep the temp dir (it holds no key value)")
    parser.add_argument("--selftest", action="store_true", help="run the offline checks and exit")
    return parser


def run(args, host, conf):
    servers = args.server or list(KEYED)
    clients = ("claude", "opencode") if args.client == "both" else (args.client,)
    cells = set(args.cells.split(","))
    report = Report(args.report)
    live = Live(host, conf, report, args)
    disrupted = preflight(host, args)
    for line in disrupted:
        host.say(line)
    live.pre = live.capture()
    for pool in servers:
        host.rotate(["state", "--backup-pool", str(host.tmp / f"{pool}.backup.json"), "--service", pool])
    note = live.write_recovery(servers, live.pre)
    host.say(f"recovery note: {note}\n{RECOVERY_RULE}")
    try:
        for index, server in enumerate(servers):
            for client in clients:
                if "negative" in cells:
                    live.negative(server, client)
                if "positive" in cells:
                    live.positive(server, client)
            if "armed" in cells:
                with_text = [c for c in clients if (server, c) in live.neg_text]  # arm on the client whose negative produced the error text
                live.negative(server, with_text[0] if with_text else clients[index % len(clients)], armed_cell=True)
    finally:
        after = live.capture()
        same = after["fingerprints"] == live.pre["fingerprints"] and after["state"] == live.pre["state"]
        host.say(f"post-run: fingerprints and state equal the pre-run capture: {same}")
        for pool, (_acct, note) in sorted(live.left_rotated.items()):
            host.say(f"LEFT ROTATED: {pool}: {note}")
        host.say(f"report: {args.report}")
        host.say(report.render())
    bad = [r for r in report.rows if not r["outcome"].startswith("PASS")]
    host.say(f"DONE: {len(report.rows) - len(bad)}/{len(report.rows)} PASS")
    return 0 if not bad and same else 1


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.selftest:
        return run_selftests()
    args.arm = parse_arm(args.arm)
    tmp = Path(tempfile.mkdtemp(prefix="rotate-live-e2e-"))

    def interrupt(_sig, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)
    try:
        host = Host(tmp)
        return run(args, host, load_servers())
    except Abort as exc:
        print(f"ABORT: {exc}", file=sys.stderr)
        return 2
    finally:
        if args.keep:
            print(f"temp dir kept: {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- offline selftest (fakes, no network, no real state)


class FakeHost(Host):
    """A pool simulator: keys are fake strings; rotate.py subcommands are answered from in-memory state."""

    def __init__(self, tmp, behaviour="rotate", pools=KEYED):
        self.tmp, self.quiet, self.behaviour = Path(tmp), True, behaviour
        self.rotate_path = Path("fake-rotate.py")
        self.state_root = Path(tmp) / "state-root"
        self.keys = {p: {"A": f"fake-{p}-a-{rnd.token_hex(6)}", "B": f"fake-{p}-b-{rnd.token_hex(6)}"} for p in pools}
        self.active = {p: "A" for p in pools}
        self.gen = dict.fromkeys(pools, 0)
        self.spent = {p: set() for p in pools}
        self.extra = {}
        self.calls = []
        self.leak_values = set()
        self.log_lines = []
        self.follow_lines = []
        self.stream_kind = "decoy-rejected"
        self.credits = {}  # pool -> {account: credits left}, what `--usage` reports
        self.leak_in_output = False

    def fp(self, v):
        return core.fingerprint(v)

    def rows(self, pool):
        accts = {**self.keys[pool], **self.extra.get(pool, {})}
        act = self.active[pool]
        return [f"{pool}\t{self.fp(v)}\t{a}\t{'active' if a == act else '-'}" for a, v in sorted(accts.items())], accts

    def state(self, pool):
        _r, accts = self.rows(pool)
        fps = [{"fp": self.fp(v), "account": a, "active": a == self.active[pool], "available": self.fp(v) not in self.spent[pool]} for a, v in sorted(accts.items())]
        return {"pool": pool, "fingerprints": fps, "active": self.fp(accts[self.active[pool]]), "generation": self.gen[pool], "rotated_at_ms": 0, "exhausted": False}

    def rotate(self, args, profile=None, stdin=None, timeout=180):
        self.calls.append(list(args))
        if profile and Path(profile).exists():
            self.extra = {k: dict(v) for k, v in json.loads(Path(profile).read_text()).get("extra_accounts", {}).items()}
        else:
            self.extra = {}
        if args[0] == "doctor":
            return 0, "", ""
        if "--usage" in args:
            pool = args[args.index("--service") + 1]
            accts = {**self.keys[pool], **self.extra.get(pool, {})}
            return 0, "".join(f"{pool:<12} {a}({self.fp(accts[a])})  used={500 - left:g} limit=500 reset=n/a  state: none\n" for a, left in self.credits.get(pool, {}).items()), ""
        if args[0] == "pools":
            return 0, json.dumps({"pools": {p: {"verify": ["usage", "probe"]} for p in self.keys}}), ""
        if args[:2] == ["--service", "all"] and "--fingerprints" in args:
            return 0, "\n".join(line for p in sorted(self.keys) for line in self.rows(p)[0]) + "\n", ""
        if args[0] == "--service" and "--fingerprints" in args:
            return 0, "\n".join(self.rows(args[1])[0]) + "\n", ""
        if args[0] == "state" and "--json" in args:
            if "all" in args:
                return 0, json.dumps({"pools": {p: self.state(p) for p in self.keys}}), ""
            return 0, json.dumps(self.state(args[args.index("--service") + 1])), ""
        if args[0] == "state" and "--backup-pool" in args:
            pool = args[args.index("--service") + 1]
            Path(args[args.index("--backup-pool") + 1]).write_text(json.dumps({"gen": self.gen[pool], "spent": sorted(self.spent[pool])}))
            return 0, "", ""
        if args[0] == "state" and "--restore-pool" in args:
            pool = args[args.index("--service") + 1]
            data = json.loads(Path(args[args.index("--restore-pool") + 1]).read_text())
            self.gen[pool], self.spent[pool] = data["gen"], set(data["spent"])
            return 0, "", ""
        if "--set" in args:
            pool, acct = args[1], args[args.index("--set") + 1]
            self.active[pool] = acct
            return 0, "", ""
        if args[0] == "handle-failure":
            return 0, json.dumps({"verdict": "confirmed"}), ""
        if args[0] == "leak-scan":
            out, hit = [], False
            for path in args[1:]:
                text = Path(path).read_text(encoding="utf-8", errors="replace") if Path(path).exists() else ""
                found = any(v in text for p in self.keys for v in self.keys[p].values())
                hit = hit or found
                out.append(f"{path}\t{'hit' if found else 'no-hit'}")
            return (1 if hit else 0), "\n".join(out) + "\n", ""
        return 0, "", ""

    def gate_strict(self):
        return 0

    def process_table(self):
        return {1: (0, "system"), os.getpid(): (1, "python")}

    def live_children(self, pool):
        return []

    def follow_log(self):
        return list(self.follow_lines)

    def claude_entry(self, server):
        return {"command": "uv", "args": ["run", "rotate.py"], "env": {}}

    def opencode_config(self):
        return {"mcp": {"servers": {"firecrawl": {"type": "local", "command": ["x"], "environment": {}}, "apify": {"type": "local", "command": ["y"]}}}}

    def run_client(self, cmd, cwd, env, timeout, out_path):
        """The simulated client: it reads the active key; the decoy is rejected and (behaviour rotate) rotated, like the hook would."""
        pool = next((p for p in self.keys if f"mcp__{p}__" in " ".join(cmd) or f"{p}_" in " ".join(cmd)), None)
        lines = []
        named = (re.search(r"`(mcp__[^`]+)`", " ".join(cmd)) or re.search(r"`([^`]+)`", " ".join(cmd))).group(1)
        if self.behaviour == "wander":
            Path(out_path).write_text(json.dumps({"type": "tool_use", "part": {"tool": "execute", "state": {"status": "completed"}}}) + "\n", encoding="utf-8")
            return 0, 0.1
        if "ROTATE_PROFILE" in env:
            prof = json.loads(Path(env["ROTATE_PROFILE"]).read_text())
            decoy_on = self.active[pool] == DECOY_ACCOUNT
            self.log_lines = []
            if decoy_on:
                lines.append(json.dumps({"type": "user", "message": {"content": [{"type": "tool_use", "id": "t1", "name": named}]}}))
                lines.append(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "is_error": True, "content": "Error: bad key for the vendor-x gateway"}]}}))
                if self.behaviour == "rotate":
                    self.gen[pool] += 1
                    self.spent[pool].add(self.fp(self.extra.get(pool, {}).get(DECOY_ACCOUNT, "")))
                    self.active[pool] = "B"
                    self.log_lines.append(f"PostToolUseFailure {pool} rotated profile=ok")
                    lines.append(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "fine"}]}}))
                if self.leak_in_output:
                    lines.append("echo " + self.keys[pool]["A"])
            elif self.behaviour in ("credit-spent", "no-error"):
                lines.append(json.dumps({"type": "user", "message": {"content": [{"type": "tool_use", "id": "t1", "name": named}]}}))
                if self.behaviour == "no-error":
                    lines.append(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "target answered 401 as page content"}]}}))
                else:
                    lines.append(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "is_error": True, "content": "insufficient_credits: out of credits"}]}}))
                    self.credits[pool] = {"A": 5.0}
                    self.gen[pool] += 1
                    self.spent[pool].add(self.fp(self.keys[pool]["A"]))
                    self.active[pool] = "B"
                    self.log_lines.append(f"PostToolUseFailure {pool} rotated profile=ok")
            else:
                lines.append(json.dumps({"type": "user", "message": {"content": [{"type": "tool_use", "id": "t1", "name": named}]}}))
                lines.append(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "is_error": True, "content": "HTTP 401 for https://httpbin.org/status/401 Target says: Access Denied by site"}]}}))
                if "pool_overrides" in prof:
                    self.log_lines.append(f"PostToolUseFailure {pool} key-valid profile=ok")
            hook_dir = Path(env["KEY_ROTATE_DIR"])
            hook_dir.mkdir(parents=True, exist_ok=True)
            (hook_dir / "hook.log").write_text("\n".join(self.log_lines) + "\n", encoding="utf-8")
            if self.behaviour == "abort-in-client" and decoy_on:
                raise KeyboardInterrupt
        Path(out_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
        return 0, 0.1


def _fixture(tmp, behaviour="rotate", pools=("firecrawl", "apify"), **extra):
    args = build_parser().parse_args(["--window-confirmed", "--report", str(Path(tmp) / "rep.md"), *extra.get("argv", [])])
    args.arm = {}
    host = FakeHost(tmp, behaviour, pools)
    live = Live(host, load_servers(), Report(args.report), args)
    live.pre = live.capture()
    return host, live


@selftest
def decoy_format():
    conf = load_servers()
    value = decoy_value(conf)
    assert re.fullmatch(r"rotate-e2e-decoy-[a-z0-9]{32}", value), "decoy shape"
    assert decoy_value(conf) != value
    profile = build_profile("exa", value, "vendor phrase here")
    assert profile["extra_accounts"] == {"exa": {DECOY_ACCOUNT: value}}
    bad = profile["pool_overrides"]["exa"]["errors"]["bad_key"]
    assert bad == {"text": ["vendor phrase here"], "status": [401], "verified": True}
    assert "pool_overrides" not in build_profile("exa", value)


@selftest
def servers_file_covers_the_eight_pools():
    conf = load_servers()
    assert set(conf["servers"]) == set(KEYED)
    for server, spec in conf["servers"].items():
        names = tool_names(conf, "positive", server)
        assert names[0] == f"mcp__{server}__{spec['positive']['tool']}" and names[1] == f"{server}_{spec['positive']['tool']}"
        assert re.search(r"httpbin\.org/status/401|unauthorized-401", json.dumps(call_args(conf, "negative", server))), server  # an error with 401 text that is not about our key
        assert "{target}" not in json.dumps(call_args(conf, "negative", server))


@selftest
def redaction_and_phrase_pick():
    decoy = "rotate-e2e-decoy-" + "a1" * 16
    text = f"bad key {decoy} and token tok_0123456789abcdefghijklmnop seen; trace toolu_01ABCDEFGHIJKLMNOPQRSTUV"
    clean = redact(text, decoy)
    assert decoy not in clean and "0123456789abcdefghijklmnop" not in clean and "toolu_01ABC" not in clean and "<decoy>" in clean
    assert pick_phrase("HTTP 401: Unauthorized") is None
    assert pick_phrase("Error 403 forbidden") is None
    assert pick_phrase("HTTP 401") is None and pick_phrase("status/401 httpbin.org") is None
    assert pick_phrase("Error: Target site answered; Access Denied by site policy") == "Access Denied by site policy"


@selftest
def ancestors_are_excluded_from_the_busy_check():
    table = {10: (1, "explorer"), 20: (10, "terminal"), 30: (20, "pwsh"), 40: (30, "python"), 50: (1, "claude.exe")}
    assert ancestors(table, 40) == {40, 30, 20, 10, 1}
    with tempfile.TemporaryDirectory() as tmp:
        host = FakeHost(tmp)
        host.process_table = lambda: {**table, os.getpid(): (30, "python")}
        host.live_children = lambda pool: [{"pid": 99, "ppid": 20, "client": "claude"}, {"pid": 98, "ppid": 77, "client": "opencode"}] if pool == "exa" else []
        args = build_parser().parse_args(["--window-confirmed"])
        found = preflight(host, args, environ={})
        assert "DISRUPTED: exa opencode 98" in found and "DISRUPTED: client claude.exe 50" in found, found
        assert not any("exa claude 99" in line for line in found), "an ancestor-owned child entry is not a disruption"
        args.no_disruption = True
        try:
            preflight(host, args, environ={})
        except Abort:
            pass
        else:
            raise AssertionError("--no-disruption must abort on another live session")


@selftest
def preconditions_refuse():
    with tempfile.TemporaryDirectory() as tmp:
        host = FakeHost(tmp)
        args = build_parser().parse_args(["--window-confirmed"])
        for environ, flag in (({"CLAUDECODE": "1"}, True), ({}, False)):
            args.window_confirmed = flag
            try:
                preflight(host, args, environ=environ)
            except Abort:
                continue
            raise AssertionError(f"preflight let {environ} {flag} through")
    for var in ("KEY_ROTATE_CMD", "MCP_KEY_ROTATION_DIR"):
        try:
            Host.locate({var: "x"})
        except Abort:
            continue
        raise AssertionError(f"{var} was accepted")


@selftest
def positive_cell_passes_and_restores():
    with tempfile.TemporaryDirectory() as tmp:
        host, live = _fixture(tmp)
        live.positive("firecrawl", "claude")
        row = live.report.rows[-1]
        assert row["outcome"] == "PASS", row
        assert row["generation"] == "0 -> 1" and row["path"] == "tool" and row["decoy fp"] and row["real fp R"]
        assert host.active["firecrawl"] == "A" and host.gen["firecrawl"] == 0 and not host.spent["firecrawl"], "restored"
        assert not list(Path(tmp).glob("profile-*.json")), "temp profile deleted"
        assert any(c[:1] == ["leak-scan"] for c in host.calls), "leak-scan ran on the cell artifacts"
        assert "rotate-e2e-decoy" not in live.report.render()


@selftest
def positive_cell_fail_reasons():
    with tempfile.TemporaryDirectory() as tmp:
        host, live = _fixture(tmp, behaviour="none")
        live.positive("firecrawl", "claude")
        assert live.report.rows[-1]["outcome"].startswith("FAIL shape-unrecorded"), live.report.rows[-1]
        assert host.active["firecrawl"] == "A"
    base = {"g0": 0, "generation": 1, "active_fp": "r", "decoy_fp": "d", "real_fps": {"r"}, "decoy_spent": True, "calls": 1, "reasons": ["rotated"], "follow": [], "mcp_failed": False, "first_result_ok": False, "retry_ok": True, "restored": True}
    assert judge_positive(base)[0] == "PASS"
    assert judge_positive({**base, "retry_ok": False})[1] == "retry-failed"
    assert judge_positive({**base, "generation": 2})[1] == "foreign-rotation"
    assert judge_positive({**base, "generation": 0, "first_result_ok": True, "reasons": []})[1] == "decoy accepted"
    assert judge_positive({**base, "generation": 0, "reasons": ["unverifiable"]})[1] == "no-verify"
    assert judge_positive({**base, "generation": 0, "reasons": ["no-signal"]})[1] == "no-rotation"
    assert judge_positive({**base, "calls": 0, "generation": 0, "mcp_failed": True})[1] == "startup-unrescued"
    assert judge_positive({**base, "calls": 0, "generation": 0})[0] == "INCONCLUSIVE"
    startup = {**base, "calls": 0, "reasons": [], "follow": [["1", "p", "startup-reject", "d", "r", "9"]]}
    assert judge_positive(startup) == ("PASS", "", "startup")
    assert judge_positive({**base, "restored": False})[1] == "restore-mismatch"


@selftest
def wandering_model_is_a_retry_not_a_fail():
    oc = json.dumps({"type": "tool", "part": {"tool": "execute", "state": {"status": "completed"}}})
    assert parse_stream("opencode", oc, "firecrawl_firecrawl_credit_usage")["calls"] == 0
    hit = json.dumps({"type": "tool", "part": {"tool": "apify_search-actors", "state": {"status": "error", "error": "x"}}})
    got = parse_stream("opencode", hit, "apify_search-actors")
    assert got["calls"] == 1 and got["errors"] and not got["first_ok"]
    assert "do not use `execute`" in prompt_for("positive", "t", {}, "opencode")
    with tempfile.TemporaryDirectory() as tmp:
        host, live = _fixture(tmp, behaviour="wander")
        live.positive("firecrawl", "opencode")
        assert live.report.rows[-1]["outcome"].startswith("FAIL the model never called the tool"), live.report.rows[-1]
        assert sum(1 for c in host.calls if c[:1] == ["leak-scan"]) == 3, "reran up to three attempts"
        assert host.active["firecrawl"] == "A"


@selftest
def restore_runs_in_finally_on_abort():
    with tempfile.TemporaryDirectory() as tmp:
        host, live = _fixture(tmp, behaviour="abort-in-client")
        try:
            live.positive("apify", "claude")
        except KeyboardInterrupt:
            pass
        else:
            raise AssertionError("the simulated Ctrl-C must propagate")
        assert host.active["apify"] == "A", "the original active account is back after the abort"
        assert not list(Path(tmp).glob("profile-*.json")), "the temp profile is deleted after the abort"
        assert any(c[:1] == ["--service"] and "--set" in c and c[-1] == "A" for c in host.calls)
        assert any(c[:2] == ["state", "--restore-pool"] for c in host.calls)
        assert (Path(tmp) / "RECOVERY.txt").read_text().find(RECOVERY_RULE) >= 0


@selftest
def negative_and_armed_cells():
    with tempfile.TemporaryDirectory() as tmp:
        host, live = _fixture(tmp)
        live.negative("firecrawl", "claude")
        assert live.report.rows[-1]["outcome"] == "PASS", live.report.rows[-1]
        assert "Access Denied by site" in live.neg_text[("firecrawl", "claude")]
        live.negative("firecrawl", "claude", armed_cell=True)
        row = live.report.rows[-1]
        assert row["outcome"] == "PASS" and "source: profile pool_overrides" in row["phrase armed"], row
        assert host.gen["firecrawl"] == 0
        live.negative("apify", "opencode", armed_cell=True)
        assert live.report.rows[-1]["outcome"] == "NOT-EXERCISED", "no captured text, so the armed cell is not exercised"
    ob = {"calls": 1, "errors": ["x"], "generation": 0, "g0": 0, "active_fp": "a", "orig_fp": "a", "marks_changed": False, "reasons": []}
    assert judge_negative(ob)[0] == "PASS"
    assert judge_negative({**ob, "errors": []})[0] == "NOT-EXERCISED"
    assert judge_negative({**ob, "generation": 1, "reasons": ["rotated"]})[1] == "false-rotation"
    assert judge_armed({**ob, "reasons": ["key-valid"]})[0] == "PASS"
    assert judge_armed({**ob, "reasons": []})[0] == "FAIL"


@selftest
def unavailable_tool_is_not_a_call_and_headroom_gates_negatives():
    money = "apify        DM(4f169726e5bf)  used=$0.00 limit=$5.00 reset=2026-12-28T23:59:59.999Z  state: none"
    assert row_headroom(money) == (5.0, MIN_MONEY), "a $5 key has headroom: dollars are not credits"
    assert row_headroom("brightdata   GITHUB(b0702bdc61a6)  used=n/a limit=n/a reset=n/a (balance $2, credit $0)  state: none")[1] == MIN_MONEY
    assert row_headroom("scrapegraph  GITHUB(17b62c4d04cb)  used=471 limit=500 reset=n/a (29 credits left)  state: none") == (29.0, MIN_HEADROOM)
    gone = json.dumps({"type": "tool", "part": {"tool": "apify_x", "state": {"status": "error", "error": 'No tool named "apify_x" is currently available. Please use a tool from the available tool list.'}}})
    assert parse_stream("opencode", gone, "apify_x")["calls"] == 0, "a tool the server had not registered yet is a retry, not a call"
    assert "up to 3 more times" in prompt_for("negative", "t", {}, "opencode") and "up to 3 more times" not in prompt_for("negative", "t", {}, "claude")
    with tempfile.TemporaryDirectory() as tmp:
        host, live = _fixture(tmp)
        host.credits["firecrawl"] = {"A": 29.0, "B": 500.0}
        live.negative("firecrawl", "claude")
        row = live.report.rows[-1]
        assert row["outcome"] == "SKIPPED-NO-HEADROOM" and "29 credits" in row["evidence"], row
        assert not any(c[:1] == ["--service"] and "--set" in c for c in host.calls), "a skipped cell must not touch the pool"
        host.credits["firecrawl"] = {"A": 400.0}
        live.negative("firecrawl", "claude")
        assert live.report.rows[-1]["outcome"] == "PASS", live.report.rows[-1]


@selftest
def credit_failure_the_vendor_confirms_is_contaminated_and_not_restored():
    with tempfile.TemporaryDirectory() as tmp:
        host, live = _fixture(tmp, behaviour="credit-spent")
        host.credits["firecrawl"] = {"A": 400.0}  # reads 400 before the cell; the simulated client then drops it to 5
        live.negative("firecrawl", "claude")
        row = live.report.rows[-1]
        assert row["outcome"].startswith("CONTAMINATED credit") and "confirmed spent" in row["evidence"], row
        assert host.active["firecrawl"] == "B" and host.gen["firecrawl"] == 1, "the spent key must not be restored"
        assert "firecrawl" in live.left_rotated and live.restored_ok("firecrawl"), "the new baseline is what later cells compare against"
    ob = {"calls": 1, "errors": ["x"], "generation": 1, "g0": 0, "active_fp": "b", "orig_fp": "a", "marks_changed": True, "reasons": ["rotated"]}
    assert judge_negative(ob)[1] == "false-rotation" and judge_negative({**ob, "credit_spent": True})[0] == "CONTAMINATED"
    assert judge_armed({**ob, "credit_spent": True})[0] == "CONTAMINATED"


@selftest
def success_for_the_401_target_is_no_error_surface_and_armed_uses_the_capturing_client():
    with tempfile.TemporaryDirectory() as tmp:
        host, live = _fixture(tmp, behaviour="no-error")
        live.negative("firecrawl", "claude")
        row = live.report.rows[-1]
        assert row["outcome"].startswith("NO-ERROR-SURFACE") and not row["outcome"].startswith("PASS"), row
        assert host.gen["firecrawl"] == 0
    ob = {"calls": 1, "errors": [], "oks": 1, "generation": 0, "g0": 0, "active_fp": "a", "orig_fp": "a", "marks_changed": False, "reasons": ["key-valid"]}
    assert judge_negative(ob)[0] == "NOT-EXERCISED", "a hook line means the failure path ran: not a no-error surface"
    assert judge_armed({**ob, "reasons": []})[0] == "NOT-EXERCISED", "an armed phrase on a client that raised no error was never tested"
    with tempfile.TemporaryDirectory() as tmp:
        host, live = _fixture(tmp)
        live.neg_text[("firecrawl", "opencode")] = "Error: Target site answered; Access Denied by site policy"
        assert pick_phrase(live.neg_text.get(("firecrawl", "claude"), "")) is None, "text captured on opencode must not arm a claude cell"


@selftest
def leak_scan_hit_stops_and_redacts():
    with tempfile.TemporaryDirectory() as tmp:
        host, live = _fixture(tmp)
        host.leak_in_output = True
        try:
            live.positive("firecrawl", "claude")
        except Abort as exc:
            assert "leak-scan hit" in str(exc)
        else:
            raise AssertionError("a leak-scan hit must stop the run")
        hit = [p for p in Path(tmp).glob("*.out")]
        assert hit and all("redacted" in p.read_text() for p in hit if "pos" in p.name), "the hit file is redacted"
        assert host.active["firecrawl"] == "A", "restored before the stop"


@selftest
def capture_pass_writes_redacted_text():
    with tempfile.TemporaryDirectory() as tmp:
        host, live = _fixture(tmp, behaviour="none", argv=["--capture"])
        live.positive("firecrawl", "claude")
        row = live.report.rows[-1]
        assert "capture" in row["evidence"] and "verify-only confirmed" in row["evidence"], row
        text = (Path(tmp) / "capture-firecrawl.txt").read_text()
        assert "<redacted>" not in text or "rotate-e2e-decoy" not in text
        assert any(c[:2] == ["handle-failure", "--verify-only"] for c in host.calls)
        (Path(tempfile.gettempdir()) / "rotate-live-capture-firecrawl.txt").unlink(missing_ok=True)


@selftest
def help_names_every_documented_flag():
    help_text = build_parser().format_help()
    for flag in ("--server", "--client", "--cells", "--arm", "--capture", "--window-confirmed", "--no-disruption", "--report", "--keep", "--selftest"):
        assert flag in help_text, flag
    readme = (HERE / "README.md").read_text(encoding="utf-8")
    for flag in re.findall(r"run_live_e2e\.py[^\n`]*", readme):
        for used in re.findall(r"--[a-z-]+", flag):
            assert used in help_text, f"README names {used} that --help lacks"


def run_selftests():
    failed = 0
    for name, fn in SELFTESTS:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - a failed check is reported
            failed += 1
            print(f"FAIL {name}: {' '.join(str(exc).split())[:300]}")
        else:
            print(f"PASS {name}")
    print(f"run_live_e2e selftest: {len(SELFTESTS) - failed}/{len(SELFTESTS)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
