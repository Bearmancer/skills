"""The gate, negative, log and follow cases: `rotate.py run <vendor> --follow` driven as a process against `stub_mcp.py`.

Registered into the same bar as `selfcheck.py` (it imports this module just before its last case). Each case builds a temp
HOME and a temp copy of the skill whose `vendors.json` runs the stub for every vendor and whose usage URLs hit a 127.0.0.1
stub. A case that needs a short timer patches the constant in its temp copy of `follow.py` or `core.py`: no production
seam. Nothing here touches the network, the real HOME or a real key.
"""

import contextlib
import ctypes
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import timedelta

from rotation import core
from rotation.selfcheck import LOG, Box, check, fire, pair, tav, zen

ROTATED = "key rotated; retry once"
SPENT_BODY = {
    "tavily": tav(1000, 1000),
    "firecrawl": fire(0),
    "zenrows": zen(5000, 5000),
    "apify": {"data": {"current": {"monthlyUsageUsd": 5.0}, "limits": {"maxMonthlyUsageUsd": 5.0}, "monthlyUsageCycle": {"endAt": "2099-01-05T00:00:00Z"}}},
    "exa": {"object": "list", "data": []},  # the agent runs list has no balance: a spent Exa key answers like a healthy one
}
HEALTHY_BODY = {
    "tavily": tav(10, 1000),
    "firecrawl": fire(50),
    "zenrows": zen(100, 5000),
    "apify": {"data": {"current": {"monthlyUsageUsd": 1.0}, "limits": {"maxMonthlyUsageUsd": 5.0}, "monthlyUsageCycle": {"endAt": "2099-01-05T00:00:00Z"}}},
    "exa": {"object": "list", "data": []},
}
BRIGHTDATA = {"spent": ({"balance": 0}, {"left_credits": 0}), "healthy": ({"balance": 3}, {"left_credits": 5})}
# Each vendor's flagged text as its MCP server prints it (plan 1b): a bad key, then a spent account.
FLAGGED = {
    "firecrawl": ("Tool 'firecrawl_scrape' execution failed: Unauthorized: Invalid token", "Tool 'firecrawl_scrape' execution failed: Insufficient credits. Please upgrade your plan."),
    "tavily": ('Tavily API error: {"detail":{"error":"Unauthorized: missing or invalid API key."}}', 'Tavily API error: {"detail":{"error":"This request exceeds your plan\'s set usage limit."}}'),
    "zenrows": ('Zenrows error 401: {"code":"AUTH002","detail":"Invalid API key.","status":401}', 'Zenrows error 402: {"code":"AUTH004","detail":"The API key has spent its credit allowance.","status":402}'),
    "exa": ("web_search_exa error (401): Invalid API key. Provide a valid key using 'Authorization: Bearer <key>'", "web_search_exa error (402): You have exceeded your credit limit."),
    "apify": ("User was not found or authentication token is not valid", "Monthly usage hard limit exceeded"),
    "brightdata": ("Sign-in failed: Bright Data didn't accept the credentials. Details: Invalid credentials", "Usage limit reached: The Bright Data account is out of free credits or funds."),
}


def vendor_usage(box, vendor, key, how, delay=0):
    """Set the stub usage reply for `key`: `bad_key` (401 on every source), `spent` or `healthy`."""
    for source in range(len(box.vendors[vendor]["usage"])):
        if how == "bad_key":
            box.reply(vendor, key, 401, "Invalid credentials", source=source, delay=delay)
        elif vendor == "brightdata":
            box.reply(vendor, key, 200, BRIGHTDATA[how][source], source=source, delay=delay)
        else:
            box.reply(vendor, key, 200, (SPENT_BODY if how == "spent" else HEALTHY_BODY)[vendor], delay=delay)


def wait_until(pred, timeout=15.0, what="condition"):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = pred()
        if value:
            return value
        time.sleep(0.03)
    raise AssertionError(f"timed out waiting for {what}")


def alive(pid):
    pid = int(pid)
    if os.name == "nt":
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(handle)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def patch(box, module, name, value):
    """Change one module constant in the case's temp copy of the skill."""
    path = box.skill / "rotation" / f"{module}.py"
    text, count = re.subn(rf"^{name} = [^#\n]*", f"{name} = {value}  ", path.read_text(encoding="utf-8"), count=1, flags=re.M)
    assert count == 1, (module, name)
    path.write_text(text, encoding="utf-8")


def text_of(message):
    return message["result"]["content"][0]["text"]


class Rig:
    """Every vendor's `command` in the case's copy runs the stub; the stub's behaviour is a JSON file the case rewrites."""

    def __init__(self, box, behave=None):
        self.box = box
        command = [sys.executable, "-I", str(box.skill / "rotation" / "stub_mcp.py")]
        for entry in box.vendors.values():
            entry["command"] = command
        box.write_vendors()
        self.logs, self.behave_path = box.tmp / "stub", box.tmp / "behave.json"
        self.behave(behave or {})

    def behave(self, table):
        self.behave_path.write_text(json.dumps(table), encoding="utf-8")

    def lines(self, name):
        path = self.logs / name
        return [line.split() for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def starts(self):
        return [(row[1], row[2]) for row in self.lines("start.log") if row[0] == "start"]

    def grandchildren(self):
        return [row[1] for row in self.lines("start.log") if row[0] == "grandchild"]

    def msgs(self, pid):
        return [row[2] for row in self.lines("msgs.log") if row[0] == "msg" and row[1] == str(pid)]

    def pid_of(self, fp):
        return next(pid for pid, started in self.starts() if started == fp)


class Host:
    """A fake MCP host: `rotate.py run <vendor> --follow` as a child process, its stdout read and its stderr drained on threads."""

    def __init__(self, box, rig, vendor):
        names = {entry["env"] for entry in box.vendors.values()}
        env = {k: v for k, v in os.environ.items() if k not in names}
        env.update(STUB_LOG_DIR=str(rig.logs), STUB_BEHAVE=str(rig.behave_path))
        self.proc = subprocess.Popen([sys.executable, "-I", str(box.skill / "rotate.py"), "run", vendor, "--follow"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)  # noqa: S603
        self.out, self.err, self.raw, self.lock = [], bytearray(), bytearray(), threading.Lock()
        self.started = time.monotonic()
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._drain, daemon=True).start()

    def _read(self):
        for line in iter(self.proc.stdout.readline, b""):
            with self.lock:
                self.raw.extend(line)
                with contextlib.suppress(ValueError):
                    self.out.append(json.loads(line))

    def _drain(self):
        while chunk := self.proc.stderr.read1(65536):
            self.err.extend(chunk)

    def send(self, message):
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n")
        self.proc.stdin.flush()

    def call(self, ident, query="ok"):
        self.send({"id": ident, "method": "tools/call", "params": {"name": "stub_search", "arguments": {"query": query}}})

    def handshake(self, ident=1):
        self.send({"id": ident, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "selfcheck", "version": "1"}}})
        reply = self.response(ident)
        self.send({"method": "notifications/initialized"})
        return reply

    def seen(self, pred):
        with self.lock:
            return next((m for m in self.out if pred(m)), None)

    def response(self, ident, timeout=20.0):
        return wait_until(lambda: self.seen(lambda m: m.get("id") == ident and "method" not in m), timeout, f"response {ident}")

    def notification(self, method, timeout=15.0):
        return wait_until(lambda: self.seen(lambda m: m.get("method") == method and "id" not in m), timeout, method)

    def close(self, timeout=20.0):
        with contextlib.suppress(OSError, ValueError):
            self.proc.stdin.close()
        return self.proc.wait(timeout=timeout)

    def finish(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        LOG.extend((bytes(self.raw).decode("utf-8", "replace"), bytes(self.err).decode("utf-8", "replace")))


@contextlib.contextmanager
def hosting(box, rig, vendor):
    host = Host(box, rig, vendor)
    try:
        yield host
    finally:
        host.finish()


def log_lines(box):
    path = box.home / ".rigor" / "follow.log"
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def events(box, name):
    return [line for line in log_lines(box) if f" {name} " in line]


def age_stamp(box, vendor, fp, seconds=core.CHECK_INTERVAL + 1):
    stamp = box.home / ".rigor" / "checks" / vendor / fp
    old = time.time() - seconds
    os.utime(stamp, (old, old))


def setup(box, behave=None, vendor="tavily", keys=2, usage=("healthy",)):
    """The rig, the keys and each key's usage reply (`usage` lists one `how` per key, the last repeating)."""
    rig = Rig(box, behave)
    rows = pair(box, vendor, count=keys)
    for index, (_label, key, _fp) in enumerate(rows):
        vendor_usage(box, vendor, key, usage[min(index, len(usage) - 1)])
    return rig, rows


# ---------------------------------------------------------------- gate


def gate_case(vendor, how):
    def case():
        exa = (vendor, how) == ("exa", "credit")
        if exa:  # Exa's usage source has no balance: a spent text with a 2xx agent runs reply writes no mark
            negative_case(vendor, FLAGGED[vendor][1])()
        with Box() as box:
            rig, ((_, ka, fa), (lb, _, fb)) = setup(box, {"*": {"text": FLAGGED[vendor][0 if how == "bad_key" else 1]}}, vendor, usage=("bad_key" if how == "bad_key" else "spent", "healthy"))
            if exa:  # its only spent signal: the agent runs list answers 402 after a flagged reply
                box.reply(vendor, ka, 402, {"error": "The API key has exceeded its spending budget"})
            with hosting(box, rig, vendor) as host:
                host.handshake()
                host.call(10, "flag")
                reply = host.response(10)
                assert reply["result"]["isError"] is True and text_of(reply) == ROTATED, reply
                assert box.mark(vendor, fa)["kind"] == ("bad_key" if how == "bad_key" else "credit"), box.mark(vendor, fa)
                host.call(11)
                assert text_of(host.response(11)) == f"ok fp={fb}"
            rotated = events(box, "rotated")
            assert len(rotated) == 1 and f" {lb} {fb}" in rotated[0], rotated

    return case


for _vendor in sorted(FLAGGED):
    for _how in ("bad_key", "credit"):
        check(f"gate.{_vendor}.{_how}")(gate_case(_vendor, _how))


@check("gate.throttle-one-call-per-fingerprint")
def _():
    with Box() as box:
        rig, ((_, _, fa), _) = setup(box, behave={"*": {"text": "Tavily API error: boom"}})
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            for ident in (10, 11):
                host.call(ident, "flag")
                reply = host.response(ident)
                assert reply["result"]["isError"] is True and text_of(reply) == "Tavily API error: boom", "a check that marks nothing releases the reply unchanged"
        assert len(box.hits("tavily")) == 1 and (box.home / ".rigor" / "checks" / "tavily" / fa).is_file()
        assert len(rig.starts()) == 1 and box.mark("tavily", fa) is None


@check("gate.throttle-expires")
def _():
    with Box() as box:
        rig, ((_, _, fa), _) = setup(box, behave={"*": {"text": "Tavily API error: boom"}})
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            host.call(10, "flag")
            host.response(10)
            assert len(box.hits("tavily")) == 1
            age_stamp(box, "tavily", fa)
            host.call(11, "flag")
            host.response(11)
        assert len(box.hits("tavily")) == 2


@check("gate.concurrent-flagged-single-call")
def _():
    with Box() as box:
        rig, ((_, ka, _), _) = setup(box, behave={"*": {"text": "Tavily API error: boom"}})
        vendor_usage(box, "tavily", ka, "healthy", delay=0.6)
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            for ident in (10, 11, 12, 13):
                host.call(ident, "flag")
            replies = [host.response(ident) for ident in (10, 11, 12, 13)]
            assert all(text_of(r) == "Tavily API error: boom" for r in replies), replies
        assert len(box.hits("tavily")) == 1, box.hits("tavily")


@check("gate.initialize-error-not-checked-outside-startup")
def _():
    with Box() as box:
        rig, ((_, _, fa), _) = setup(box, behave={"*": {"start": "error-init", "text": "upstream HTTP 401"}}, usage=("bad_key",))
        patch(box, "follow", "STARTUP_WINDOW", "0.0")
        with hosting(box, rig, "tavily") as host:
            reply = host.handshake()
            assert reply["error"]["message"] == "upstream HTTP 401", reply
        assert box.hits("tavily") == [] and box.mark("tavily", fa) is None and len(rig.starts()) == 1


@check("gate.throttle-shared-across-processes")
def _():
    with Box() as box:
        rig, ((_, _, fa), _) = setup(box, behave={"*": {"text": "Tavily API error: boom"}})
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            host.call(10, "flag")
            host.response(10)
        assert len(box.hits("tavily")) == 1
        failed = box.run("run", "tavily", "--", sys.executable, "-I", "-c", "import sys; sys.stderr.write('Tavily API error: boom'); sys.exit(1)")
        assert failed.code == 1 and len(box.hits("tavily")) == 1, "the second process found the stamp and made no usage call"
        age_stamp(box, "tavily", fa)
        box.run("run", "tavily", "--", sys.executable, "-I", "-c", "import sys; sys.exit(1)")
        assert len(box.hits("tavily")) == 2


# ---------------------------------------------------------------- negative


def negative_case(vendor, text, query="flag"):
    def case():
        with Box() as box:
            rig, ((_, _, fa), _) = setup(box, {"*": {"text": text}}, vendor)
            with hosting(box, rig, vendor) as host:
                host.handshake()
                host.call(10, query)
                reply = host.response(10)
                assert bool(reply["result"].get("isError")) is (query == "flag") and (text_of(reply) == text or query == "page"), reply
                host.call(11)
                assert text_of(host.response(11)) == f"ok fp={fa}", "the key did not switch"
            assert len(box.hits(vendor)) == (1 if query == "flag" else 0), box.hits(vendor)
            assert box.mark(vendor, fa) is None and events(box, "rotated") == []

    return case


check("negative.unflagged-page-text")(negative_case("tavily", "x", "page"))
check("negative.bare-402")(negative_case("tavily", "HTTP 402"))
check("negative.rate-limit-tavily-429")(negative_case("tavily", 'Tavily API error: {"detail":{"error":"Too many requests. 429"}}'))
check("negative.rate-limit-zenrows-auth006")(negative_case("zenrows", 'Zenrows error 429: {"code":"AUTH006","detail":"Concurrency limit reached."}'))
check("negative.exa-payment-required")(negative_case("exa", 'web_search_exa error (402): This request carried no API key. {"tag":"X402_PAYMENT_REQUIRED"}'))


# ---------------------------------------------------------------- log


@check("log.checked-once-per-text-and-outcome")
def _():
    with Box() as box:
        rig, ((_, ka, fa), (_, kb, fb)) = setup(box, behave={"*": {"text": "Tavily API error: same text"}})
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            host.call(10, "flag")
            host.response(10)
            assert len(events(box, "checked")) == 1
            age_stamp(box, "tavily", fa)
            host.call(11, "flag")
            host.response(11)
            assert len(events(box, "checked")) == 1, "the same text with the same outcome is logged once"
            age_stamp(box, "tavily", fa)
            vendor_usage(box, "tavily", ka, "bad_key")
            host.call(12, "flag")
            assert text_of(host.response(12)) == ROTATED
            assert len(events(box, "checked")) == 2, "the same text with a second outcome is a second line"
            host.call(13, "flag")
            host.response(13)
            assert len(events(box, "checked")) == 2, "another key, same text, same outcome as line one"
        assert [" none " in line or " bad_key " in line for line in events(box, "checked")] == [True, True]


LINE = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ (?P<vendor>\S+) (?P<event>start|rotated|spent|checked|exit) (?P<label>\S+) (?P<fp>-|[0-9a-f]{12})(?: (?P<rest>.*))?$")


@check("log.line-format")
def _():
    with Box() as box:
        rig, ((la, ka, fa), (lb, kb, fb)) = setup(box, behave={"*": {"text": "Tavily API error: x"}}, usage=("healthy", "spent"))
        failed = box.run("run", "tavily", "--", sys.executable, "-I", "-c", "import sys; sys.stderr.write('boom'); sys.exit(1)")
        assert failed.code == 1
        age_stamp(box, "tavily", fa)
        vendor_usage(box, "tavily", ka, "bad_key")
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            host.call(10, "flag")
            assert text_of(host.response(10)) == ROTATED
            host.call(11, "flag")
            assert text_of(host.response(11)) == ROTATED
            host.call(12)
            assert "all tavily keys spent" in text_of(host.response(12))
        lines = log_lines(box)
        seen = {}
        for line in lines:
            match = LINE.match(line)
            assert match and match["vendor"] == "tavily", line
            seen.setdefault(match["event"], []).append(match)
            if match["event"] == "spent":
                assert match["label"] == "-" and match["fp"] == "-", line
            else:
                assert match["label"] in (la, lb) and match["fp"] in (fa, fb), line
            assert "fakekey" not in line, line
        assert set(seen) == {"start", "rotated", "spent", "checked", "exit"}, sorted(seen)
        assert {m["rest"].split()[0] for m in seen["checked"]} == {"none", "bad_key", "credit"}, [m["rest"] for m in seen["checked"]]
        assert seen["exit"][0]["rest"] == "code 1" and [m["fp"] for m in seen["rotated"]] == [fb]


# ---------------------------------------------------------------- follow: mapped from the old proxy cases


@check("follow.external-next-switches")
def _():
    with Box() as box:
        rig, ((_, _, fa), (lb, _, fb)) = setup(box)
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            host.call(10)
            assert text_of(host.response(10)) == f"ok fp={fa}"
            assert box.run("next", "tavily").code == 0
            host.call(11)
            assert text_of(host.response(11)) == f"ok fp={fb}"
        assert len(events(box, "rotated")) == 1 and box.hits("tavily") == []


@check("follow.no-respawn-unchanged")
def _():
    with Box() as box:
        rig, ((_, _, fa), _) = setup(box)
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            for ident in (10, 11, 12):
                host.call(ident)
                assert text_of(host.response(ident)) == f"ok fp={fa}"
        assert len(rig.starts()) == 1 and events(box, "rotated") == []


@check("follow.handshake-replayed")
def _():
    with Box() as box:
        rig, ((_, _, fa), (_, _, fb)) = setup(box)
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            box.run("next", "tavily")
            host.call(10)
            assert text_of(host.response(10)) == f"ok fp={fb}"
            seen = rig.msgs(rig.pid_of(fb))
            assert seen[:3] == ["initialize", "notifications/initialized", "tools/call"], seen
            assert host.seen(lambda m: str(m.get("id", "")).startswith("rotate-")) is None, "the replayed initialize answer never reaches the host"


@check("follow.discover-not-replayed")
def _():
    with Box() as box:
        rig, ((_, _, fa), (_, _, fb)) = setup(box)
        with hosting(box, rig, "tavily") as host:
            host.send({"id": 2, "method": "server/discover"})
            assert host.response(2)["error"]["code"] == -32601
            host.handshake()
            box.run("next", "tavily")
            host.call(10)
            host.response(10)
            assert "server/discover" in rig.msgs(rig.pid_of(fa)) and "server/discover" not in rig.msgs(rig.pid_of(fb))


@check("follow.unknown-method-passthrough")
def _():
    with Box() as box:
        rig, _ = setup(box)
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            for ident, method in ((2, "server/discover"), (3, "made/up"), (4, "resources/list")):
                host.send({"id": ident, "method": method, "params": {"x": 1}})
                reply = host.response(ident)
                assert reply["error"] == {"code": -32601, "message": "Method not found"}, reply


@check("follow.new-child-next-key")
def _():
    with Box() as box:
        rig, ((_, _, fa), (_, _, fb)) = setup(box)
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            host.call(10)
            host.response(10)
            box.run("next", "tavily")
            host.call(11)
            host.response(11)
            pid_a, pid_b = rig.pid_of(fa), rig.pid_of(fb)
            assert pid_a != pid_b and rig.msgs(pid_a).count("tools/call") == 1 and rig.msgs(pid_b).count("tools/call") == 1


@check("follow.cancel-and-server-request-routing")
def _():
    with Box() as box:
        rig, ((_, _, fa), (_, _, fb)) = setup(box)
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            host.call(10, "ask")
            ask = wait_until(lambda: host.seen(lambda m: m.get("method") == "sampling/createMessage"), what="the server request")
            host.send({"id": "nope", "result": {}})
            host.send({"id": ask["id"], "result": {}})
            assert text_of(host.response(10)) == "asked"
            pid_a = rig.pid_of(fa)
            wait_until(lambda: [r for r in rig.lines("msgs.log") if r[0] == "resp"], what="the answer at the stub")
            assert [r[2] for r in rig.lines("msgs.log") if r[0] == "resp"] == ['"srv-1"'], "only the answer to a known id reaches the child"
            host.send({"method": "notifications/cancelled", "params": {"requestId": 99}})
            wait_until(lambda: "notifications/cancelled" in rig.msgs(pid_a), what="the forwarded cancel")
            host.call(11, "ask")
            wait_until(lambda: len([m for m in host.out if m.get("method") == "sampling/createMessage"]) == 2, what="the second server request")
            box.run("next", "tavily")
            host.call(12)
            assert text_of(host.response(12)) == f"ok fp={fb}"
            host.send({"id": "srv-1", "result": {}})
            time.sleep(0.4)
            assert "resp" not in [r[0] for r in rig.lines("msgs.log") if r[1] == rig.pid_of(fb)], "an answer to the old child's request is dropped"


@check("follow.child-tree-killed")
def _():
    with Box() as box:
        rig, ((_, _, fa), (_, _, fb)) = setup(box, {"*": {"grandchild": True}})
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            host.call(10)
            host.response(10)
            wait_until(lambda: len(rig.grandchildren()) == 1, what="the first grandchild")
            first, first_pid = rig.grandchildren()[0], rig.pid_of(fa)
            box.run("next", "tavily")
            host.call(11)
            host.response(11)
            wait_until(lambda: not alive(first) and not alive(first_pid), what="the old tree to die")
            wait_until(lambda: len(rig.grandchildren()) == 2, what="the second grandchild")
            second, second_pid = rig.grandchildren()[1], rig.pid_of(fb)
            assert alive(second) and alive(second_pid)
            host.close()
            wait_until(lambda: not alive(second) and not alive(second_pid), what="the new tree to die")


@check("follow.fingerprint-after-rotation")
def _():
    with Box() as box:
        rig, ((_, _, fa), (_, _, fb), (_, _, fc)) = setup(box, keys=3)
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            for ident, want in ((10, fa), (11, fb), (12, fc)):
                if ident > 10:
                    box.run("next", "tavily")
                host.call(ident)
                assert text_of(host.response(ident)) == f"ok fp={want}"
            host.call(13)
            assert text_of(host.response(13)) == f"ok fp={fc}"
        assert [fp for _pid, fp in rig.starts()] == [fa, fb, fc] and len(events(box, "rotated")) == 2


@check("follow.host-eof-tears-down")
def _():
    with Box() as box:
        rig, ((_, _, fa), _) = setup(box)
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            host.call(10)
            host.response(10)
            pid = rig.pid_of(fa)
            assert host.close() == 0
            wait_until(lambda: not alive(pid), what="the child to die")


@check("follow.startup-reject-rescued")
def _():
    with Box() as box:
        rig, ((_, _, fa), (lb, _, fb)) = setup(box, usage=("bad_key", "healthy"))
        rig.behave({fa: {"start": "exit"}})
        with hosting(box, rig, "tavily") as host:
            reply = host.handshake()
            assert reply["result"]["serverInfo"]["name"] == f"stub-{fb}", reply
            assert box.mark("tavily", fa)["kind"] == "bad_key"
            host.call(10)
            assert text_of(host.response(10)) == f"ok fp={fb}"
        assert len(events(box, "rotated")) == 1 and len(box.hits("tavily")) == 1


@check("follow.startup-error-answer-rescued")
def _():
    with Box() as box:
        rig, ((_, _, fa), (_, _, fb)) = setup(box, usage=("bad_key", "healthy"))
        rig.behave({fa: {"start": "error-init", "text": "upstream HTTP 401"}})
        with hosting(box, rig, "tavily") as host:
            reply = host.handshake()
            assert reply["result"]["serverInfo"]["name"] == f"stub-{fb}", reply
            assert box.mark("tavily", fa)["kind"] == "bad_key"
        assert len(box.hits("tavily")) == 1


@check("follow.startup-crash-valid-key-exits")
def _():
    with Box() as box:
        rig, ((_, _, fa), _) = setup(box)
        rig.behave({fa: {"start": "exit"}})
        with hosting(box, rig, "tavily") as host:
            host.send({"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
            reply = host.response(1)
            assert reply["error"]["message"] == "server exited", reply
            assert host.proc.wait(timeout=20) == 3
        assert box.mark("tavily", fa) is None and len(box.hits("tavily")) == 1 and len(events(box, "exit")) == 1


@check("follow.startup-already-rotated-no-usage-call")
def _():
    with Box() as box:
        rig, ((_, _, fa), (_, _, fb)) = setup(box, usage=("bad_key", "healthy"))
        rig.behave({fa: {"start": "exit", "delay": 1.5}})
        with hosting(box, rig, "tavily") as host:
            host.send({"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
            wait_until(lambda: rig.starts(), what="the first child")
            assert box.run("next", "tavily").code == 0
            reply = host.response(1)
            assert reply["result"]["serverInfo"]["name"] == f"stub-{fb}", reply
        assert box.hits("tavily") == [], "the key had already rotated: no usage call"


@check("follow.stop-is-not-startup-reject")
def _():
    with Box() as box:
        rig, ((_, _, fa), (_, _, fb)) = setup(box, usage=("bad_key", "healthy"))
        with hosting(box, rig, "tavily") as host:
            host.send({"id": 5, "method": "hang/x"})
            wait_until(lambda: rig.starts(), what="the first child")
            time.sleep(0.4)
            box.run("next", "tavily")
            host.call(10)
            assert text_of(host.response(10)) == f"ok fp={fb}"
            assert host.response(5)["error"]["message"] == ROTATED
            assert host.proc.poll() is None
        assert box.hits("tavily") == [] and events(box, "exit") == []


@check("follow.startup-rescue-fits-budget")
def _():
    with Box() as box:
        rig, rows = setup(box, vendor="brightdata", usage=("bad_key",))
        for _label, key, _fp in rows:
            vendor_usage(box, "brightdata", key, "bad_key", delay=1.5)
        rig.behave({rows[0][2]: {"start": "exit", "delay": 1.0}})
        patch(box, "follow", "STARTUP_BUDGET", "2.6")
        with hosting(box, rig, "brightdata") as host:
            begun = time.monotonic()
            host.send({"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
            reply = host.response(1)
            elapsed = time.monotonic() - begun
        assert "error" in reply and elapsed < 4.5, (elapsed, reply)
        assert len(box.hits("brightdata")) == 1, "the second source is not called with under 1 s of the budget left"
        assert all(box.mark("brightdata", fp) is None for _l, _k, fp in rows)


@check("follow.startup-window-cold-start")
def _():
    with Box() as box:
        rig, ((_, _, fa), (_, _, fb)) = setup(box, usage=("bad_key", "healthy"))
        rig.behave({fa: {"start": "exit", "delay": 2.5}})
        patch(box, "follow", "STARTUP_WINDOW", "8.0")
        with hosting(box, rig, "tavily") as host:
            reply = host.handshake()
            assert reply["result"]["serverInfo"]["name"] == f"stub-{fb}", "a child that exits after a slow start, inside the window, is rescued"
    with Box() as box:
        rig, ((_, _, fa), _) = setup(box, usage=("bad_key", "healthy"))
        rig.behave({fa: {"start": "exit", "delay": 2.5}})
        patch(box, "follow", "STARTUP_WINDOW", "1.0")
        with hosting(box, rig, "tavily") as host:
            host.send({"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
            assert host.response(1)["error"]["message"] == "server exited"
            assert host.proc.wait(timeout=20) == 3
        assert box.hits("tavily") == [], "an exit after the window is not a startup rejection"


# ---------------------------------------------------------------- follow: extra and new cases


@check("follow.one-child")
def _():
    with Box() as box:
        rig, ((_, _, fa), (_, _, fb)) = setup(box)
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            host.call(10)
            host.response(10)
            pid_a = rig.pid_of(fa)
            box.run("next", "tavily")
            host.call(11)
            host.response(11)
            pid_b = rig.pid_of(fb)
            wait_until(lambda: not alive(pid_a), what="the old child to stop")
            assert alive(pid_b) and len(rig.starts()) == 2


@check("follow.mark-answers-in-flight-and-restarts")
def _():
    with Box() as box:
        rig, ((_, _, fa), (lb, _, fb)) = setup(box, {"*": {"text": "Tavily API error: out"}}, usage=("spent", "healthy"))
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            host.call(10, "hang")
            host.call(11, "flag")
            for ident in (10, 11):
                reply = host.response(ident)
                assert reply["result"]["isError"] is True and text_of(reply) == ROTATED, reply
            assert box.mark("tavily", fa)["kind"] == "credit"
            host.call(12)
            assert text_of(host.response(12)) == f"ok fp={fb}"
        assert len(rig.starts()) == 2 and len(events(box, "rotated")) == 1


@check("follow.parallel-pending-all-answered")
def _():
    with Box() as box:
        rig, ((_, _, fa), (_, _, fb)) = setup(box, {"*": {"text": "Tavily API error: bad"}}, usage=("bad_key", "healthy"))
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            for ident in (10, 11, 12):
                host.call(ident, "hang")
            host.call(13, "flag")
            for ident in (10, 11, 12, 13):
                reply = host.response(ident)
                assert reply["result"]["isError"] is True and text_of(reply) == ROTATED, (ident, reply)
            host.call(14)
            assert text_of(host.response(14)) == f"ok fp={fb}"


@check("follow.non-toolcall-pending-gets-jsonrpc-error")
def _():
    with Box() as box:
        rig, _ = setup(box, {"*": {"text": "Tavily API error: bad"}}, usage=("bad_key", "healthy"))
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            host.send({"id": 10, "method": "hang/list"})
            host.call(11, "flag")
            listing, call = host.response(10), host.response(11)
            assert "result" not in listing and listing["error"] == {"code": -32000, "message": ROTATED}, listing
            assert call["result"]["isError"] is True and text_of(call) == ROTATED
            assert not [m for m in host.out if m.get("id") == 1 and "error" in m], "initialize never gets an isError result"


@check("follow.child-exit-fails-pending")
def _():
    with Box() as box:
        rig, ((_, _, fa), _) = setup(box)
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            host.call(10, "hang")
            host.call(11, "exit")
            for ident in (10, 11):
                reply = host.response(ident)
                assert reply["result"]["isError"] is True and text_of(reply) == "server exited", reply
            assert host.proc.wait(timeout=20) == 5
        assert len(events(box, "exit")) == 1 and box.hits("tavily") == [] and box.mark("tavily", fa) is None


def spent_rig(box):
    """One key with a credit mark: the proxy starts with no child."""
    rig, ((_, _, fa),) = setup(box, keys=1)
    until = core.utcnow() + timedelta(days=1)
    box.put_mark("tavily", fa, "credit", until)
    return rig, fa, core.iso(until)


@check("follow.spent-stays-up-answers-iserror")
def _():
    with Box() as box:
        rig, fa, until = spent_rig(box)
        with hosting(box, rig, "tavily") as host:
            reply = host.handshake()
            assert reply["result"]["serverInfo"]["name"] == "rotate-tavily" and reply["result"]["capabilities"] == {"tools": {"listChanged": True}}, reply
            assert reply["result"]["protocolVersion"] == "2025-06-18"
            host.send({"id": 2, "method": "tools/list"})
            assert host.response(2)["result"] == {"tools": []}
            for ident in (3, 4):
                host.call(ident)
                reply = host.response(ident)
                assert reply["result"]["isError"] is True and text_of(reply) == f"all tavily keys spent; first resets {until}", reply
            assert host.proc.poll() is None and rig.starts() == []
        assert len(events(box, "spent")) == 1


@check("follow.spent-ping-and-other-requests")
def _():
    with Box() as box:
        rig, fa, until = spent_rig(box)
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            host.send({"id": 2, "method": "ping"})
            assert host.response(2)["result"] == {}
            for ident, method in ((3, "logging/setLevel"), (4, "resources/list"), (5, "made/up")):
                host.send({"id": ident, "method": method})
                reply = host.response(ident)
                assert reply["error"] == {"code": -32000, "message": f"all tavily keys spent; first resets {until}"}, reply
            before = len(host.out)
            host.send({"method": "notifications/cancelled", "params": {"requestId": 3}})
            host.send({"id": 6, "method": "ping"})
            host.response(6)
            assert len(host.out) == before + 1, "a notification is dropped without an answer"
            assert rig.starts() == []


@check("follow.spent-recovers-and-lists-changed")
def _():
    with Box() as box:
        rig, fa, _until = spent_rig(box)
        patch(box, "follow", "TICK", "0.3")
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            assert rig.starts() == []
            (box.home / ".rigor" / "marks" / "tavily" / fa).unlink()
            host.notification("notifications/tools/list_changed")
            host.send({"id": 2, "method": "tools/list"})
            assert host.response(2)["result"]["tools"][0]["name"] == "stub_search"
            host.call(3)
            assert text_of(host.response(3)) == f"ok fp={fa}"
            seen = rig.msgs(rig.pid_of(fa))
            assert seen[:2] == ["initialize", "notifications/initialized"], seen
        assert len(rig.starts()) == 1 and len(events(box, "start")) == 1


@check("follow.concurrent-mark-single-swap")
def _():
    with Box() as box:
        rig, ((_, _, fa), (_, _, fb)) = setup(box, {"*": {"text": "Tavily API error: bad"}}, usage=("bad_key", "healthy"))
        vendor_usage(box, "tavily", core.read_secrets("tavily")[0][0].key, "bad_key", delay=0.5)
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            for ident in (10, 11, 12, 13):
                host.call(ident, "flag")
            for ident in (10, 11, 12, 13):
                assert text_of(host.response(ident)) == ROTATED
            host.call(14)
            assert text_of(host.response(14)) == f"ok fp={fb}"
        assert len(box.hits("tavily")) == 1 and len(rig.starts()) == 2 and len(events(box, "rotated")) == 1, (len(box.hits("tavily")), rig.starts())


@check("follow.flagged-after-external-next-no-usage-call")
def _():
    with Box() as box:
        rig, ((_, _, fa), (_, _, fb)) = setup(box, {"*": {"text": "Tavily API error: late"}}, usage=("bad_key", "healthy"))
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            host.call(10, "slowflag:1.5")
            wait_until(lambda: "tools/call" in rig.msgs(rig.pid_of(fa)), what="the call at the stub")
            box.run("next", "tavily")
            reply = host.response(10)
            assert reply["result"]["isError"] is True and text_of(reply) == ROTATED, reply
            host.call(11)
            assert text_of(host.response(11)) == f"ok fp={fb}"
        assert box.hits("tavily") == [] and len(rig.starts()) == 2


@check("follow.startup-rescue-last-key-spent")
def _():
    with Box() as box:
        rig, ((_, _, fa),) = setup(box, keys=1, usage=("spent",))
        rig.behave({fa: {"start": "exit"}})
        with hosting(box, rig, "tavily") as host:
            reply = host.handshake()
            assert reply["result"]["serverInfo"]["name"] == "rotate-tavily", reply
            assert box.mark("tavily", fa)["kind"] == "credit"
            host.call(10)
            assert text_of(host.response(10)).startswith("all tavily keys spent; first resets ")
            assert host.proc.poll() is None
        assert len(events(box, "spent")) == 1


@check("follow.spent-recovers-bad-key-mark-expiry")
def _():
    with Box() as box:
        rig, ((_, _, fa),) = setup(box, {"*": {"text": "Tavily API error: bad"}}, keys=1, usage=("bad_key",))
        patch(box, "core", "BAD_KEY_DAYS", "0.00005")
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            host.call(10, "flag")
            assert text_of(host.response(10)) == ROTATED
            mark = box.mark("tavily", fa)
            assert mark["kind"] == "bad_key"
            host.call(11)
            assert text_of(host.response(11)).startswith("all tavily keys spent")
            host.notification("notifications/tools/list_changed", timeout=20)
            host.call(12)
            assert text_of(host.response(12)) == f"ok fp={fa}"
        assert box.mark("tavily", fa) is None and len(rig.starts()) == 2


@check("follow.check-off-reader-thread")
def _():
    with Box() as box:
        rig, ((_, ka, _), _) = setup(box, {"*": {"text": "Tavily API error: slow check"}})
        vendor_usage(box, "tavily", ka, "healthy", delay=2.5)
        with hosting(box, rig, "tavily") as host:
            host.handshake()
            host.call(10, "flag")
            wait_until(lambda: len(box.hits("tavily")) == 1, what="the usage call to start")
            began = time.monotonic()
            host.call(11)
            assert text_of(host.response(11)).startswith("ok fp=")
            assert time.monotonic() - began < 1.5, "an unflagged reply waited behind the usage call"
            assert host.seen(lambda m: m.get("id") == 10) is None, "the flagged reply is still held"
            assert text_of(host.response(10)) == "Tavily API error: slow check"
