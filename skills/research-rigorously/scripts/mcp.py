"""A stdio MCP client with only what a page read needs: initialize, one tools/call at a time, kill by pid.

The server's stderr is thrown away, never printed: it can hold a key.
"""

import contextlib
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time


class McpError(Exception):
	"""The server did not start, did not answer, or ended."""


class Client:
	def __init__(self, cmd, start_timeout=90.0):
		group = {} if sys.platform == "win32" else {"start_new_session": True}
		self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **group)
		self.lines = queue.Queue()
		threading.Thread(target=self._pump, daemon=True).start()
		self.last = 0
		try:
			self._request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "research-rigorously", "version": "1"}}, start_timeout)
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

	def call(self, tool, arguments, timeout=180.0):
		"""(the call failed, its text)."""
		message = self._request("tools/call", {"name": tool, "arguments": arguments}, timeout)
		if "error" in message:
			return True, str(message["error"].get("message", "error"))
		result = message.get("result") or {}
		return bool(result.get("isError")), "\n".join(c.get("text", "") for c in result.get("content", []) if c.get("type") == "text")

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
