"""`rotate.py run <vendor> --follow`: a stdio proxy between the host and one MCP server child holding the live key.

It relays line-delimited JSON-RPC between the host (stdin, stdout) and one child. A reply to a `tools/call` that is flagged
(`isError`, or a JSON-RPC error) is held while one gate worker thread asks `core.check`; a mark written means the live key
moved, so the worker answers every pending id with `key rotated; retry once`, stops the child, starts one on the new live
key and replays the host's handshake. With no live key the proxy stays up with no child (spent mode) and starts the real
server by itself when a key is live again. Stdlib only; never prints a key.
"""

import contextlib
import ctypes
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time

from rotation import core

STARTUP_WINDOW = 20.0  # a child that exits this soon, before answering, with a request pending, was rejected at startup (a cold bunx start can take 10 s)
STARTUP_BUDGET = 22.0  # seconds from spawn for a startup rescue to decide: the host gives up on the connect at 30
INIT_WAIT = 30.0  # how long a restart waits for the new child to answer the replayed initialize
SHUTDOWN_WAIT = 2.0
MAX_RESCUES = 3
TICK = 30.0  # the longest the spent-mode tick sleeps before it re-reads the marks
PRIVATE = "rotate-"  # ids of messages the proxy itself sends to a child; their responses never reach the host
ROTATED = "key rotated; retry once"


def key(ident):
    return json.dumps(ident)


def error_line(ident, message, code=-32000):
    return json.dumps({"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}).encode("utf-8")


def result_line(ident, result):
    return json.dumps({"jsonrpc": "2.0", "id": ident, "result": result}).encode("utf-8")


def text_result(ident, text):
    return result_line(ident, {"isError": True, "content": [{"type": "text", "text": text}]})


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

    One job per child, so a child's whole bun -> node chain can be killed alone.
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


# ---------------------------------------------------------------- the proxy


class Child:
    def __init__(self, proc, keyline, job):
        self.proc, self.keyline, self.fp, self.job = proc, keyline, keyline.fp, job
        self.spawned = time.monotonic()
        self.stopping = False  # the proxy closed it on purpose: never a startup rejection
        self.answered = False
        self.write_lock = threading.Lock()
        self.drain = None  # the stderr relay thread; teardown joins it so the child's last words reach the host

    def send(self, raw):
        try:
            with self.write_lock:
                self.proc.stdin.write(raw + b"\n")
                self.proc.stdin.flush()
        except (OSError, ValueError):
            return False
        return True


class Proxy:
    def __init__(self, vendor, host_in, host_out):
        self.vendor, self.entry = vendor, core.load_vendors()[vendor]
        self.host_in, self.host_out = host_in, host_out
        self.lock = threading.RLock()  # current, pending, server_requests; held briefly, never while writing to a child
        self.route = threading.RLock()  # held by the host thread while it registers and forwards a request, and by the worker across a child change
        self.out_lock = threading.Lock()
        self.done, self.wake = threading.Event(), threading.Event()
        self.exit_code = None
        self.current = None
        self.pending = {}  # id key -> (id, method, raw request, child)
        self.server_requests = {}  # id key of a server-initiated request -> the child that sent it
        self.initialize = self.initialized = None
        self.waiters = {}
        self.private = 0
        self.rescues = 0
        self.jobs = queue.Queue()

    # ---- plumbing

    def finish(self, code):
        if self.exit_code is None:
            self.exit_code = code
        self.done.set()
        self.wake.set()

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

    def answer(self, ident, method, text):
        """A `tools/call` gets an `isError` result; any other method a JSON-RPC error."""
        self.to_host(text_result(ident, text) if method == "tools/call" else error_line(ident, text))

    def spent_text(self):
        resets = core.earliest_reset(self.vendor)
        return f"all {self.vendor} keys spent; first resets {core.iso(resets) if resets else 'unknown'}"

    def spent_reply(self, ident, method, raw):
        """What a proxy with no child answers: it keeps the host connected until a key is live again."""
        if method == "initialize":
            params = json.loads(raw).get("params")
            version = (params.get("protocolVersion") if isinstance(params, dict) else None) or "2025-06-18"
            self.to_host(result_line(ident, {"protocolVersion": version, "capabilities": {"tools": {"listChanged": True}}, "serverInfo": {"name": f"rotate-{self.vendor}", "version": "1"}}))
        elif method == "ping":
            self.to_host(result_line(ident, {}))
        elif method == "tools/list":
            self.to_host(result_line(ident, {"tools": []}))
        else:
            self.answer(ident, method, self.spent_text())

    def enter_spent(self):
        with self.lock:
            self.current = None
        core.log_event("spent", self.vendor, None)
        self.wake.set()

    # ---- children

    def launch(self, keyline):
        kwargs = {"start_new_session": True} if sys.platform != "win32" else {}
        try:
            proc = core.spawn(self.entry["command"], core.child_env(self.vendor, keyline.key), subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs)
        except OSError as exc:
            print(f"rotate: {exc}", file=sys.stderr, flush=True)
            self.finish(127)
            return None
        job = None
        if sys.platform == "win32":
            try:
                job = Job(proc)
            except OSError as exc:
                print(f"warning: job object failed ({exc}); falling back to taskkill /T", file=sys.stderr, flush=True)
        child = Child(proc, keyline, job)
        threading.Thread(target=self.child_loop, args=(child,), daemon=True).start()
        child.drain = threading.Thread(target=self.drain_stderr, args=(child,), daemon=True)
        child.drain.start()
        return child

    def begin(self, keyline, event, skip_initialize=False):
        """Gate worker (or `run`) holding `route`: start a child on `keyline`, make it current, replay the host's handshake."""
        if self.done.is_set():
            return None
        child = self.launch(keyline)
        if child is None:
            return None
        if self.done.is_set():  # teardown ran between the check above and the launch: nobody else will stop this child
            self.stop(child)
            return None
        with self.lock:
            self.current = child
        core.log_event(event, self.vendor, keyline)
        if not skip_initialize:
            self.replay(child)
        return child

    def replay(self, child):
        """Hand the new child what the host sent as its handshake, with a private id for the initialize."""
        if self.initialize is None:
            return
        ident = self.private_id("init")
        event = self.waiters[ident] = threading.Event()
        child.send(json.dumps({**json.loads(self.initialize), "id": ident}).encode("utf-8"))
        deadline = time.monotonic() + INIT_WAIT
        while not event.wait(0.05) and child.proc.poll() is None and time.monotonic() < deadline:
            pass
        if self.initialized is not None:
            child.send(self.initialized)

    def stop(self, child):
        child.stopping = True
        with contextlib.suppress(OSError, ValueError):
            child.proc.stdin.close()
        with contextlib.suppress(subprocess.TimeoutExpired):
            child.proc.wait(timeout=SHUTDOWN_WAIT)
        kill_tree(child.proc, child.job)

    def drain_stderr(self, child):
        with contextlib.suppress(OSError, ValueError):
            for chunk in iter(lambda: child.proc.stderr.read1(65536), b""):
                sys.stderr.buffer.write(chunk)
                sys.stderr.buffer.flush()

    # ---- lifecycle

    def run(self):
        threading.Thread(target=self.gate_loop, daemon=True).start()
        live = core.resolve(self.vendor)
        with self.route:
            if live is None:
                self.enter_spent()
            else:
                self.begin(live, "start")
        threading.Thread(target=self.host_loop, daemon=True).start()
        threading.Thread(target=self.tick_loop, daemon=True).start()
        self.done.wait()
        self.teardown()
        return 0 if self.exit_code is None else self.exit_code

    def teardown(self):
        child = self.current
        if child is not None:
            self.stop(child)
            if child.drain is not None:
                child.drain.join(timeout=1.0)

    def tick_loop(self):
        """Spent mode: re-read the marks when the earliest one ends (after 7 days, or at a sooner vendor reset) or after TICK."""
        while not self.done.is_set():
            wait = TICK
            if self.current is None:
                if core.resolve(self.vendor) is not None:
                    self.jobs.put(("recover", None))
                else:
                    until = core.earliest_reset(self.vendor)
                    if until is not None:
                        wait = min(TICK, max(0.05, (until - core.utcnow()).total_seconds() + 0.5))
            self.wake.wait(wait)
            self.wake.clear()

    # ---- host side

    def host_loop(self):
        try:
            for raw in iter(self.host_in.readline, b""):
                raw = raw.rstrip(b"\r\n")
                if raw:
                    self.from_host(raw)
        finally:
            self.finish(0)

    def sync(self):
        """Before a request: when the live key is not the child's (a `next`, a mark from elsewhere, a recovery), change child first."""
        child, live = self.current, core.resolve(self.vendor)
        if child is None and live is None or child is not None and live is not None and live.fp == child.fp:
            return
        done = threading.Event()
        self.jobs.put(("swap", child, done) if child is not None else ("recover", done))
        done.wait()

    def from_host(self, raw):
        try:
            msg = json.loads(raw)
        except ValueError:
            msg = None
        if not isinstance(msg, dict):
            child = self.current
            if child is not None:
                child.send(raw)
            return
        method, ident = msg.get("method"), msg.get("id")
        if method is None:  # the host's answer to a server-initiated request: only to the child that asked
            with self.lock:
                child = self.server_requests.pop(key(ident), None)
            if child is not None:
                child.send(raw)
            return
        if ident is None:
            with self.lock:
                if method == "notifications/initialized" and self.initialized is None:
                    self.initialized = raw
                child = self.current
            if child is not None:
                child.send(raw)
            return
        if method not in ("initialize", "server/discover"):
            self.sync()
        with self.route:
            with self.lock:
                child = self.current
                if method == "initialize" and self.initialize is None:
                    self.initialize = raw
                if child is not None:
                    self.pending[key(ident)] = (ident, method, raw, child)
            if child is None:
                self.spent_reply(ident, method, raw)
            else:
                child.send(raw)

    # ---- child side

    def child_loop(self, child):
        for raw in iter(child.proc.stdout.readline, b""):
            raw = raw.rstrip(b"\r\n")
            if raw:
                self.from_child(child, raw)
        self.child_gone(child)

    def in_window(self, child):
        return child is self.current and not child.stopping and not child.answered and self.rescues < MAX_RESCUES and time.monotonic() - child.spawned <= STARTUP_WINDOW

    def from_child(self, child, raw):
        try:
            msg = json.loads(raw)
        except ValueError:
            msg = None
        if not (isinstance(msg, dict) and msg.get("method") is None and "error" in msg):
            child.answered = True  # only a success proves the key
        if not isinstance(msg, dict):
            if child is self.current:
                self.to_host(raw)
            return
        method, ident = msg.get("method"), msg.get("id")
        if method is None:  # a response
            if isinstance(ident, str) and ident.startswith(PRIVATE):
                event = self.waiters.pop(ident, None)
                if event:
                    event.set()
                return
            with self.lock:
                entry = self.pending.get(key(ident))
            if entry is None or entry[3] is not child:
                return  # answered already by a swap, or from a child that is gone
            if entry[1] == "tools/call" and core.flagged_text_mcp(msg) is not None and core.rotates(self.vendor):
                self.jobs.put(("reply", child, msg, raw))
                return
            if entry[1] == "initialize" and "error" in msg and self.in_window(child):
                self.jobs.put(("rescue", child, msg, None))
                return
            with self.lock:
                self.pending.pop(key(ident), None)
            self.to_host(raw)
        elif ident is not None:  # a server-initiated request
            if child is self.current:
                with self.lock:
                    self.server_requests[key(ident)] = child
                self.to_host(raw)
        elif child is self.current:
            self.to_host(raw)

    def child_gone(self, child):
        with contextlib.suppress(subprocess.TimeoutExpired):
            child.proc.wait(timeout=SHUTDOWN_WAIT)
        code = child.proc.returncode
        if self.done.is_set() or child.stopping:
            return
        with self.lock:
            if child is not self.current:
                return
            startup = bool(self.pending) and self.in_window(child)
        if startup:
            self.jobs.put(("rescue", child, None, code))
        else:
            self.fail_exit(child, code)

    def fail_exit(self, child, code):
        """Any child exit the proxy did not ask for: answer every pending id, log it, exit with the child's code (the host restarts the server)."""
        with self.lock:
            lost = list(self.pending.values())
            self.pending.clear()
        for ident, method, _raw, _child in lost:
            self.answer(ident, method, "server exited")
        core.log_event("exit", self.vendor, child.keyline, f"code {code}")
        self.finish(code or 0)

    # ---- the gate worker: the only thread that calls core.check or changes child

    def gate_loop(self):
        while True:
            job = self.jobs.get()
            done = job[-1] if isinstance(job[-1], threading.Event) else None
            try:
                {"swap": self.job_swap, "recover": self.job_recover, "reply": self.job_reply, "rescue": self.job_rescue}[job[0]](*job[1:])
            except Exception as exc:  # noqa: BLE001 - the worker must outlive one bad job
                print(f"rotate: gate worker: {type(exc).__name__}", file=sys.stderr, flush=True)
            finally:
                if done is not None:
                    done.set()

    def job_swap(self, child, _done):
        self.swap(child, ROTATED)

    def job_recover(self, _done):
        with self.route:
            if self.current is not None or self.done.is_set():
                return
            live = core.resolve(self.vendor)
            if live is None:
                return
            child = self.begin(live, "start")
            if child is not None and self.initialize is not None:
                self.to_host(json.dumps({"jsonrpc": "2.0", "method": "notifications/tools/list_changed"}).encode("utf-8"))

    def job_reply(self, child, msg, raw):
        """A flagged `tools/call` reply, held: swap when the key already moved, or the reply or one usage call writes a mark; else release it unchanged."""
        ident = msg.get("id")
        live = core.resolve(self.vendor)
        if child is self.current and not self.moved(child, live):
            if not core.mark_spent_reply(self.vendor, child.keyline, msg) and core.check(self.vendor, child.keyline, core.flagged_text_mcp(msg)) is None:
                if self.take(ident, child) is not None:
                    self.to_host(raw)
                return
        self.swap(child, ROTATED)
        entry = self.take(ident, child)
        if entry is not None:
            self.answer(entry[0], entry[1], ROTATED)

    def take(self, ident, child):
        """Pop the pending entry of `ident` only when `child` is the one it was sent to: a replayed id on a newer child stays."""
        with self.lock:
            entry = self.pending.get(key(ident))
            if entry is None or entry[3] is not child:
                return None
            del self.pending[key(ident)]
            return entry

    def moved(self, child, live):
        """True when `child` is current and the live key `live` (from `core.resolve`) is not its own: the one guard of every rotation."""
        return child is self.current and (live is None or live.fp != child.fp)

    def swap(self, child, text):
        """Acts only when `moved`: one rotation, however many jobs it triggers."""
        with self.route:
            with self.lock:
                live = core.resolve(self.vendor)
                if not self.moved(child, live):
                    return
                lost = list(self.pending.values())
                self.pending.clear()
                self.server_requests.clear()
                self.current = None
            for ident, method, _raw, _child in lost:
                self.answer(ident, method, text)
            self.stop(child)
            if live is None:
                self.enter_spent()
            else:
                self.begin(live, "rotated")

    def job_rescue(self, child, held, code):
        """A server that refuses to start on its key makes no tool call: one check decides whether to restart on another key."""
        with self.lock:
            if child is not self.current or child.stopping or self.done.is_set():
                return
        live = core.resolve(self.vendor)
        if live is not None and live.fp == child.fp:
            left = min(core.USAGE_DEADLINE, STARTUP_BUDGET - (time.monotonic() - child.spawned))
            if left >= 1:
                text = core.flagged_text_mcp(held) if held else f"server exited at startup (code {code})"
                core.check(self.vendor, child.keyline, text, left)
            live = core.resolve(self.vendor)
        if live is not None and live.fp == child.fp:  # no mark: the key is not at fault
            if held is None:
                self.fail_exit(child, code)
            else:
                with self.lock:
                    self.pending.pop(key(held.get("id")), None)
                self.to_host(json.dumps(held).encode("utf-8"))
            return
        self.rescues += 1
        with self.route:
            with self.lock:
                if child is not self.current:
                    return
                resend = list(self.pending.values())
                self.pending.clear()
                self.current = None
            self.stop(child)
            if live is None:
                self.enter_spent()
                for ident, method, raw, _child in resend:
                    self.spent_reply(ident, method, raw)
                return
            new = self.begin(live, "rotated", skip_initialize=any(method == "initialize" for _i, method, _r, _c in resend))
            if new is None:
                return
            for ident, method, raw, _child in resend:
                with self.lock:
                    self.pending[key(ident)] = (ident, method, raw, new)
                new.send(raw)


def run_follow(vendor):
    """Run the proxy on this process's stdin and stdout, then exit with its code. `os._exit`: the host thread may still be blocked
    reading stdin, and a normal interpreter shutdown aborts on that held lock."""
    code = Proxy(vendor, sys.stdin.buffer, sys.stdout.buffer).run()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
