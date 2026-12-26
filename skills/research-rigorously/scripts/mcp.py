"""MCP clients with only what a page read needs: initialize and one tools/call at a time, over a server's
stdio or at an address of the Hub.

A stdio server's stderr is thrown away, never printed: it can hold a key.
"""

import contextlib
import http.client
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

from . import hub


class McpError(Exception):
	"""The server did not start, did not answer, or ended."""


class _Session:
	def _initialize(self, timeout):
		return self._request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "research-rigorously", "version": "1"}}, timeout)

	def call(self, tool, arguments, timeout=180.0):
		"""(the call failed, the text of each block)."""
		message = self._request("tools/call", {"name": tool, "arguments": arguments}, timeout)
		if "error" in message:
			return True, [str(message["error"].get("message", "error"))]
		result = message.get("result") or {}
		return bool(result.get("isError")), [c.get("text", "") for c in result.get("content", []) if c.get("type") == "text"]


class Client(_Session):
	"""A server that this process starts, and kills by pid."""

	def __init__(self, cmd, start_timeout=90.0):
		group = {} if sys.platform == "win32" else {"start_new_session": True}
		self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **group)
		self.lines = queue.Queue()
		threading.Thread(target=self._pump, daemon=True).start()
		self.last = 0
		try:
			self._initialize(start_timeout)
			self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
		except McpError:
			self.close()
			raise

	def _pump(self):
		with contextlib.suppress(OSError, ValueError):
			for line in self.proc.stdout:
				self.lines.put(line)
		self.lines.put(None)

	def _send(self, message):
		try:
			self.proc.stdin.write(json.dumps(message).encode("utf-8") + b"\n")
			self.proc.stdin.flush()
		except (OSError, ValueError) as exc:
			raise McpError("the server ended") from exc

	def _request(self, method, params, timeout):
		self.last += 1
		self._send({"jsonrpc": "2.0", "id": self.last, "method": method, "params": params})
		deadline = time.monotonic() + timeout
		while True:
			try:
				line = self.lines.get(timeout=max(0.0, deadline - time.monotonic()))
			except queue.Empty:
				raise McpError(f"no answer to {method} in {timeout:.0f} s") from None
			if line is None:
				self.lines.put(None)
				with contextlib.suppress(subprocess.TimeoutExpired):
					self.proc.wait(timeout=5)
				raise McpError(f"the server ended (exit {self.proc.returncode})")
			try:
				message = json.loads(line)
			except ValueError:
				continue
			if isinstance(message, dict) and message.get("id") == self.last and "method" not in message:
				return message

	def close(self):
		"""End the server and everything it started."""
		with contextlib.suppress(OSError, ValueError):
			self.proc.stdin.close()
		try:
			self.proc.wait(timeout=5)
		except subprocess.TimeoutExpired:
			if sys.platform == "win32":
				subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proc.pid)], capture_output=True, check=False)
			else:
				with contextlib.suppress(OSError):
					os.killpg(self.proc.pid, signal.SIGKILL)
			with contextlib.suppress(subprocess.TimeoutExpired):
				self.proc.wait(timeout=5)
		with contextlib.suppress(OSError, ValueError):
			self.proc.stdout.close()


class HttpClient(_Session):
	"""A server at an address, spoken to in Streamable HTTP."""

	def __init__(self, url, start_timeout=90.0):
		self.url, self.last, self.headers = url, 0, {}
		reply = self._initialize(start_timeout)
		if "error" in reply:
			raise McpError(str(reply["error"].get("message", "error")))
		version = (reply.get("result") or {}).get("protocolVersion")
		if version:
			self.headers["MCP-Protocol-Version"] = version
		with self._post({"jsonrpc": "2.0", "method": "notifications/initialized"}, start_timeout):
			pass

	def _post(self, message, timeout):
		headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", **self.headers}
		request = urllib.request.Request(self.url, data=json.dumps(message).encode("utf-8"), headers=headers, method="POST")
		try:
			return hub.OPENER.open(request, timeout=timeout)
		except urllib.error.HTTPError as exc:
			return exc
		except (OSError, http.client.HTTPException) as exc:
			raise McpError(f"no answer to {message['method']}: {getattr(exc, 'reason', exc)}") from exc

	def _request(self, method, params, timeout):
		self.last += 1
		try:
			with self._post({"jsonrpc": "2.0", "id": self.last, "method": method, "params": params}, timeout) as reply:
				if session := reply.headers.get("Mcp-Session-Id"):
					self.headers["Mcp-Session-Id"] = session
				for message in _messages(reply):
					if isinstance(message, dict) and message.get("id") == self.last and "method" not in message:
						return message
				raise McpError(f"no answer to {method} (HTTP {reply.status})")
		except (OSError, http.client.HTTPException) as exc:
			raise McpError(f"no answer to {method}: {exc}") from exc

	def close(self):
		"""Nothing was started here."""


def _messages(reply):
	"""The JSON messages of a reply: its whole body, or each event of a stream as it comes."""
	if "text/event-stream" not in reply.headers.get("Content-Type", ""):
		with contextlib.suppress(ValueError):
			yield json.loads(reply.read())
		return
	data = []
	for raw in reply:
		line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
		if line.startswith("data:"):
			data.append(line[5:].removeprefix(" "))
		elif not line and data:
			with contextlib.suppress(ValueError):
				yield json.loads("\n".join(data))
			data = []
