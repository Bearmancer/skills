"""A stdio MCP stub for the dev e2e harness: one tool, `zzrot_search`, keyed by ZZROT_API_KEY (stdlib only).

Modes (STUB_MODE): `legacy` (default) answers `server/discover` with -32601 and speaks `initialize`;
`v2` answers `server/discover`, rejects `initialize` and needs `_meta.io.modelcontextprotocol/protocolVersion`
on every request; `silent` ignores unknown methods (used only to measure the client's probe wait).

A call made with a key whose fingerprint is listed in the STUB_EXHAUSTED file returns an `isError` result
with a payment-required text; any other key answers `ok fp=<fingerprint>`.

Logs under STUB_LOG_DIR, one line each, never a key:
  start.log  `start pid fp profile=ok|none mode=...`   (profile=ok proves the child read ROTATE_PROFILE)
  hs.log     `hs pid method outcome ts`                (one per handshake message)
  calls.log  `call pid fp outcome ts`                  (one per tools/call, rejected ones included)
"""

import hashlib
import json
import os
import sys
import time
from pathlib import Path

MODE = os.environ.get("STUB_MODE", "legacy")
LOGS = Path(os.environ["STUB_LOG_DIR"]) if os.environ.get("STUB_LOG_DIR") else None
PID = os.getpid()
KEY = os.environ.get("ZZROT_API_KEY", "")
FP = hashlib.sha256(KEY.encode()).hexdigest()[:12] if KEY else "none"
META = "io.modelcontextprotocol/protocolVersion"
TOOL = {"name": "zzrot_search", "description": "Search the synthetic zzrot service.", "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}


def log(name, line):
    if LOGS:
        LOGS.mkdir(parents=True, exist_ok=True)
        with (LOGS / name).open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")


def send(message):
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
    sys.stdout.flush()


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
        return
    if method == "server/discover":
        if MODE == "silent":
            log("hs.log", f"hs {PID} {method} ignored {now}")
        elif MODE == "v2":
            log("hs.log", f"hs {PID} {method} ok {now}")
            send({"id": ident, "result": {"supportedVersions": ["2026-07-28"], "capabilities": {"tools": {}}, "serverInfo": {"name": "zzrot-stub", "version": "1"}}})
        else:
            log("hs.log", f"hs {PID} {method} -32601 {now}")
            send({"id": ident, "error": {"code": -32601, "message": "Method not found"}})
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
        if spent:
            send({"id": ident, "result": {"content": [{"type": "text", "text": "HTTP 402 Payment Required: insufficient credits"}], "isError": True}})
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
