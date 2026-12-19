"""A stdio MCP stub for the follow-proxy cases of `selfcheck` (stdlib only): one tool, `stub_search`.

The probe reads the vendor variable named by the `vendors.json` beside the package: of the `env` names listed there, the
one set in its environment holds its key, and `FP` is that key's 12-hex fingerprint. `STUB_BEHAVE` names a JSON file read
at every message: `{"<fp>": {...}, "*": {...}}`, the entry of its own fingerprint else `*` else `{}`. Fields:

  start        `exit`: exit code 3 at the first message, without answering (a server that refuses to start on its key);
               `error-init`: answer `initialize` with a JSON-RPC error and every later request too (a bridge that stays up).
  delay        seconds to wait before that exit.
  text         the text of a flagged reply.
  grandchild   true: start a sleeping grandchild at launch and log its pid (tree-kill cases).

A `tools/call` is steered by its `query` argument: `ok` (default) answers `ok fp=<fp>`; `flag` answers an `isError` result
carrying `text`; `rpc` a JSON-RPC error carrying `text`; `page` a plain result whose text mentions 401 and credits;
`slow:<s>` answers `slow ok` after that delay; `slowflag:<s>` answers flagged after it; `hang` never answers (a method
starting `hang/` never answers either); `exit` exits the child at once; `ask` sends the host a
request first and answers when the host answers it.

Logs under STUB_LOG_DIR, one line each, never a key: `start.log` (`start pid fp`, `exit pid fp`, `grandchild pid`),
`msgs.log` (`msg pid method id` for every host message, `resp pid id` for the host's answers).
"""

import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

LOGS = Path(os.environ["STUB_LOG_DIR"]) if os.environ.get("STUB_LOG_DIR") else None
PID = os.getpid()
SEND_LOCK = threading.Lock()
TOOL = {"name": "stub_search", "description": "Search the synthetic stub service.", "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}


def own_key():
    vendors = json.loads((Path(__file__).resolve().parent.parent / "vendors.json").read_text(encoding="utf-8"))
    return next((os.environ[v["env"]] for v in vendors.values() if os.environ.get(v["env"])), "")


KEY = own_key()
FP = hashlib.sha256(KEY.encode()).hexdigest()[:12] if KEY else "none"


def log(name, line):
    if LOGS:
        LOGS.mkdir(parents=True, exist_ok=True)
        with (LOGS / name).open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")


def send(message):
    with SEND_LOCK:
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        sys.stdout.flush()


def behaviour():
    try:
        table = json.loads(Path(os.environ["STUB_BEHAVE"]).read_text(encoding="utf-8"))
    except (KeyError, OSError, ValueError):
        return {}
    return table.get(FP) or table.get("*") or {}


def reply(ident, text, flagged=False):
    send({"id": ident, "result": {"content": [{"type": "text", "text": text}], **({"isError": True} if flagged else {})}})


def answer_later(ident, seconds, text, flagged):
    time.sleep(seconds)
    reply(ident, text, flagged)


ASKED = []  # tools/call ids waiting for the host's answer to the stub's own request


def on_call(ident, params, how):
    query = str((params.get("arguments") or {}).get("query", "ok"))
    text = how.get("text", "flagged")
    if query == "flag":
        reply(ident, text, flagged=True)
    elif query == "rpc":
        send({"id": ident, "error": {"code": -32000, "message": text}})
    elif query == "page":
        reply(ident, "401 Unauthorized: insufficient credits, payment required, quota exceeded")
    elif query.startswith("slow:"):
        threading.Thread(target=answer_later, args=(ident, float(query[5:]), f"slow ok fp={FP}", False), daemon=True).start()
    elif query.startswith("slowflag:"):
        threading.Thread(target=answer_later, args=(ident, float(query[9:]), text, True), daemon=True).start()
    elif query == "hang":
        return
    elif query == "exit":
        log("start.log", f"exit {PID} {FP}")
        os._exit(5)
    elif query == "ask":
        ASKED.append(ident)
        send({"id": "srv-1", "method": "sampling/createMessage", "params": {}})
    else:
        reply(ident, f"ok fp={FP}")


def handle(msg, started):
    method, ident, params = msg.get("method"), msg.get("id"), msg.get("params") or {}
    if method is None:
        log("msgs.log", f"resp {PID} {json.dumps(ident)}")
        if ASKED:
            reply(ASKED.pop(0), "asked")
        return
    log("msgs.log", f"msg {PID} {method} {json.dumps(ident)}")
    how = behaviour()
    if how.get("start") == "exit" and not started:
        time.sleep(float(how.get("delay", 0)))
        log("start.log", f"exit {PID} {FP}")
        os._exit(3)
    if ident is None:
        return
    if method.startswith("hang/"):
        return
    if how.get("start") == "error-init":
        send({"id": ident, "error": {"code": -32000, "message": how.get("text", "upstream HTTP 401")}})
    elif method == "initialize":
        send({"id": ident, "result": {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}}, "serverInfo": {"name": f"stub-{FP}", "version": "1"}}})
    elif method == "tools/list":
        send({"id": ident, "result": {"tools": [TOOL]}})
    elif method == "tools/call":
        on_call(ident, params, how)
    elif method == "ping":
        send({"id": ident, "result": {}})
    else:
        send({"id": ident, "error": {"code": -32601, "message": "Method not found"}})


def main():
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    log("start.log", f"start {PID} {FP}")
    if behaviour().get("grandchild"):
        grandchild = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(600)"])  # noqa: S603
        log("start.log", f"grandchild {grandchild.pid} {FP}")
    started = False
    for line in sys.stdin:
        if line.strip():
            try:
                handle(json.loads(line), started)
            except ValueError:
                continue
            started = True
    log("start.log", f"exit {PID} {FP}")


if __name__ == "__main__":
    main()
