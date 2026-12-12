"""DEV harness: the rotation mechanism end to end on the synthetic pool `zzrot` (manual; NOT acceptance).

    uv run web-mcp-routing/rotation/e2e/run_e2e.py [--client claude|opencode|both] [--mode baseline|follow|both] [--no-negative] [--keep]

Everything lives in a temp dir: secrets, profile, file-store active key, keystate, stub logs, configs. Nothing
is installed and no real config is edited. The real `~/.rigor/keystate.json` and the real pools' fingerprints
are hashed before and after: any difference fails the run. Output carries counts, pids, fingerprints and hook
reasons only. It never prints a key, a model reply or a tool result.
"""

import argparse
import hashlib
import json
import os
import secrets as rnd
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent.parent
sys.path.insert(0, str(SKILL))
from rotation import core  # noqa: E402 - liveness of the stub pids (never os.kill on Windows)

ROTATE = SKILL / "rotate.py"
HOOK = SKILL / "hooks" / "key-rotate.mjs"
PLUGIN = SKILL / "hooks" / "opencode-key-rotate.js"
STUB = HERE / "stub_mcp.py"
OPENCODE_MODEL = "alibaba-token-plan/qwen3.8-flash#xhigh"
KEYED = ("apify", "brightdata", "exa", "firecrawl", "scrapegraph", "tavily", "tinyfish", "zenrows")
REAL_STATE = Path.home() / ".rigor" / "keystate.json"
FAILURES = []


def check(label, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'} {label}{(' -- ' + detail) if detail and not ok else ''}", flush=True)
    if not ok:
        FAILURES.append(label)
    return ok


def fp(key):
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def posix(path):
    return str(path).replace("\\", "/")


# ---------------------------------------------------------------- processes


def kill_tree(proc):
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, check=False)
    else:
        proc.kill()


def run_limited(cmd, cwd, env, timeout, out_path):
    """Run with a wall-clock kill of the whole tree; stdout and stderr go to out_path. Returns (exit code or None on kill, seconds)."""
    started = time.monotonic()
    with out_path.open("wb") as fh:
        proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=fh, stderr=subprocess.STDOUT)
        try:
            return proc.wait(timeout=timeout), time.monotonic() - started
        except subprocess.TimeoutExpired:
            kill_tree(proc)
            proc.wait()
            return None, time.monotonic() - started


def rotate(args, env=None):
    clean = {k: v for k, v in (env or os.environ).items() if k != "KEY_ROTATE_CMD"}
    return subprocess.run(["uv", "run", str(ROTATE), *args], env=clean, capture_output=True, text=True, timeout=120, check=False)


# ---------------------------------------------------------------- real-state guard


def real_snapshot():
    digest = hashlib.sha256(REAL_STATE.read_bytes()).hexdigest() if REAL_STATE.exists() else "absent"
    env = {k: v for k, v in os.environ.items() if k not in ("ROTATE_PROFILE", "KEY_ROTATE_CMD")}
    prints = rotate(["--fingerprints", "--service", "all"], env)
    return digest, prints.stdout, prints.returncode


# ---------------------------------------------------------------- fixture


class Fixture:
    """secrets/Zzrot.env with keys A, B, C; profile.json; file-store active key A; exhausted.txt lists A only."""

    def __init__(self, root, name, exhausted="A", follow=False):
        self.follow = follow
        self.dir = root / name
        self.dir.mkdir(parents=True)
        self.keys = {k: f"zz{k.lower()}-{rnd.token_hex(12)}" for k in "ABC"}
        self.fps = {k: fp(v) for k, v in self.keys.items()}
        (self.dir / "secrets").mkdir()
        (self.dir / "secrets" / "Zzrot.env").write_text("".join(f"{k}_ZZROT_API_KEY={v}\n" for k, v in self.keys.items()), encoding="utf-8")
        self.store = self.dir / "active.json"
        self.store.write_text(json.dumps({"ZZROT_API_KEY": self.keys["A"]}), encoding="utf-8")
        self.state = self.dir / "state"
        self.profile = self.dir / "profile.json"
        self.profile.write_text(
            json.dumps(
                {
                    "pools": {
                        "zzrot": {
                            "env": "ZZROT_API_KEY",
                            "pattern": r"^(?P<acct>[A-Z0-9]+)_ZZROT_API_KEY$",
                            "secrets_dir": str(self.dir / "secrets"),
                            "state_root": str(self.state),
                            "store": {"kind": "file", "path": str(self.store)},
                            "errors": {"out_of_credit": ["402"]},
                            "reset": "unknown",
                        }
                    }
                }
            ),
            encoding="utf-8",
        )
        self.logs = self.dir / "stub"
        self.hooklog_dir = self.dir / "hook"
        self.exhausted = self.dir / "exhausted.txt"
        self.set_exhausted(exhausted)
        self.mcp_config = self.dir / "mcp.json"
        self.empty_config = self.dir / "empty.json"
        self.empty_config.write_text('{"mcpServers":{}}', encoding="utf-8")

    def set_exhausted(self, accounts):
        self.exhausted.write_text("\n".join(self.fps[a] for a in accounts) + "\n", encoding="utf-8")

    def server_env(self):
        return {"ROTATE_PROFILE": str(self.profile), "STUB_LOG_DIR": str(self.logs), "STUB_EXHAUSTED": str(self.exhausted), "STUB_MODE": "legacy"}

    def launch(self, client):
        return ["uv", "run", posix(ROTATE), "--service", "zzrot", "--client", client, *(["--follow"] if self.follow else []), "--run", "uv", "run", posix(STUB)]

    def client_env(self):
        """The hook-side variables, exported on the claude or opencode process itself (hooks inherit its environment)."""
        env = dict(os.environ)
        env.update(
            ROTATE_PROFILE=str(self.profile),
            KEY_ROTATE_DIR=str(self.hooklog_dir),
            KEY_ROTATE_MCP_CONFIG=str(self.mcp_config),
            KEY_ROTATE_CMD=json.dumps(["uv", "run", posix(ROTATE)]),
        )
        return env

    def profile_env(self):
        env = {k: v for k, v in os.environ.items() if k != "KEY_ROTATE_CMD"}
        env["ROTATE_PROFILE"] = str(self.profile)
        return env

    def state_json(self):
        out = rotate(["state", "--json", "--service", "zzrot"], self.profile_env())
        return json.loads(out.stdout)

    def fingerprints(self):
        rows = rotate(["--service", "zzrot", "--fingerprints"], self.profile_env()).stdout.strip().splitlines()
        return [row.split("\t") for row in rows]

    def lines(self, log):
        path = self.logs / log
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    def calls(self):
        return [line.split() for line in self.lines("calls.log")]

    def hook_events(self):
        path = self.hooklog_dir / "hook.log"
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    def reset_logs(self):
        for path in (*self.logs.glob("*.log"), self.hooklog_dir / "hook.log"):
            path.unlink(missing_ok=True)


def evidence(fx, label):
    calls = fx.calls()
    state = fx.state_json()
    print(f"  [{label}] calls: " + "; ".join(f"pid={c[1]} fp={c[2]} {c[3]}" for c in calls), flush=True)
    print(f"  [{label}] hook.log: " + " | ".join(fx.hook_events()), flush=True)
    print(f"  [{label}] state: generation={state['generation']} active={state['active']} rotated_at_ms={'set' if state['rotated_at_ms'] else 'unset'} available=" + ",".join(f"{f['account']}:{f['available']}" for f in state["fingerprints"]), flush=True)
    return state


def handshakes(fx, label):
    by_pid = {}
    for line in fx.lines("hs.log"):
        _hs, pid, method, outcome, *_ = line.split()
        by_pid.setdefault(pid, []).append(f"{method}:{outcome}")
    for pid, seq in by_pid.items():
        print(f"  [{label}] hs pid={pid}: " + " > ".join(seq), flush=True)
    return by_pid


# ---------------------------------------------------------------- Claude Code


RUN1 = "Call the zzrot_search tool with query 'rotation probe'. Wait for its result, and only then call it again with query 'rotation probe 2' regardless of the first result (never both in the same step). Then say done and nothing else. Do not call any other tool except to load zzrot_search."
RUN_ONE = "Call the zzrot_search tool once with query 'rotation probe'. Do not retry. Then say done and nothing else."


def claude_files(fx):
    fx.mcp_config.write_text(json.dumps({"mcpServers": {"zzrot": {"command": "uv", "args": fx.launch("claude")[1:], "env": fx.server_env()}}}), encoding="utf-8")
    cmd = f'node "{posix(HOOK)}"'
    hooks = {event: [{"matcher": "mcp__zzrot.*", "hooks": [{"type": "command", "command": cmd}]}] for event in ("PreToolUse", "PostToolUse", "PostToolUseFailure")}
    hooks["SessionStart"] = [{"hooks": [{"type": "command", "command": cmd + " --probe"}]}]
    settings = fx.dir / "settings.json"
    settings.write_text(json.dumps({"hooks": hooks}), encoding="utf-8")
    return settings


def claude_run(fx, name, prompt, mcp_config=None, tools="mcp__zzrot__zzrot_search", budget="0.50"):
    out = fx.dir / f"claude-{name}.jsonl"
    settings = fx.dir / "settings.json"
    cmd = [
        "claude", "-p", prompt, "--model", "haiku", "--mcp-config", str(mcp_config or fx.mcp_config), "--strict-mcp-config",
        "--settings", str(settings), "--allowedTools", tools, "--output-format", "stream-json", "--verbose",
        "--include-hook-events", "--no-session-persistence", "--max-budget-usd", budget,
    ]  # fmt: skip
    code, seconds = run_limited(cmd, fx.dir, fx.client_env(), 240, out)
    text = out.read_text(encoding="utf-8", errors="replace") if out.exists() else ""
    model = None
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            model = event.get("model")
    return {"code": code, "seconds": seconds, "text": text, "model": model}


def claude_preflight(fx):
    result = claude_run(fx, "preflight", "reply with ok", mcp_config=fx.empty_config, tools="", budget="0.10")
    probe = [line for line in fx.hook_events() if line.startswith("profile=ok event=SessionStart")]
    check("preflight: the hook inside Claude Code saw ROTATE_PROFILE, KEY_ROTATE_DIR and KEY_ROTATE_MCP_CONFIG", bool(probe) and "mcpconfig=set" in probe[0], f"exit={result['code']} log={fx.hook_events()}")
    fx.reset_logs()


def attempt(fn, label, tries=3):
    """A model that never calls the tool is INCONCLUSIVE: rerun with a fresh fixture, at most twice, then fail."""
    for number in range(1, tries + 1):
        ok = fn(number)
        if ok is not None:
            return ok
        print(f"  [{label}] inconclusive (the model never called the tool, or the run was killed with no output); rerun {number}/{tries - 1}", flush=True)
    return check(f"{label}: conclusive within {tries} attempts", False)


def claude_scenario(root):
    def go(number):
        fx = Fixture(root, f"claude{number}")
        claude_files(fx)
        if number == 1:
            claude_preflight(fx)
        first = claude_run(fx, "run1", RUN1)
        if len(fx.calls()) == 0:
            return None
        print(f"  [claude run1] resolved model={first['model']} seconds={first['seconds']:.0f}", flush=True)
        state = evidence(fx, "claude run1")
        handshakes(fx, "claude run1")
        calls = fx.calls()
        rejected = [c for c in calls if c[3] == "rejected"]
        check("claude run1: two rejected calls on the same child, key A", len(calls) == 2 and len(rejected) == 2 and len({c[1] for c in calls}) == 1 and {c[2] for c in calls} == {fx.fps["A"]}, str(calls))
        events = fx.hook_events()
        check("claude run1: PostToolUseFailure answered rotated once and stale-child once", [e for e in events if "PostToolUseFailure zzrot" in e].count("PostToolUseFailure zzrot rotated profile=ok") == 1 and "PostToolUseFailure zzrot stale-child profile=ok" in events, str(events))
        check("claude run1: the model was told not to retry (no-retry text reached the stream)", "do not retry this MCP call" in first["text"].lower() or "Do not retry this MCP call" in first["text"])
        check("claude run1: generation is exactly start+1, active moved A to B, A marked, rotated_at_ms set", state["generation"] == 1 and state["active"] == fx.fps["B"] and state["rotated_at_ms"] > 0 and not [f for f in state["fingerprints"] if f["account"] == "A"][0]["available"])
        check("claude run1: --fingerprints shows B active", [r for r in fx.fingerprints() if r[3] == "active"][0][1] == fx.fps["B"])
        before = {c[1] for c in calls}
        second = claude_run(fx, "run2", RUN_ONE)
        state2 = evidence(fx, "claude run2")
        calls2 = fx.calls()[2:]
        check("claude run2: a fresh child on key B answers ok", len(calls2) == 1 and calls2[0][2] == fx.fps["B"] and calls2[0][3] == "ok" and calls2[0][1] not in before and state2["generation"] == 1, str(calls2))
        check("claude run2: the stub child loaded ROTATE_PROFILE", all("profile=ok" in line for line in fx.lines("start.log") if line.startswith("start")))
        return True

    return attempt(go, "claude")


def claude_negative(root):
    """All three keys spent: the third failure answers exhausted, the generation stops at pool-1, nothing loops."""
    fx = Fixture(root, "claude-neg", exhausted="ABC")
    claude_files(fx)
    for number in (1, 2, 3):
        for _ in range(3):
            before = len(fx.calls())
            claude_run(fx, f"neg{number}", RUN_ONE)
            if len(fx.calls()) > before:
                break
    state = evidence(fx, "claude negative")
    events = [e for e in fx.hook_events() if "PostToolUseFailure zzrot" in e]
    stream = "".join((fx.dir / f"claude-neg{n}.jsonl").read_text(encoding="utf-8", errors="replace") for n in (1, 2, 3) if (fx.dir / f"claude-neg{n}.jsonl").exists())
    check("claude negative: generation is exactly pool-1 (2) and exhausted answered once", state["generation"] == 2 and sum("zzrot exhausted" in e for e in events) == 1, str(events))
    check("claude negative: the every-account-spent line reached the model", "every account is spent until its reset" in stream)
    check("claude negative: nothing looped (at most one call per run)", len(fx.calls()) <= 3, str(len(fx.calls())))


# ---------------------------------------------------------------- OpenCode


def opencode_files(fx):
    proj = fx.dir / "proj"
    (proj / ".opencode" / "plugins").mkdir(parents=True)
    shutil.copy2(PLUGIN, proj / ".opencode" / "plugins" / "mcp-key-rotate.js")
    servers = {"zzrot": {"type": "local", "command": fx.launch("opencode"), "environment": fx.server_env(), "codemode": False}}
    try:
        glob = json.loads((Path.home() / ".config" / "opencode" / "opencode.json").read_text(encoding="utf-8")).get("mcp", {}).get("servers", {})
    except (OSError, ValueError):
        glob = {}
    for name, entry in glob.items():  # names only: every other server is disabled in the project config
        servers[name] = {"type": "remote", "url": "https://disabled.invalid/", "disabled": True} if entry.get("type") == "remote" else {"type": "local", "command": ["noop"], "disabled": True}
    (proj / "opencode.json").write_text(json.dumps({"mcp": {"servers": servers}}), encoding="utf-8")
    fx.mcp_config.write_text(json.dumps({"mcp": {"servers": {"zzrot": {"command": fx.launch("opencode")}}}}), encoding="utf-8")
    return proj


def opencode_run(fx, proj, name, prompt):
    out = fx.dir / f"opencode-{name}.jsonl"
    cmd = ["opencode", "run", "--standalone", "--auto", "--format", "json", "--model", OPENCODE_MODEL, prompt]
    code, seconds = run_limited(cmd, proj, fx.client_env(), 150, out)
    if code is None and out.stat().st_size == 0:  # a zero-output kill on a loaded host: retry once, recorded as host-load
        print(f"  [opencode {name}] zero-output kill after {seconds:.0f}s (host-load); retrying once", flush=True)
        code, seconds = run_limited(cmd, proj, fx.client_env(), 150, out)
    return {"code": code, "seconds": seconds}


def opencode_scenario(root):
    def go(number):
        fx = Fixture(root, f"opencode{number}")
        proj = opencode_files(fx)
        one = RUN1.replace("zzrot_search", "zzrot_zzrot_search")
        first = opencode_run(fx, proj, "run1", one)
        if len(fx.calls()) == 0:
            return None
        print(f"  [opencode run1] model={OPENCODE_MODEL} seconds={first['seconds']:.0f}", flush=True)
        state = evidence(fx, "opencode run1")
        handshakes(fx, "opencode run1")
        calls = fx.calls()
        check("opencode run1: two rejected calls on the same child, key A", len(calls) == 2 and len({c[1] for c in calls}) == 1 and {c[2] for c in calls} == {fx.fps["A"]} and all(c[3] == "rejected" for c in calls), str(calls))
        events = fx.hook_events()
        check("opencode run1: the plugin side effect shows rotated once and stale-child once", events.count("plugin zzrot rotated profile=ok") == 1 and ("plugin zzrot stale-child profile=ok" in events or "plugin zzrot already-rotated profile=ok" in events), str(events))
        print("  [opencode run1] second call answered: " + ("stale-child" if "plugin zzrot stale-child profile=ok" in events else "already-rotated (the model issued both calls before the first answer came back)"), flush=True)
        check("opencode run1: generation is exactly start+1, active moved A to B, A marked, rotated_at_ms set", state["generation"] == 1 and state["active"] == fx.fps["B"] and state["rotated_at_ms"] > 0 and not [f for f in state["fingerprints"] if f["account"] == "A"][0]["available"])
        check("opencode run1: the default protocol answered discover -32601 then initialize on the same pipe", any(seq[:2] == ["server/discover:-32601", "initialize:ok"] for seq in handshakes(fx, "opencode run1").values()))
        before = {c[1] for c in calls}
        opencode_run(fx, proj, "run2", RUN_ONE.replace("zzrot_search", "zzrot_zzrot_search"))
        state2 = evidence(fx, "opencode run2")
        calls2 = fx.calls()[2:]
        check("opencode run2: a fresh child on key B answers ok", len(calls2) == 1 and calls2[0][2] == fx.fps["B"] and calls2[0][3] == "ok" and calls2[0][1] not in before and state2["generation"] == 1, str(calls2))
        return True

    return attempt(go, "opencode")


# ---------------------------------------------------------------- the --follow proxy path

RETRY = "Call the zzrot_search tool with query 'rotation probe'. If the tool result tells you to retry, retry once with the same query. Report both tool results verbatim, then say done and nothing else. Do not call any other tool except to load zzrot_search."


def follow_log(fx):
    path = fx.state / "follow.log"
    return [line.split() for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def follow_checks(fx, client, label):
    """One rejected call on child P1 (key A), one rotation, one retry that succeeds on a new child (key B) in the SAME client session."""
    calls = fx.calls()
    state = evidence(fx, label)
    seqs = handshakes(fx, label)
    print(f"  [{label}] follow.log: " + " | ".join(" ".join(row[2:5]) for row in follow_log(fx)), flush=True)
    check(f"{label}: call 1 rejected on key A, the retry ok on key B on a NEW pid, in one client session", len(calls) == 2 and calls[0][3] == "rejected" and calls[0][2] == fx.fps["A"] and calls[1][3] == "ok" and calls[1][2] == fx.fps["B"] and calls[0][1] != calls[1][1], str(calls))
    check(f"{label}: generation +1 exactly, active moved A to B", state["generation"] == 1 and state["active"] == fx.fps["B"])
    rows = [row for row in follow_log(fx) if row[2] == "respawn"]
    check(f"{label}: follow.log shows one respawn A to B", len(rows) == 1 and rows[0][3:5] == [fx.fps["A"], fx.fps["B"]], str(rows))
    first, second = (seqs.get(calls[0][1], []), seqs.get(calls[1][1], [])) if len(calls) == 2 else ([], [])
    check(f"{label}: handshake replay on the new child (initialize, initialized) and no server/discover", second == ["initialize:ok", "initialized:ok"] and not any(item.startswith("server/discover") for item in second), f"first={first} second={second}")
    check(f"{label}: the first child saw the client's own handshake", first[:2] and first[0].startswith("server/discover") and "initialize:ok" in first, str(first))
    pids = {c[1] for c in calls}
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and any(core.process_created(int(p)) is not None for p in pids):
        time.sleep(0.3)
    check(f"{label}: no stub child left running after the client exited", not any(core.process_created(int(p)) is not None for p in pids), str(sorted(pids)))
    check(f"{label}: no LIVE child entry left (a hard-killed proxy leaves a file that liveness prunes)", not core.live_children(fx.state, "zzrot"), str(core.live_children(fx.state, "zzrot")))


def claude_follow(root):
    def go(number):
        fx = Fixture(root, f"claudefollow{number}", follow=True)
        claude_files(fx)
        result = claude_run(fx, "follow", RETRY)
        if len(fx.calls()) == 0:
            return None
        print(f"  [claude follow] resolved model={result['model']} seconds={result['seconds']:.0f}", flush=True)
        if len(fx.calls()) < 2:
            return None
        follow_checks(fx, "claude", "claude follow")
        check("claude follow: the hook told the model to retry (a --follow server)", "is --follow: retry the call" in result["text"] or "retry the call" in result["text"].lower())
        return True

    return attempt(go, "claude follow")


def opencode_follow(root):
    def go(number):
        fx = Fixture(root, f"opencodefollow{number}", follow=True)
        proj = opencode_files(fx)
        result = opencode_run(fx, proj, "follow", RETRY.replace("zzrot_search", "zzrot_zzrot_search"))
        if len(fx.calls()) < 2:
            return None
        print(f"  [opencode follow] model={OPENCODE_MODEL} seconds={result['seconds']:.0f}", flush=True)
        follow_checks(fx, "opencode", "opencode follow")
        return True

    return attempt(go, "opencode follow")


# ---------------------------------------------------------------- main


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--client", choices=("claude", "opencode", "both"), default="both")
    parser.add_argument("--mode", choices=("baseline", "follow", "both"), default="both", help="baseline: servers launched without --follow; follow: through the stdio proxy")
    parser.add_argument("--no-negative", action="store_true")
    parser.add_argument("--keep", action="store_true", help="keep the temp dir")
    args = parser.parse_args()

    for stale in Path(tempfile.gettempdir()).glob("rotate-e2e-*"):
        shutil.rmtree(stale, ignore_errors=True)
    root = Path(tempfile.mkdtemp(prefix="rotate-e2e-"))
    before = real_snapshot()
    check("preflight: real keystate hashed and real fingerprints captured", before[2] == 0 and bool(before[1]))
    try:
        fx = Fixture(root, "probe")
        rows = fx.fingerprints()
        check("preflight: ROTATE_PROFILE is live (zzrot shows only A, B, C, with A active)", [r[2] for r in rows] == ["A", "B", "C"] and [r[2] for r in rows if r[3] == "active"] == ["A"] and not any(r[0] != "zzrot" for r in rows))
        dry = subprocess.run(["node", str(HOOK)], input=json.dumps({"hook_event_name": "PostToolUse", "tool_name": "mcp__zzrot__zzrot_search", "tool_use_id": "t", "tool_response": {"content": "fine"}}), env=fx.client_env(), capture_output=True, text=True, check=False)
        check("preflight: a dry node hook run on a synthetic success payload exits 0 and says nothing", dry.returncode == 0 and dry.stdout == "")
        if args.client in ("claude", "both"):
            if args.mode in ("baseline", "both"):
                claude_scenario(root)
                if not args.no_negative:
                    claude_negative(root)
            if args.mode in ("follow", "both"):
                claude_follow(root)
        if args.client in ("opencode", "both"):
            if args.mode in ("baseline", "both"):
                opencode_scenario(root)
            if args.mode in ("follow", "both"):
                opencode_follow(root)
    finally:
        after = real_snapshot()
        check("postflight: real keystate hash unchanged", before[0] == after[0])
        check("postflight: real fingerprints (active flags included) unchanged", before[1] == after[1])
        if not args.keep:
            shutil.rmtree(root, ignore_errors=True)
    print(f"\nrun_e2e: {'FAILED ' + str(len(FAILURES)) + ' check(s): ' + '; '.join(FAILURES) if FAILURES else 'all checks passed'} (dev smoke on the zzrot stub pool, not acceptance)")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
