"""`rr exa`: the Exa calls the MCP server does not make.

  rr exa answer <query>
  rr exa batch start --requests <JSON array|@file> [--metadata <JSON object|@file>] | status <id> | cancel <id>
  rr exa agent stop|cancel <run_id>

With no key in the environment the call goes through the Hub, which holds the keys. Run through the
`mcp-key-rotation` launcher, which puts the live key into `EXA_API_KEY`, it goes to `BASE` with that key in the
`x-api-key` header; the key goes nowhere else and never into any output.
On a non-2xx reply it prints `exa <op> error (<status>): <message>` to stderr and exits 1; `<message>` is the
`error` field of the JSON body and the Hub's `hub` field, verbatim, on one line. Any other output is the reply's
JSON on stdout.

Docs: https://exa.ai/docs/exa-spec.yaml (`/answer`, `/batches`, `/batches/{id}`, `/batches/{id}/cancel`, `/agent/runs/{id}/stop`, `/agent/runs/{id}/cancel`).
stop ends an `ultra` agent run early and keeps its results; cancel drops a queued or running run. Both bill accrued usage.
Batches (beta) send `Exa-Beta: batches-2026-06-06`; `--requests` is a JSON array of {"customId", "method": "POST", "url": "/search" | "/agent/runs", "body": {...}}.
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import hub

BASE = "https://api.exa.ai"
KEY_ENV = "EXA_API_KEY"
UA = "research-rigorously-exa/1"
BATCH_BETA = {"Exa-Beta": "batches-2026-06-06"}


OPENER = urllib.request.build_opener(hub.NoRedirect)


class ExaError(Exception):
	def __init__(self, op, status, message):
		super().__init__(f"exa {op} error ({status}): {message}")


def _one_line(text):
	return re.sub(r"\s*[\r\n]+\s*", " ", text).strip()


def _body(raw):
	text = raw.decode("utf-8", errors="replace")
	try:
		return json.loads(text) if text.strip() else None
	except ValueError:
		return text


def _error_message(payload):
	if isinstance(payload, dict):
		if said := [payload[field] for field in ("error", "hub") if isinstance(payload.get(field), str)]:
			return _one_line(" ".join(said))
	return _one_line(payload if isinstance(payload, str) else json.dumps(payload)) if payload else ""


def call(op, method, path, body=None, headers=None):
	key = os.environ.get(KEY_ENV, "").strip()
	opener, base, auth = (OPENER, BASE, {"x-api-key": key}) if key else (hub.OPENER, f"{hub.ADDRESS}/exa/api", {})
	data = json.dumps(body).encode("utf-8") if body is not None else None
	req_headers = {"User-Agent": UA, "Accept": "application/json", **auth, **(headers or {})}
	if data is not None:
		req_headers["Content-Type"] = "application/json"
	req = urllib.request.Request(base + path, data=data, method=method, headers=req_headers)
	try:
		with opener.open(req, timeout=60) as resp:
			return _body(resp.read())
	except urllib.error.HTTPError as exc:
		raise ExaError(op, exc.code, _error_message(_body(exc.read()))) from None
	except (urllib.error.URLError, TimeoutError, OSError) as exc:
		why = _one_line(str(getattr(exc, "reason", exc)))
		if not key and not hub.answers(hub.ADDRESS):
			why = f"no Hub answers at {hub.ADDRESS} ({why}) and {KEY_ENV} is unset: run this through the mcp-key-rotation launcher"
		raise ExaError(op, "-", why) from None


def _json_arg(value):
	text = Path(value[1:]).read_text(encoding="utf-8") if value.startswith("@") else value
	return json.loads(text)


def _parser():
	ap = argparse.ArgumentParser(prog="rr exa", description=__doc__.splitlines()[0])
	sub = ap.add_subparsers(dest="cmd", required=True)
	sub.add_parser("answer").add_argument("query")
	batch = sub.add_parser("batch")
	ops = batch.add_subparsers(dest="op", required=True)
	start = ops.add_parser("start")
	start.add_argument("--requests", required=True)
	start.add_argument("--metadata")
	for name in ("status", "cancel"):
		ops.add_parser(name).add_argument("id")
	agent = sub.add_parser("agent")
	steps = agent.add_subparsers(dest="op", required=True)
	for name in ("stop", "cancel"):
		steps.add_parser(name).add_argument("id")
	return ap


def main(argv=None):
	args = _parser().parse_args(argv)
	try:
		if args.cmd == "answer":
			reply = call("answer", "POST", "/answer", {"query": args.query})
		elif args.cmd == "agent":
			reply = call(f"agent {args.op}", "POST", f"/agent/runs/{urllib.parse.quote(args.id, safe='')}/{args.op}")
		elif args.op == "start":
			body = {"requests": _json_arg(args.requests)}
			if args.metadata:
				body["metadata"] = _json_arg(args.metadata)
			reply = call("batch start", "POST", "/batches", body, BATCH_BETA)
		else:
			path = f"/batches/{urllib.parse.quote(args.id, safe='')}"
			reply = call(f"batch {args.op}", "GET" if args.op == "status" else "POST", path if args.op == "status" else path + "/cancel", headers=BATCH_BETA)
	except ExaError as exc:
		print(exc, file=sys.stderr)
		return 1
	except (OSError, ValueError) as exc:
		print(f"exa {args.cmd} error (-): bad argument: {_one_line(str(exc))}", file=sys.stderr)
		return 1
	print(json.dumps(reply if isinstance(reply, dict) else {"body": reply}, ensure_ascii=True))
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
