"""A stdio MCP stub for the dev e2e harness: one tool, `zzrot_search`, keyed by ZZROT_API_KEY (stdlib only).

Modes (STUB_MODE): `legacy` (default) answers `server/discover` with -32601 and speaks `initialize`;
`v2` answers `server/discover`, rejects `initialize` and needs `_meta.io.modelcontextprotocol/protocolVersion`
on every request; `silent` ignores unknown methods (used only to measure the client's probe wait).

`STUB_DISCOVER` picks the legacy-mode answer to `server/discover`: `32601` (default), `32602`, or `unsupported`
(a modern UnsupportedProtocolVersionError). A tools/call with query `slow:<seconds>` answers after that delay,
`ask:<seconds>` makes the stub send the host a request after that delay, and `tick` emits a notification on its open listen stream.
`subscriptions/listen` is served in every mode: an acknowledgement first, a final result and a server-sent
`notifications/cancelled` when the host cancels it. `STUB_EXIT_FPS` (a file of fingerprints): a child on one of
those keys exits at its first message without answering (a server that refuses to start on a bad key).
`STUB_ERROR_FPS` is the same for a server that stays up and answers `server/discover` with an upstream-400 error and every other request with an upstream-401 error (a bridge).

A call made with a key whose fingerprint is listed in the STUB_EXHAUSTED file returns an `isError` result
with a payment-required text; any other key answers `ok fp=<fingerprint>`.

Logs under STUB_LOG_DIR, one line each, never a key:
  start.log  `start pid fp profile=ok|none mode=...`   (profile=ok proves the child read ROTATE_PROFILE)
  hs.log     `hs pid method outcome ts`                (one per handshake message)
  calls.log  `call pid fp outcome ts`                  (one per tools/call, rejected ones included)
  msgs.log   `msg pid method id params_sha ts`         (every message the host sent, in order; `resp` for the host's answers)
"""

import hashlib
import json
import os
import sys
import threading
import time
from pathlib import Path

MODE = os.environ.get("STUB_MODE", "legacy")
LOGS = Path(os.environ["STUB_LOG_DIR"]) if os.environ.get("STUB_LOG_DIR") else None
PID = os.getpid()
KEY = os.environ.get("ZZROT_API_KEY", "")
FP = hashlib.sha256(KEY.encode()).hexdigest()[:12] if KEY else "none"
META = "io.modelcontextprotocol/protocolVersion"
SUB_META = "io.modelcontextprotocol/subscriptionId"
SEND_LOCK = threading.Lock()
LISTENS = []
TOOL = {"name": "zzrot_search", "description": "Search the synthetic zzrot service.", "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}


def log(name, line):
    if LOGS:
        LOGS.mkdir(parents=True, exist_ok=True)
        with (LOGS / name).open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")


def send(message):
    with SEND_LOCK:
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        sys.stdout.flush()


def sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:12]


def exit_listed(var="STUB_EXIT_FPS"):
    path = os.environ.get(var)
    try:
        return FP in set(Path(path).read_text(encoding="utf-8").split()) if path else False
    except OSError:
        return False


def ask_then_answer(ident, seconds):
    time.sleep(seconds)
    send({"id": "srv-1", "method": "sampling/createMessage", "params": {}})
    time.sleep(0.4)
    send({"id": ident, "result": {"content": [{"type": "text", "text": f"asked fp={FP}"}]}})


def answer_later(ident, text, seconds):
    time.sleep(seconds)
    send({"id": ident, "result": {"content": [{"type": "text", "text": text}]}})


def exhausted():
    path = os.environ.get("STUB_EXHAUSTED")
    try:
        return set(Path(path).read_text(encoding="utf-8").split()) if path else set()
    except OSError:
        return set()


def profile_state():
    try:
        json.loads(Path(os.environ.get("ROTATE_PROFILE", "")).read_text(encoding="utf-8"))
        return "ok"
    except (OSError, ValueError):
        return "none"


def handle(msg):
    method, ident, params = msg.get("method"), msg.get("id"), msg.get("params") or {}
    now = int(time.time() * 1000)
    if method is None:
        log("msgs.log", f"resp {PID} {json.dumps(ident)} {'error' if 'error' in msg else 'ok'} {now}")
        return
    log("msgs.log", f"msg {PID} {method} {json.dumps(ident)} {sha(params)} {now}")
    if ident is not None and exit_listed("STUB_ERROR_FPS"):
        code = 400 if method == "server/discover" else 401  # the real bridge: discover forwards as a 400 first
        send({"id": ident, "error": {"code": -32000, "message": f"upstream HTTP {code}"}})
        return
    if exit_listed():
        log("start.log", f"exit-at-start {PID} {FP}")
        os._exit(3)
    if method == "subscriptions/listen":
        LISTENS.append(ident)
        send({"method": "notifications/subscriptions/acknowledged", "params": {"_meta": {SUB_META: ident}}})
        return
    if method == "notifications/cancelled" and params.get("requestId") in LISTENS:
        LISTENS.remove(params["requestId"])
        log("msgs.log", f"listen-cancelled {PID} {json.dumps(params['requestId'])} - - {now}")
        send({"method": "notifications/cancelled", "params": {"requestId": params["requestId"]}})
        send({"id": params["requestId"], "result": {}})
        return
    if method in ("logging/setLevel", "resources/subscribe", "resources/unsubscribe"):
        send({"id": ident, "result": {}})
        return
    if method == "server/discover":
        if MODE == "silent":
            log("hs.log", f"hs {PID} {method} ignored {now}")
        elif MODE == "v2":
            log("hs.log", f"hs {PID} {method} ok {now}")
            send({"id": ident, "result": {"supportedVersions": ["2026-07-28"], "capabilities": {"tools": {}}, "serverInfo": {"name": "zzrot-stub", "version": "1"}}})
        else:
            code = {"32602": (-32602, "Invalid params"), "unsupported": (-32010, "UnsupportedProtocolVersionError")}.get(os.environ.get("STUB_DISCOVER", ""), (-32601, "Method not found"))
            log("hs.log", f"hs {PID} {method} {code[0]} {now}")
            send({"id": ident, "error": {"code": code[0], "message": code[1]}})
        return
    if method == "initialize":
        if MODE == "v2":
            log("hs.log", f"hs {PID} {method} rejected {now}")
            send({"id": ident, "error": {"code": -32601, "message": "initialize is not supported"}})
            return
        log("hs.log", f"hs {PID} {method} ok {now}")
        send({"id": ident, "result": {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}}, "serverInfo": {"name": "zzrot-stub", "version": "1"}}})
        return
    if method == "notifications/initialized":
        log("hs.log", f"hs {PID} initialized ok {now}")
        return
    if method in ("tools/list", "tools/call", "ping") and MODE == "v2" and META not in (params.get("_meta") or {}):
        send({"id": ident, "error": {"code": -32602, "message": f"missing _meta {META}"}})
        return
    if method == "tools/list":
        log("hs.log", f"hs {PID} {method} ok {now}")
        send({"id": ident, "result": {"tools": [TOOL]}})
    elif method == "tools/call":
        spent = FP in exhausted()
        log("calls.log", f"call {PID} {FP} {'rejected' if spent else 'ok'} {now}")
        query = str((params.get("arguments") or {}).get("query", ""))
        if spent:
            send({"id": ident, "result": {"content": [{"type": "text", "text": "HTTP 402 Payment Required: insufficient credits"}], "isError": True}})
        elif query.startswith("slow:"):
            threading.Thread(target=answer_later, args=(ident, f"slow ok fp={FP}", float(query[5:])), daemon=True).start()
        elif query.startswith("ask"):
            threading.Thread(target=ask_then_answer, args=(ident, float(query[4:] or 0)), daemon=True).start()
        elif query == "tick":
            for listen in LISTENS:
                send({"method": "notifications/zzrot/tick", "params": {"_meta": {SUB_META: listen}}})
            send({"id": ident, "result": {"content": [{"type": "text", "text": f"ticked fp={FP}"}]}})
        else:
            send({"id": ident, "result": {"content": [{"type": "text", "text": f"ok fp={FP}"}]}})
    elif method == "ping":
        send({"id": ident, "result": {}})
    elif ident is not None and MODE != "silent":
        send({"id": ident, "error": {"code": -32601, "message": "Method not found"}})


def main():
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    log("start.log", f"start {PID} {FP} profile={profile_state()} mode={MODE}")
    for line in sys.stdin:
        if line.strip():
            try:
                handle(json.loads(line))
            except ValueError:
                continue
    log("start.log", f"exit {PID} {FP}")


if __name__ == "__main__":
    main()
