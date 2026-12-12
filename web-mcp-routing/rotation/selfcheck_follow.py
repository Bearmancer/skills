"""The `--follow` proxy checks (F1 to F19), registered into the same bar as `selfcheck.py`.

Each check drives a real stub MCP server (`e2e/stub_mcp.py`) through the proxy, in this process (threads and
pipes) or as `rotate.py --follow` (a process, for the Job Object and the argv rule). Temp dirs and a file-store
profile only; no network, no real state, no key printed.
"""

import contextlib
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from rotation import core, follow, usage
from rotation.selfcheck import SKILL, Reads, check, cli, env, failure, gen_of, zz

STUB = SKILL / "rotation" / "e2e" / "stub_mcp.py"
INIT = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "selfcheck", "version": "1"}}
META = {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}
PYNAME = Path(sys.executable).name


def sha(params):
    return hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:12]


def wait_until(pred, timeout=15.0, what="condition"):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = pred()
        if value:
            return value
        time.sleep(0.03)
    raise AssertionError(f"timed out waiting for {what}")


class Host:
    """A fake MCP host: drives a `follow.Proxy` in this process, or `rotate.py --follow` as a process; records every line out."""

    def __init__(self, z, *, process=False, cmd=None, **proxy_kw):
        self.z, self.out, self.times, self.code, self.proc, self.proxy = z, [], [], None, None, None
        self.lock = threading.Lock()
        cmd = cmd or [sys.executable, str(STUB)]
        if process:
            path = os.pathsep.join([str(Path(sys.executable).parent), os.environ.get("PATH", "")])
            argv = [sys.executable, str(SKILL / "rotate.py"), "--service", "zzrot", "--client", "claude", "--follow", "--run", PYNAME, *cmd[1:]]
            self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env={**os.environ, "PATH": path})  # noqa: S603
            self.stdin, self.stdout = self.proc.stdin, self.proc.stdout
            self.thread = None
        else:
            r_in, w_in = os.pipe()
            r_out, w_out = os.pipe()
            self.stdin, self.stdout = os.fdopen(w_in, "wb"), os.fdopen(r_out, "rb")
            self.proxy = follow.Proxy(cmd, info=core._services()["zzrot"], pool="zzrot", client="claude", host_in=os.fdopen(r_in, "rb"), host_out=os.fdopen(w_out, "wb"), state_root=z.state_root, state_path=z.state, **proxy_kw)
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _run(self):
        try:
            self.code = self.proxy.run()
        finally:
            self.proxy.host_out.close()

    def _read(self):
        for line in iter(self.stdout.readline, b""):
            with self.lock:
                self.out.append(json.loads(line))
                self.times.append(time.monotonic())

    def send(self, message):
        self.stdin.write(json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n")
        self.stdin.flush()

    def seen(self, pred):
        with self.lock:
            return next((m for m in self.out if pred(m)), None)

    def response(self, ident, timeout=20.0):
        return wait_until(lambda: self.seen(lambda m: m.get("id") == ident and "method" not in m), timeout, f"response {ident}")

    def at(self, ident):
        with self.lock:
            return next(t for m, t in zip(self.out, self.times, strict=True) if m.get("id") == ident and "method" not in m)

    def close(self, timeout=20.0):
        with contextlib.suppress(OSError, ValueError):
            self.stdin.close()
        if self.proc is not None:
            self.code = self.proc.wait(timeout=timeout)
        else:
            self.thread.join(timeout)
            assert not self.thread.is_alive(), "the proxy did not exit after host EOF"
        self.reader.join(5)
        return self.code


@contextlib.contextmanager
def hosting(z, mode="legacy", **kw):
    """Stub environment, a Host, and a guaranteed close (also tears every child down on a failed assertion)."""
    changes = {"STUB_LOG_DIR": str(z.tmp / "stub"), "STUB_MODE": mode, "STUB_EXHAUSTED": None, "STUB_DISCOVER": kw.pop("discover", None), "STUB_EXIT_FPS": kw.pop("exit_fps", None), "STUB_ERROR_FPS": kw.pop("error_fps", None), "ROTATE_PROFILE": str(z.profile)}
    with env(**changes):
        host = Host(z, **kw)
        try:
            yield host
        finally:
            with contextlib.suppress(Exception):
                host.close()
            if host.proc is not None:
                host.proc.kill()


def lines(z, name):
    path = z.tmp / "stub" / name
    return [line.split() for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def methods(z, pid):
    return [row[2] for row in lines(z, "msgs.log") if row[0] == "msg" and row[1] == str(pid)]


def pids(z):
    seen = []
    for row in lines(z, "start.log"):
        if row[0] == "start" and row[1] not in seen:
            seen.append(row[1])
    return seen


def alive(pid):
    return core.process_created(int(pid)) is not None


def gone(pids_, timeout=10.0):
    wait_until(lambda: not any(alive(p) for p in pids_), timeout, f"processes {pids_} to exit")


def handshake(h, discover=True, answered=True):
    if discover:
        h.send({"id": 1, "method": "server/discover", "params": {}})
        if answered:
            h.response(1)
    h.send({"id": 2, "method": "initialize", "params": INIT})
    h.response(2)
    h.send({"method": "notifications/initialized"})
    h.send({"id": 3, "method": "tools/list", "params": {}})
    h.response(3)


def call(h, ident, query="q", meta=None):
    params = {"name": "zzrot_search", "arguments": {"query": query}}
    if meta:
        params["_meta"] = meta
    h.send({"id": ident, "method": "tools/call", "params": params})
    return h.response(ident)


def text(reply):
    return reply["result"]["content"][0]["text"]


def follow_log(z, phases=False):
    path = z.state_root / "follow.log"
    rows = [line.split() for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
    return [row for row in rows if row[2].startswith("phase-") == phases]


def fresh(tmp, name, **kw):
    return zz(Path(tmp) / name, **kw)


def rotate_credit(z):
    answer = failure(z)
    assert answer["reason"] == "rotated", answer
    return answer


def new_pid(z, old):
    return next(p for p in pids(z) if p not in old)


@check("follow.respawn-on-fingerprint-change", "F1")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = fresh(tmp, "f1")
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z) as h:
            handshake(h)
            assert text(call(h, 10)) == f"ok fp={z.fp['A']}"
            first = pids(z)
            rotate_credit(z)
            assert text(call(h, 11)) == f"ok fp={z.fp['B']}"
            second = new_pid(z, first)
            rows = [row for row in follow_log(z) if row[2] == "respawn"]
            assert len(rows) == 1 and rows[0][1] == "zzrot" and rows[0][3:5] == [z.fp["A"], z.fp["B"]] and rows[0][5].isdigit() and second, rows
            assert gen_of(z) == 1
            log = (z.state_root / "follow.log").read_text(encoding="utf-8")
            assert not any(v in log for v in z.values.values()), "follow.log carries a key"


@check("follow.no-respawn-when-fingerprint-unchanged", "F2")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = fresh(tmp, "f2")
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z) as h:
            handshake(h)
            for ident in (10, 11, 12):
                assert text(call(h, ident)) == f"ok fp={z.fp['A']}"
            assert len(pids(z)) == 1 and not follow_log(z), "no key change, no respawn"
            assert len(lines(z, "calls.log")) == 3


@check("follow.legacy-handshake-replay", "F3")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = fresh(tmp, "f3")
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z) as h:
            handshake(h)
            call(h, 10)
            old = pids(z)
            rotate_credit(z)
            call(h, 11)
            fresh_pid = new_pid(z, old)
            assert methods(z, fresh_pid) == ["initialize", "notifications/initialized", "tools/call"], methods(z, fresh_pid)
            sent = {row[2]: row[4] for row in lines(z, "msgs.log") if row[0] == "msg" and row[1] == fresh_pid}
            assert sent["initialize"] == sha(INIT), "the replayed initialize differs from the one the client sent"
            ids = {row[3] for row in lines(z, "msgs.log") if row[0] == "msg" and row[1] == fresh_pid and row[2] == "initialize"}
            assert all(i.startswith('"rotate-init-') for i in ids), ids
            with h.lock:
                answered = [m.get("id") for m in h.out if "method" not in m]
            assert all(isinstance(i, int) for i in answered), f"a private replay answer reached the host: {answered}"


@check("follow.auto-probe-fallback-never-replays-discover", "F4")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        for name, mode, discover in (("e32602", "legacy", "32602"), ("silent", "silent", None)):
            z = fresh(tmp, name)
            with env(ROTATE_PROFILE=str(z.profile)), hosting(z, mode=mode, discover=discover) as h:
                handshake(h, answered=mode != "silent")
                if mode == "silent":
                    assert h.seen(lambda m: m.get("id") == 1) is None, "the proxy answered a discover the child ignored"
                else:
                    assert h.response(1)["error"]["code"] == -32602, "discover must be relayed unchanged"
                call(h, 10)
                old = pids(z)
                rotate_credit(z)
                assert text(call(h, 11)) == f"ok fp={z.fp['B']}"
                assert methods(z, new_pid(z, old)) == ["initialize", "notifications/initialized", "tools/call"], (name, methods(z, new_pid(z, old)))
        z = fresh(tmp, "probe")
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z, process=True) as h:
            h.send({"id": 1, "method": "server/discover", "params": {}})
            h.response(1)
            wait_until(lambda: pids(z), 10, "the probe's child")
            probe = pids(z)
            assert h.close() == 0
            gone(probe)
        assert not list((z.state_root / "children" / "zzrot").glob("*.json")), "a probe-only launch left a child entry"


@check("follow.stateless-v2-passthrough", "F5")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = fresh(tmp, "f5")
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z, mode="v2") as h:
            h.send({"id": 1, "method": "server/discover", "params": {}})
            assert h.response(1)["result"]["supportedVersions"] == ["2026-07-28"]
            assert text(call(h, 10, meta=META)) == f"ok fp={z.fp['A']}"
            old = pids(z)
            rotate_credit(z)
            assert text(call(h, 11, meta=META)) == f"ok fp={z.fp['B']}"
            fresh_pid = new_pid(z, old)
            assert methods(z, fresh_pid) == ["tools/call"], f"a stateless session replays nothing: {methods(z, fresh_pid)}"
            sent = [row[4] for row in lines(z, "msgs.log") if row[0] == "msg" and row[1] == fresh_pid]
            assert sent == [sha({"name": "zzrot_search", "arguments": {"query": "q"}, "_meta": META})], "_meta must pass through untouched"
        z = fresh(tmp, "f5b")
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z, discover="unsupported") as h:
            h.send({"id": 1, "method": "server/discover", "params": {}})
            assert h.response(1)["error"] == {"code": -32010, "message": "UnsupportedProtocolVersionError"}, "a modern error must be relayed unchanged"


@check("follow.session-state-replay", "F6")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = fresh(tmp, "f6")
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z) as h:
            handshake(h)
            h.send({"id": 20, "method": "logging/setLevel", "params": {"level": "debug"}})
            for ident, uri in ((21, "zz://a"), (22, "zz://b")):
                h.send({"id": ident, "method": "resources/subscribe", "params": {"uri": uri}})
            h.send({"id": 23, "method": "resources/unsubscribe", "params": {"uri": "zz://b"}})
            h.response(23)
            call(h, 10)
            old = pids(z)
            rotate_credit(z)
            call(h, 11)
            fresh_pid = new_pid(z, old)
            assert methods(z, fresh_pid) == ["initialize", "notifications/initialized", "logging/setLevel", "resources/subscribe", "tools/call"], methods(z, fresh_pid)
            rows = [row for row in lines(z, "msgs.log") if row[0] == "msg" and row[1] == fresh_pid and row[2] == "resources/subscribe"]
            assert rows[0][4] == sha({"uri": "zz://a"}), "only the subscription that was never cancelled is replayed"


@check("follow.new-requests-route-to-new-child", "F7")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = fresh(tmp, "f7")
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z) as h:
            handshake(h)
            h.send({"id": 30, "method": "tools/call", "params": {"name": "zzrot_search", "arguments": {"query": "slow:3"}}})
            wait_until(lambda: lines(z, "calls.log"), 10, "the slow call to arrive")
            rotate_credit(z)
            quick = call(h, 31)
            assert text(quick) == f"ok fp={z.fp['B']}", "a new request must not wait for the old call"
            assert h.seen(lambda m: m.get("id") == 30) is None, "the slow call finished too early to prove routing"
            assert text(h.response(30)) == f"slow ok fp={z.fp['A']}" and h.at(31) < h.at(30)


@check("follow.id-map-cancel-and-server-requests", "F8")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = fresh(tmp, "f8")
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z) as h:
            handshake(h)
            h.send({"id": 40, "method": "tools/call", "params": {"name": "zzrot_search", "arguments": {"query": "ask:1.5"}}})
            wait_until(lambda: lines(z, "calls.log"), 10, "the slow call to arrive")
            old = pids(z)
            rotate_credit(z)
            call(h, 41)
            h.send({"method": "notifications/cancelled", "params": {"requestId": 40}})
            wait_until(lambda: "notifications/cancelled" in methods(z, old[0]), 10, "the cancel to reach the old child")
            assert "notifications/cancelled" not in methods(z, new_pid(z, old)), "a cancel must go to the child that owns the id"
            wait_until(lambda: any(row[0] == "resp" and row[1] == old[0] for row in lines(z, "msgs.log")), 10, "the old child's server request to be answered")
            assert [row[3] for row in lines(z, "msgs.log") if row[0] == "resp" and row[1] == old[0]] == ["error"], "a retiring child's own request must get an error"
            assert h.seen(lambda m: m.get("method") == "sampling/createMessage") is None, "a retiring child's request reached the host"
            h.response(40)
            h.send({"id": 42, "method": "tools/call", "params": {"name": "zzrot_search", "arguments": {"query": "ask:0"}}})
            request = wait_until(lambda: h.seen(lambda m: m.get("method") == "sampling/createMessage"), 10, "the current child's request")
            h.send({"id": request["id"], "result": {}})
            h.response(42)
            wait_until(lambda: [row for row in lines(z, "msgs.log") if row[0] == "resp" and row[1] != old[0] and row[3] == "ok"], 10, "the host's answer to reach the current child")


@check("follow.retire-on-empty-and-cap", "F9")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = fresh(tmp, "f9")
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z) as h:
            handshake(h)
            h.send({"id": 30, "method": "tools/call", "params": {"name": "zzrot_search", "arguments": {"query": "slow:1.5"}}})
            wait_until(lambda: lines(z, "calls.log"), 10, "the call")
            old = pids(z)
            rotate_credit(z)
            call(h, 31)
            assert alive(old[0]), "the old child must live while a call is in flight"
            h.response(30)
            gone(old)
        z = fresh(tmp, "f9cap")
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z, retire_cap=0.6) as h:
            handshake(h)
            h.send({"id": 30, "method": "tools/call", "params": {"name": "zzrot_search", "arguments": {"query": "slow:60"}}})
            wait_until(lambda: lines(z, "calls.log"), 10, "the call")
            old = pids(z)
            rotate_credit(z)
            call(h, 31)
            reply = h.response(30)
            assert reply["error"] == {"code": -32000, "message": "server restarted: key rotated; retry"}, reply
            gone(old)


@check("follow.tree-kill-job-object-and-fallback", "F10")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        wrapper = Path(tmp) / "tree.py"
        wrapper.write_text(
            "import os, subprocess, sys, time\ngrand = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\nopen(sys.argv[1], 'a').write(f'{os.getpid()} {grand.pid}\\n')\nfor _ in sys.stdin:\n    pass\ntime.sleep(120)\n",
            encoding="utf-8",
        )

        def tree(z, **kw):
            marks = z.tmp / "tree.log"
            return [sys.executable, str(wrapper), str(marks)], marks

        variants = [("job", None)]
        if sys.platform == "win32":
            variants.append(("taskkill", follow.Job))
        for label, patched in variants:
            z = fresh(tmp, f"f10{label}")
            cmd, marks = tree(z)
            saved = follow.Job
            if patched is not None:

                class NoJob:
                    def __init__(self, proc):
                        raise OSError("job assignment forced to fail")

                follow.Job = NoJob
            try:
                with env(ROTATE_PROFILE=str(z.profile)), hosting(z, cmd=cmd) as h:
                    wait_until(marks.exists, 10, "the wrapper to start")
                    pair = marks.read_text(encoding="utf-8").split()
                    h.close()
                    gone(pair)
            finally:
                follow.Job = saved
        if sys.platform == "win32":
            z = fresh(tmp, "f10hard")
            cmd, marks = tree(z)
            with env(ROTATE_PROFILE=str(z.profile)), hosting(z, process=True, cmd=[sys.executable, str(wrapper), str(marks)]) as h:
                wait_until(marks.exists, 15, "the wrapper to start")
                pair = marks.read_text(encoding="utf-8").split()
                h.proc.kill()
                gone(pair)


@check("follow.argv-rule-run-on-path", "F11")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = fresh(tmp, "f11")
        path = os.pathsep.join([str(Path(sys.executable).parent), os.environ.get("PATH", "")])
        with env(ROTATE_PROFILE=str(z.profile), PATH=path):
            assert Path(usage.resolve_on_path(PYNAME)).name.lower().startswith("python")
            code, _out, err = cli(["--service", "zzrot", "--follow", "--run", sys.executable, "x"])
            assert code != 0 and "give a program name found on PATH" in err, err
            code, _out, err = cli(["--service", "zzrot", "--follow", "--run", "zz-no-such-program-here"])
            assert code != 0 and "not found on PATH" in err, err
            code, _out, err = cli(["--service", "zzrot", "--follow"])
            assert code == 2 and "--follow goes with --run" in err, (code, err)
            if sys.platform == "win32":
                shim = Path(tmp) / "bin"
                shim.mkdir()
                (shim / "zzshim.cmd").write_text("@echo off\n", encoding="utf-8")
                with env(PATH=str(shim)):
                    code, _out, err = cli(["--service", "zzrot", "--follow", "--run", "zzshim"])
                    assert code != 0 and "only .exe" in err, err
        gate = SKILL / "hooks" / "mcp_gate.py"
        done = subprocess.run([sys.executable, str(gate), "--selftest"], capture_output=True, text=True, check=False)
        assert done.returncode == 0 and "no --follow" in done.stdout, "the gate selftest must cover the --follow rule"


@check("follow.started-fp-rerecorded-after-respawn", "F12")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = fresh(tmp, "f12")
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z) as h:
            handshake(h)
            call(h, 10)
            entry = z.state_root / "children" / "zzrot" / f"{os.getpid()}.json"
            assert json.loads(entry.read_text(encoding="utf-8"))["started_fp"] == z.fp["A"]
            rotate_credit(z)
            call(h, 11)
            assert json.loads(entry.read_text(encoding="utf-8"))["started_fp"] == z.fp["B"], "the child registry still names the old key"
            assert failure(z, min_interval=0)["reason"] == "rotated", "a respawned child on the active key must not look stale"


@check("follow.listen-cancel-and-replay", "F13")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = fresh(tmp, "f13")
        listen = {"_meta": META, "notifications": {"toolsListChanged": True}}
        ack = "notifications/subscriptions/acknowledged"
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z, mode="v2") as h:
            h.send({"id": 50, "method": "subscriptions/listen", "params": listen})
            wait_until(lambda: h.seen(lambda m: m.get("method") == ack), 10, "the first acknowledgement")
            call(h, 51, meta=META)
            old = pids(z)
            rotate_credit(z)
            assert text(call(h, 52, meta=META)) == f"ok fp={z.fp['B']}"
            fresh_pid = new_pid(z, old)
            gone(old)  # the listen id does not hold the old child: it retires although the listen never completed
            assert "notifications/cancelled" in methods(z, old[0]), "the old child must be told to cancel the listen"
            sent = [row for row in lines(z, "msgs.log") if row[0] == "msg" and row[1] == fresh_pid and row[2] == "subscriptions/listen"]
            assert len(sent) == 1 and sent[0][3] == "50" and sent[0][4] == sha(listen), "the listen must be re-sent verbatim under the host's own id"
            call(h, 53, query="tick", meta=META)
            tick = wait_until(lambda: h.seen(lambda m: m.get("method") == "notifications/zzrot/tick"), 10, "a notification on the new stream")
            assert tick["params"]["_meta"]["io.modelcontextprotocol/subscriptionId"] == 50
            with h.lock:
                acks = [m for m in h.out if m.get("method") == ack]
                closing = [m for m in h.out if m.get("id") == 50 or m.get("method") == "notifications/cancelled"]
            assert len(acks) == 1, f"the new child's acknowledgement must be swallowed ({len(acks)} reached the host)"
            assert not closing, f"the stream must stay open for the host: {closing}"


@check("follow.host-eof-tears-down-every-child", "F14")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = fresh(tmp, "f14")
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z, mode="v2", process=True) as h:
            h.send({"id": 60, "method": "subscriptions/listen", "params": {"_meta": META}})
            wait_until(lambda: h.seen(lambda m: m.get("method") == "notifications/subscriptions/acknowledged"), 20, "the acknowledgement")
            h.send({"id": 61, "method": "tools/call", "params": {"name": "zzrot_search", "arguments": {"query": "slow:60"}, "_meta": META}})
            wait_until(lambda: lines(z, "calls.log"), 10, "the slow call")
            rotate_credit(z)
            call(h, 62, meta=META)
            kids = pids(z)
            assert len(kids) == 2 and all(alive(p) for p in kids), "a current child and a retiring one were expected"
            assert h.close() == 0, "host EOF must end the proxy cleanly"
            gone(kids)
        assert not list((z.state_root / "children" / "zzrot").glob("*.json")), "the proxy left its child entry"


def exit_file(z, *accounts):
    path = z.tmp / "exit.txt"
    path.write_text("\n".join(z.fp[a] for a in accounts) + "\n", encoding="utf-8")
    return str(path)


def verified(tmp, name, **kw):
    return fresh(tmp, name, verified=True, **kw)


def handler(reads, seen=None):
    def handle(pool, **kw):
        if seen is not None:
            seen.append(kw)
        return core.handle_failure(pool, **reads.kw, **kw)

    return handle


@check("follow.startup-reject-rescued", "F15")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = verified(tmp, "f15")
        reads = Reads(usage_code=401)
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z, exit_fps=exit_file(z, "A"), handle=handler(reads)) as h:
            h.send({"id": 1, "method": "server/discover", "params": {}})
            assert h.response(1)["error"]["code"] == -32601, "the pending request must be answered by the new child"
            assert reads.calls == ["usage"] and gen_of(z) == 1 and core.KeyState(z.state).data["generation"]["zzrot"] == 1
            rows = [row for row in follow_log(z) if row[2] == "startup-reject"]
            assert len(rows) == 1 and rows[0][3:5] == [z.fp["A"], z.fp["B"]], follow_log(z)
            handshake(h, discover=False)
            assert text(call(h, 10)) == f"ok fp={z.fp['B']}"


@check("follow.startup-error-answer-rescued", "F15b")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = verified(tmp, "f15b")
        reads = Reads(usage_code=401)
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z, error_fps=exit_file(z, "A"), handle=handler(reads)) as h:
            h.send({"id": 1, "method": "server/discover", "params": {}})
            assert "HTTP 400" in h.response(1)["error"]["message"], "a non-401 error passes through and proves nothing"
            h.send({"id": 2, "method": "initialize", "params": INIT})
            assert "result" in h.response(2), "the held upstream 401 must never reach the host; the new child answers"
            assert reads.calls == ["usage"] and gen_of(z) == 1
            rows = [row for row in follow_log(z) if row[2] == "startup-reject"]
            assert len(rows) == 1 and rows[0][3:5] == [z.fp["A"], z.fp["B"]], follow_log(z)
            h.send({"method": "notifications/initialized"})
            assert text(call(h, 10)) == f"ok fp={z.fp['B']}"


@check("follow.startup-crash-with-valid-key", "F16")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        for name, reads in (("valid", Reads(usage_code=200)), ("inconclusive", Reads())):
            z = verified(tmp, f"f16{name}")
            with env(ROTATE_PROFILE=str(z.profile)), hosting(z, exit_fps=exit_file(z, "A"), handle=handler(reads)) as h:
                h.send({"id": 1, "method": "server/discover", "params": {}})
                reply = h.response(1)
                assert reply["error"]["message"] == "server exited at startup" and reply["error"]["code"] == -32000, reply
                assert h.close() == 1, "the proxy must exit non-zero so the client sees a disconnect"
            assert gen_of(z) == 0 and len(pids(z)) == 1 and not follow_log(z), f"{name}: nothing may rotate or respawn"
            assert reads.calls, f"{name}: the verification must have run"


@check("follow.startup-reject-already-rotated-skips-verification", "F17")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = verified(tmp, "f17a")
        reads, seen = Reads(usage_code=200), []
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z, exit_fps=exit_file(z, "A"), handle=handler(reads, seen)) as h:
            rotate_credit(z)  # the key moved while the child (still on A) was idle
            h.send({"id": 1, "method": "server/discover", "params": {}})
            assert h.response(1)["error"]["code"] == -32601
            assert not reads.calls and not seen, "a failed child on a key already rotated away must not trigger a verification"
            assert [row[2] for row in follow_log(z)] == ["respawn"]
        z = verified(tmp, "f17b")
        reads = Reads(usage_code=200)

        def rotated_meanwhile(pool, **kw):
            assert core.rotate_service("zzrot", 0, "credit")["rotated"]
            return core.handle_failure(pool, **reads.kw, **kw)

        with env(ROTATE_PROFILE=str(z.profile)), hosting(z, exit_fps=exit_file(z, "A"), handle=rotated_meanwhile) as h:
            h.send({"id": 1, "method": "server/discover", "params": {}})
            assert h.response(1)["error"]["code"] == -32601
            assert not reads.calls, "an already-rotated answer must not read the vendor"
            assert z.fp["B"] in (z.state_root / "follow.log").read_text(encoding="utf-8")


@check("follow.proxy-initiated-exits-are-not-rejections", "F18")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = verified(tmp, "f18a")
        reads, seen = Reads(usage_code=401), []
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z, handle=handler(reads, seen)) as h:
            handshake(h)
            h.send({"id": 30, "method": "tools/call", "params": {"name": "zzrot_search", "arguments": {"query": "slow:30"}}})
            wait_until(lambda: lines(z, "calls.log"), 10, "the call")
            h.close()
        assert not seen and not reads.calls, "host EOF with a request pending is not a startup rejection"
        z = verified(tmp, "f18b")
        reads, seen = Reads(usage_code=401), []
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z, retire_cap=0.4, handle=handler(reads, seen)) as h:
            handshake(h)
            h.send({"id": 30, "method": "tools/call", "params": {"name": "zzrot_search", "arguments": {"query": "slow:30"}}})
            wait_until(lambda: lines(z, "calls.log"), 10, "the call")
            old = pids(z)
            rotate_credit(z)
            call(h, 31)
            h.response(30)
            gone(old)
            time.sleep(0.3)
        assert not seen and not reads.calls and len(pids(z)) == 2, "a retirement kill is not a startup rejection"
        z = verified(tmp, "f18c")
        reads, seen = Reads(usage_code=401), []
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z, exit_fps=exit_file(z, "A"), handle=handler(reads, seen)) as h:
            h.send({"method": "notifications/initialized"})  # a probe-style launch: nothing pending when the child goes
            assert wait_until(lambda: h.thread.is_alive() is False, 10, "the proxy to follow its child out") is True
        assert h.code == 3 and not seen and not reads.calls and len(pids(z)) == 1, "a request-less exit must not verify or respawn"


@check("follow.startup-verify-limiter-shared", "F19")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = verified(tmp, "f19")
        script = "import sys, time; from rotation import follow; print(follow.claim_startup_verify(sys.argv[1] and __import__('pathlib').Path(sys.argv[1]), 'zzrot', int(time.time() * 1000)))"
        procs = [subprocess.Popen([sys.executable, "-c", script, str(z.state)], cwd=SKILL, stdout=subprocess.PIPE, text=True, env={**os.environ, "PYTHONPATH": str(SKILL)}) for _ in range(2)]  # noqa: S603
        results = sorted(p.communicate(timeout=60)[0].strip() for p in procs)
        assert results == ["False", "True"], f"two processes both claimed the startup verification: {results}"
        z = verified(tmp, "f19b")
        reads, seen = Reads(usage_code=200, delay=0.3), []
        with env(ROTATE_PROFILE=str(z.profile)):
            with hosting(z, exit_fps=exit_file(z, "A"), handle=handler(reads, seen), verify_wait=1.0) as one:
                one.send({"id": 1, "method": "server/discover", "params": {}})
                with hosting(z, exit_fps=exit_file(z, "A"), handle=handler(reads, seen), verify_wait=1.0) as two:
                    two.send({"id": 1, "method": "server/discover", "params": {}})
                    for host in (one, two):
                        assert host.response(1)["error"]["message"] == "server exited at startup"
        assert len(seen) == 1 and reads.calls == ["usage"], f"one verification for two proxies expected: {len(seen)} handle calls, reads {reads.calls}"
        assert core.KeyState(z.state).data["startup_verify_at_ms"].get("zzrot"), "the limiter timestamp must be in the state file"


@check("follow.startup-rescue-fits-the-connect-budget", "F20")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        z = verified(tmp, "f20a")
        reads, seen = Reads(usage_code=401), []
        began = time.monotonic()
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z, error_fps=exit_file(z, "A"), handle=handler(reads, seen)) as h:
            h.send({"id": 2, "method": "initialize", "params": INIT})
            assert "result" in h.response(2), "the held 401 must be rescued by the new child"
        assert time.monotonic() - began < follow.STARTUP_BUDGET, "the whole rescue must end well inside the host's 30 s connect timeout"
        assert seen[0]["headroom"] is False, "a startup rescue must not read every key's usage"
        rows = follow_log(z, phases=True)
        assert [row[2] for row in rows] == ["phase-held", "phase-claim", "phase-verify", "phase-answered"], rows
        assert rows[1][4] == "won" and rows[2][4].startswith("rotated:"), rows
        z = verified(tmp, "f20b")

        def stuck(pool, **kw):
            time.sleep(6)
            return {"reason": "rotated"}

        began = time.monotonic()
        with env(ROTATE_PROFILE=str(z.profile)), hosting(z, error_fps=exit_file(z, "A"), handle=stuck, startup_budget=1.5) as h:
            h.send({"id": 2, "method": "initialize", "params": INIT})
            assert h.response(2)["error"]["message"] == "server exited at startup"
        assert time.monotonic() - began < 5, "a stuck verification must be cut at the budget, not run to the host's timeout"
        assert any(row[2] == "phase-verify" and row[4].startswith("no-answer:") for row in follow_log(z, phases=True)), follow_log(z, phases=True)


@check("follow.startup-window-covers-a-cold-start-inside-the-budget", "F21")
def _():
    assert 10.0 < follow.STARTUP_WINDOW < follow.STARTUP_BUDGET < 30.0, "a 401 after a 10 s cold start must still be a startup rejection, and the rescue must end before the host's 30 s connect timeout"
