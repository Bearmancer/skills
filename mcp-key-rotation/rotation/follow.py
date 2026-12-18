"""`rotate.py --follow --run <child>`: a stdio proxy that moves the next request to a child holding the new key.

The proxy relays line-delimited JSON-RPC between the host (stdin, stdout) and one MCP server child. It has no
classifier and never replays a call: the hook or plugin rotates the key and tells the model to retry; the proxy
only notices, before forwarding a request, that the active key's fingerprint is not the one its child started
with, spawns a new child, replays what the client sent as its handshake, and routes every later request to it.
The old child (retiring) finishes the ids already in flight, bounded by a cap. Stdlib only; never prints a key.
"""

import contextlib
import ctypes
import json
import re
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from rotation import core

RETIRE_CAP = 1800.0  # seconds a retiring child may keep an in-flight call before it is killed
STARTUP_WINDOW = 20.0  # a child that exits this soon, before answering, with a request pending, was rejected at startup (a cold uv or bunx start under load can take 10 s before the bridge answers)
AUTH_ERROR = re.compile(r"\b401\b")
STARTUP_VERIFY_MS = 60_000  # one startup-triggered verification per pool per minute, shared through keystate
STARTUP_BUDGET = 22.0  # seconds from spawn for a startup rescue to decide: the host gives up on the connect at 30
INIT_WAIT = 30.0  # how long a respawn waits for the new child to answer the replayed initialize
SHUTDOWN_WAIT = 2.0
MAX_RESCUES = 3
PRIVATE = "rotate-"  # ids of messages the proxy itself sends to a child; their responses never reach the host
LISTEN = "subscriptions/listen"
ACK = "notifications/subscriptions/acknowledged"
SUBSCRIPTION_ID = "io.modelcontextprotocol/subscriptionId"
RESTARTED = "server restarted: key rotated; retry"
RELAYED_WHILE_RETIRING = ("notifications/progress", "notifications/message")


def key(ident):
    return json.dumps(ident)


def error_line(ident, message, code=-32000):
    return json.dumps({"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}).encode("utf-8")


# ---------------------------------------------------------------- process tree control


class _Basic(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", ctypes.c_uint32),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", ctypes.c_uint32),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", ctypes.c_uint32),
        ("SchedulingClass", ctypes.c_uint32),
    ]


class _Extended(ctypes.Structure):
    _fields_ = [
        ("Basic", _Basic),
        ("IoInfo", ctypes.c_uint64 * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class Job:
    """A Windows Job Object with kill-on-close: when the proxy dies, however it dies, the child tree dies with it.

    One job per child, so a retiring child's whole uv -> python -> node chain can be killed alone.
    """

    def __init__(self, proc):
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = ctypes.c_void_p
        k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        k32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        k32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        k32.TerminateJobObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        self._k32 = k32
        self._handle = k32.CreateJobObjectW(None, None)
        if not self._handle:
            raise OSError("CreateJobObjectW failed")
        info = _Extended()
        info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k32.SetInformationJobObject(self._handle, 9, ctypes.byref(info), ctypes.sizeof(info)) or not k32.AssignProcessToJobObject(self._handle, int(proc._handle)):  # noqa: SLF001
            self.close()
            raise OSError("job object setup failed")

    def kill(self):
        if self._handle:
            self._k32.TerminateJobObject(self._handle, 1)
            self.close()

    def close(self):
        if self._handle:
            handle, self._handle = self._handle, None
            self._k32.CloseHandle(handle)


def kill_tree(proc, job=None):
    """Kill a child and everything it started: the job object, else `taskkill /T` (Windows); the process group (POSIX)."""
    if sys.platform == "win32":
        if job is not None:
            job.kill()
        else:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, check=False)
        return
    for sig in (signal.SIGTERM, signal.SIGKILL):
        with contextlib.suppress(OSError):
            os.killpg(proc.pid, sig)
        if sig == signal.SIGTERM:
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(timeout=0.5)
    with contextlib.suppress(OSError):
        proc.kill()


# ---------------------------------------------------------------- the shared startup-verify limiter


def claim_startup_verify(state_path, pool, now_ms, window_ms=STARTUP_VERIFY_MS):
    """True for exactly one caller per window across processes: the timestamp lives in keystate under rotation_lock."""
    state = core.KeyState(state_path)
    with core.rotation_lock(state.lock_dir, pool):
        state.refresh()
        last = int(state.data["startup_verify_at_ms"].get(pool, 0))
        if last and now_ms - last < window_ms:
            return False
        state._mutate(lambda d: d["startup_verify_at_ms"].__setitem__(pool, now_ms))  # noqa: SLF001
        return True


# ---------------------------------------------------------------- the proxy


class Child:
    def __init__(self, proc, fp, job):
        self.proc, self.fp, self.job = proc, fp, job
        self.spawned, self.spawned_ms = time.monotonic(), int(time.time() * 1000)
        self.pending = {}  # id key -> (method, raw request line); listen requests are not here
        self.retiring = False
        self.deadline = None
        self.stopping = False  # the proxy closed it on purpose: never a startup rejection
        self.answered = False
        self.ack_swallow = set()
        self.write_lock = threading.Lock()

    def busy(self):
        """True while a call (not a `server/discover` probe) is in flight, which keeps a retiring child alive."""
        return any(method != "server/discover" for method, _raw in self.pending.values())

    def send(self, raw):
        try:
            with self.write_lock:
                self.proc.stdin.write(raw + b"\n")
                self.proc.stdin.flush()
        except (OSError, ValueError):
            return False
        return True


class Proxy:
    def __init__(self, cmd, *, info, pool, client, host_in, host_out, state_root, state_path, env_path=None, handle=None, retire_cap=RETIRE_CAP, startup_window=STARTUP_WINDOW, init_wait=INIT_WAIT, verify_wait=20.0, startup_budget=STARTUP_BUDGET):
        self.cmd, self.info, self.pool, self.client = cmd, info, pool, client
        self.host_in, self.host_out = host_in, host_out
        self.state_root, self.state_path, self.env_path = state_root, state_path, env_path
        self.handle = handle or core.handle_failure
        self.retire_cap, self.startup_window, self.init_wait, self.verify_wait, self.startup_budget = retire_cap, startup_window, init_wait, verify_wait, startup_budget
        self.lock = threading.RLock()  # the maps below; held briefly, never while writing to a child
        self.route = threading.RLock()  # serialises what the host thread and a startup rescue send to the current child
        self.out_lock = threading.Lock()
        self.done = threading.Event()
        self.exit_code = None
        self.children = []
        self.current = None
        self.owner = {}  # id key -> the child that owns the answer (listen ids included)
        self.server_requests = {}  # id key of a server-initiated request -> the child that sent it
        self.listens = {}  # id key -> (id, raw listen request)
        self.initialize = self.initialized = self.log_level = None
        self.subscriptions = {}
        self.handshake_open = True
        self.waiters = {}
        self.private = 0
        self.rescuing = False
        self.rescues = 0
        self.rescue_t0 = None

    # ---- plumbing

    def log(self, event, old_fp, new_fp, pid):
        with contextlib.suppress(OSError):
            path = Path(self.state_root) / "follow.log"
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(f"{int(time.time() * 1000)} {self.pool} {event} {old_fp} {new_fp} {pid}\n")

    def phase(self, name, child, detail="-"):
        """A timestamped startup-rescue line in follow.log: `phase-<name> +<seconds since the child spawned> <detail> <child pid>`."""
        self.log(f"phase-{name}", f"+{time.monotonic() - child.spawned:.1f}s", detail, child.proc.pid)

    def finish(self, code):
        if self.exit_code is None:
            self.exit_code = code
        self.done.set()

    def to_host(self, raw):
        try:
            with self.out_lock:
                self.host_out.write(raw + b"\n")
                self.host_out.flush()
        except (OSError, ValueError):
            self.finish(0)

    def private_id(self, kind):
        self.private += 1
        return f"{PRIVATE}{kind}-{self.private}"

    def active(self):
        value = core.get_active_value(self.info["env"], self.info.get("store"))
        return value, (core.fingerprint(value) if value else None)

    def spawn(self, value):
        env = {**os.environ, self.info["env"]: value} if value else None
        kwargs = {"start_new_session": True} if sys.platform != "win32" else {}
        proc = subprocess.Popen(self.cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env, **kwargs)  # noqa: S603
        job = None
        if sys.platform == "win32":
            try:
                job = Job(proc)
            except OSError as exc:
                print(f"warning: job object failed ({exc}); falling back to taskkill /T", file=sys.stderr, flush=True)
        fp = core.fingerprint(value) if value else None
        child = Child(proc, fp, job)
        with contextlib.suppress(OSError):
            core.register_child(self.state_root, self.pool, self.client, fp)
        with self.lock:
            self.children.append(child)
        threading.Thread(target=self.child_loop, args=(child,), daemon=True).start()
        return child

    # ---- host side

    def start(self):
        value, _fp = self.active()
        self.current = self.spawn(value)
        threading.Thread(target=self.host_loop, daemon=True).start()
        threading.Thread(target=self.housekeeping, daemon=True).start()

    def run(self):
        self.start()
        self.done.wait()
        self.teardown()
        return 0 if self.exit_code is None else self.exit_code

    def host_loop(self):
        try:
            for raw in iter(self.host_in.readline, b""):
                raw = raw.rstrip(b"\r\n")
                if raw:
                    self.from_host(raw)
        finally:
            self.finish(0)

    def from_host(self, raw):
        try:
            msg = json.loads(raw)
        except ValueError:
            msg = None
        if not isinstance(msg, dict):
            self.current.send(raw)
            return
        method, ident = msg.get("method"), msg.get("id")
        if method is None:  # the host's answer to a server-initiated request
            with self.lock:
                child = self.server_requests.pop(key(ident), self.current)
            child.send(raw)
            return
        if ident is None:
            self.notification_from_host(method, msg, raw)
            return
        if method not in ("server/discover", "initialize") and not self.rescuing:
            self.check_rotation()
        with self.route:
            with self.lock:
                child = self.current
                if method not in ("server/discover", "initialize"):
                    self.handshake_open = False
                if method == "initialize" and self.handshake_open and self.initialize is None:
                    self.initialize = raw
                elif method == "logging/setLevel":
                    self.log_level = raw
                elif method == "resources/subscribe":
                    self.subscriptions[json.dumps((msg.get("params") or {}).get("uri"))] = raw
                elif method == "resources/unsubscribe":
                    self.subscriptions.pop(json.dumps((msg.get("params") or {}).get("uri")), None)
                self.owner[key(ident)] = child
                if method == LISTEN:
                    self.listens[key(ident)] = (ident, raw)
                else:
                    child.pending[key(ident)] = (method, raw)
            child.send(raw)

    def notification_from_host(self, method, msg, raw):
        with self.route:
            with self.lock:
                if method == "notifications/initialized" and self.handshake_open and self.initialized is None:
                    self.initialized = raw
                target = self.current
                if method == "notifications/cancelled":
                    rid = key((msg.get("params") or {}).get("requestId"))
                    target = self.owner.get(rid, self.current)
                    self.listens.pop(rid, None)
            target.send(raw)

    # ---- child side

    def child_loop(self, child):
        for raw in iter(child.proc.stdout.readline, b""):
            raw = raw.rstrip(b"\r\n")
            if raw:
                self.from_child(child, raw)
        self.child_gone(child)

    def from_child(self, child, raw):
        try:
            msg = json.loads(raw)
        except ValueError:
            msg = None
        if self.startup_error(child, msg):
            threading.Thread(target=self.startup_rejected, args=(child,), daemon=True).start()
            return
        child.answered = child.answered or not (isinstance(msg, dict) and msg.get("method") is None and "error" in msg)  # only a success proves the key
        if child.answered and self.rescue_t0 is not None and child is self.current:
            self.phase("answered", child, f"{time.monotonic() - self.rescue_t0:.1f}s")
            self.rescue_t0 = None
        if not isinstance(msg, dict):
            if child is self.current:
                self.to_host(raw)
            return
        method, ident = msg.get("method"), msg.get("id")
        retire = refuse = False
        with self.lock:
            if method is None:  # a response
                if isinstance(ident, str) and ident.startswith(PRIVATE):
                    event = self.waiters.pop(ident, None)
                    if event:
                        event.set()
                    return
                if self.owner.get(key(ident)) is not child:
                    return
                self.owner.pop(key(ident), None)
                child.pending.pop(key(ident), None)
                self.listens.pop(key(ident), None)
                retire = child.retiring and not child.busy()
                relay = True
            elif ident is not None:  # a server-initiated request
                if child is self.current:
                    self.server_requests[key(ident)] = child
                    relay = True
                else:
                    refuse = True
                    relay = False
            else:
                relay = self.relay_notification(child, method, msg)
        if refuse:
            child.send(error_line(ident, RESTARTED))
        if relay:
            self.to_host(raw)
        if retire:
            self.stop_async(child)

    def relay_notification(self, child, method, msg):
        params = msg.get("params") or {}
        if method == "notifications/cancelled":
            return self.owner.get(key(params.get("requestId"))) is child
        if method == ACK and child.ack_swallow:
            sub = (params.get("_meta") or {}).get(SUBSCRIPTION_ID)
            hit = key(sub) if sub is not None else next(iter(child.ack_swallow))
            if hit in child.ack_swallow:
                child.ack_swallow.discard(hit)
                return False
        if child.retiring:
            return method in RELAYED_WHILE_RETIRING
        return child is self.current

    # ---- rotation

    def check_rotation(self):
        value, fp = self.active()
        if fp and fp != self.current.fp:
            self.respawn(value, fp, "respawn")

    def replay(self, new, resend=()):
        """Hand the new child what the client sent as its handshake, then its session state. Never `server/discover`."""
        if self.initialize is not None and not any(method == "initialize" for _k, (method, _r) in resend):
            ident = self.private_id("init")
            event = self.waiters[ident] = threading.Event()
            new.send(json.dumps({**json.loads(self.initialize), "id": ident}).encode("utf-8"))
            deadline = time.monotonic() + self.init_wait
            while not event.wait(0.05) and new.proc.poll() is None and time.monotonic() < deadline:
                pass
            if self.initialized is not None:
                new.send(self.initialized)
        for raw in [self.log_level, *self.subscriptions.values()]:
            if raw is not None:
                new.send(json.dumps({**json.loads(raw), "id": self.private_id("replay")}).encode("utf-8"))

    def respawn(self, value, fp, event, resend=()):
        old = self.current
        try:
            new = self.spawn(value)
        except OSError as exc:
            print(f"error: respawn failed: {type(exc).__name__}", file=sys.stderr, flush=True)
            self.fail_pending(old, "server restart failed")
            self.finish(1)
            return
        self.log(event, old.fp, fp, new.proc.pid)
        self.replay(new, resend)
        with self.route:
            with self.lock:
                listens = list(self.listens.items())
                for ident_key, _entry in listens:
                    self.owner[ident_key] = new
                    new.ack_swallow.add(ident_key)
                self.current = new
                old.retiring, old.deadline = True, time.monotonic() + self.retire_cap
                for ident_key, (method, raw) in resend:
                    new.pending[ident_key] = (method, raw)
                    self.owner[ident_key] = new
                old.pending = {k: v for k, v in old.pending.items() if k not in dict(resend)}
                idle = not old.busy()
            for _ident_key, (ident, raw) in listens:
                old.send(json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": ident}}).encode("utf-8"))
                new.send(raw)
            for _ident_key, (_method, raw) in resend:
                new.send(raw)
        if idle:
            self.stop_async(old)

    def stop_async(self, child):
        threading.Thread(target=self.stop, args=(child,), daemon=True).start()

    def stop(self, child):
        child.stopping = True
        with contextlib.suppress(OSError, ValueError):
            child.proc.stdin.close()
        with contextlib.suppress(subprocess.TimeoutExpired):
            child.proc.wait(timeout=SHUTDOWN_WAIT)
        kill_tree(child.proc, child.job)

    def fail_pending(self, child, message):
        with self.lock:
            lost = list(child.pending)
            child.pending = {}
            for ident_key in lost:
                self.owner.pop(ident_key, None)
        for ident_key in lost:
            self.to_host(error_line(json.loads(ident_key), message))

    def housekeeping(self):
        while not self.done.wait(0.05):
            with self.lock:
                late = [c for c in self.children if c.retiring and not c.stopping and c.deadline is not None and time.monotonic() > c.deadline]
            for child in late:
                child.stopping = True
                self.fail_pending(child, RESTARTED)
                self.stop_async(child)

    def teardown(self):
        with self.lock:
            kids = list(self.children)
        for child in kids:
            child.stopping = True
            with contextlib.suppress(OSError, ValueError):
                child.proc.stdin.close()
        deadline = time.monotonic() + SHUTDOWN_WAIT
        for child in kids:
            with contextlib.suppress(subprocess.TimeoutExpired):
                child.proc.wait(timeout=max(0.0, deadline - time.monotonic()))
        for child in kids:
            kill_tree(child.proc, child.job)

    # ---- a child that exited

    def child_gone(self, child):
        with contextlib.suppress(subprocess.TimeoutExpired):
            child.proc.wait(timeout=SHUTDOWN_WAIT)
        code = child.proc.returncode
        with self.lock:
            current = child is self.current
            startup = current and not child.stopping and not child.answered and bool(child.pending) and time.monotonic() - child.spawned <= self.startup_window and not self.done.is_set()
            if startup:
                self.rescuing = True
        if self.done.is_set() or child.stopping:
            return
        if startup:
            self.startup_rejected(child)
            return
        self.fail_pending(child, "server exited")
        if current:
            self.finish(code or 0)

    def startup_error(self, child, msg):
        """A bridge that stays up and answers an upstream 401 before any success is a startup rejection too; hold the error."""
        with self.lock:
            hit = isinstance(msg, dict) and msg.get("method") is None and AUTH_ERROR.search(str((msg.get("error") or {}).get("message"))) and child is self.current and not child.stopping and not child.answered and not self.rescuing and bool(child.pending) and time.monotonic() - child.spawned <= self.startup_window and not self.done.is_set()
            self.rescuing = self.rescuing or hit
        return hit

    def startup_rejected(self, child):
        """A server that refuses to start on its key makes no tool call, so no hook sees it: rotate here."""
        self.phase("held", child)
        self.rescue_t0 = time.monotonic()
        try:
            answer = self.decide_startup(child)
            if answer is not None and self.rescues < MAX_RESCUES:
                self.rescues += 1
                value, fp = self.active()
                with self.lock:
                    resend = list(child.pending.items())
                self.respawn(value, fp, "startup-reject" if answer == "rotated" else "respawn", resend)
                return
        finally:
            self.rescuing = False
        self.fail_pending(child, "server exited at startup")
        self.finish(1)

    def decide_startup(self, child):
        """The answer that lets the proxy respawn ('rotated', 'already-rotated', 'stale-child'), or None."""
        _value, fp = self.active()
        if fp and fp != child.fp:
            self.phase("decided", child, "already-rotated")
            return "already-rotated"  # rotated away already: respawn on the current key without verifying
        left = self.startup_budget - (time.monotonic() - child.spawned)
        claimed = claim_startup_verify(self.state_path, self.pool, int(time.time() * 1000))
        self.phase("claim", child, "won" if claimed else "lost")
        if not claimed:
            deadline = time.monotonic() + max(0.0, min(self.verify_wait, left))  # another proxy owns the verification; follow its outcome
            while time.monotonic() < deadline:
                _value, fp = self.active()
                if fp and fp != child.fp:
                    self.phase("decided", child, "already-rotated")
                    return "already-rotated"
                time.sleep(0.1)
            self.phase("decided", child, "claim-lost-timeout")
            return None
        began, box = time.monotonic(), {}

        def run():
            box["reason"] = self.handle(self.pool, client=self.client, route="mcp", cls="bad_key", call_started=child.spawned_ms, env_path=self.env_path, state_root=self.state_root, headroom=False)["reason"]  # no per-key usage reads: the rescue must fit the host's connect timeout

        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        worker.join(max(1.0, self.startup_budget - (time.monotonic() - child.spawned)))
        answer = box.get("reason", "no-answer")
        self.phase("verify", child, f"{answer}:{time.monotonic() - began:.1f}s")
        _value, fp = self.active()
        return answer if answer in ("rotated", "already-rotated", "stale-child") and fp and fp != child.fp else None


def run_follow(cmd, *, info, pool, client, state_root, state_path, env_path=None, handle=None, **kwargs):
    """Run the proxy on this process's stdin and stdout; returns the exit code."""
    proxy = Proxy(cmd, info=info, pool=pool, client=client, host_in=sys.stdin.buffer, host_out=sys.stdout.buffer, state_root=state_root, state_path=state_path, env_path=env_path, handle=handle, **kwargs)
    return proxy.run()
