"""Calls the mcp-key-rotation skill's `rotate.py` by skill name (ADR 0051). No import and no relative path: a subprocess over a JSON contract.

`rotate.py` is found through env `MCP_KEY_ROTATION_DIR`, then `~/.claude/skills/mcp-key-rotation`, then `~/.agents/skills/mcp-key-rotation`.
`run=` is the test seam. `state --json --service all` is cached until `drop_cache()` (one fetch step or one phase step) or any `rotate` call.
"""

import json
import os
import subprocess
import sys
import threading
from pathlib import Path

SKILL = "mcp-key-rotation"
INSTALL_HINT = "install the mcp-key-rotation skill (`bunx skills add <this repo> --skill mcp-key-rotation -g`) or set MCP_KEY_ROTATION_DIR to its directory"
TIMEOUT = 30.0  # rotate.py may run a 12 s vendor verification; never kill one in progress


class RotationError(RuntimeError):
    pass


def locate(environ=None, home=None):
    env = os.environ if environ is None else environ
    base = Path(home) if home else Path.home()
    dirs = [Path(env["MCP_KEY_ROTATION_DIR"])] if env.get("MCP_KEY_ROTATION_DIR") else []
    dirs += [base / ".claude" / "skills" / "mcp-key-rotation", base / ".agents" / "skills" / "mcp-key-rotation"]
    for found in dirs:
        if (found / "rotate.py").is_file():
            return found / "rotate.py"
    raise RotationError(f"rotate.py not found: {INSTALL_HINT}")


class Client:
    def __init__(self, state_root=None, env_path=None, run=subprocess.run, find=locate, timeout=TIMEOUT):
        self.state_root = state_root
        self.env_path = env_path
        self._run = run
        self._find = find
        self.timeout = timeout
        self._state = None
        self._pools = None
        self._classes = {}
        # Wave tasks share one client across threads: one lock over the cached state,
        # so a drop by one thread never lands between another's load and read.
        self._lock = threading.RLock()

    def _call(self, *args, text=None):
        script = self._find()
        try:
            proc = self._run([sys.executable, "-I", str(script), *args], capture_output=True, text=True, check=False, timeout=self.timeout, input=text)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RotationError(f"rotate.py {args[0]} did not run: {type(exc).__name__}") from exc
        if proc.returncode != 0:
            raise RotationError(f"rotate.py {' '.join(args[:2])} failed ({proc.returncode}): {(proc.stderr or '')[:200]}")
        try:
            return json.loads(proc.stdout)
        except ValueError as exc:
            raise RotationError(f"rotate.py {args[0]} printed no JSON") from exc

    def _common(self):
        out = []
        if self.state_root:
            out += ["--state-root", str(self.state_root)]
        if self.env_path:
            out += ["--env-path", str(self.env_path)]
        return out

    def launch(self, pool, argv):
        """`argv` run through `rotate.py --run`: the pool's active key is read afresh, and the child's stdout and exit code pass through."""
        return [sys.executable, "-I", str(self._find()), "--service", pool, "--client", "cli", *self._common(), "--run", *argv]

    def drop_cache(self):
        with self._lock:
            self._state = None

    def pools(self):
        with self._lock:
            if self._pools is None:
                self._pools = self._call("pools", "--json")["pools"]
            return self._pools

    def env_name(self, pool):
        return self.pools()[pool]["env"]

    def classify(self, pool, status=None, code=None):
        key = (pool, status, code)
        with self._lock:
            if key not in self._classes:
                args = ["classify", "--service", pool]
                for flag, value in (("--status", status), ("--code", code)):
                    if value not in (None, "", "-"):
                        args += [flag, str(value)]
                self._classes[key] = self._call(*args)["class"]
            return self._classes[key]

    def classify_text(self, pool, text):
        """`credit`, `bad_key` or `unknown` for failure text with no status or code (a CLI's output); the text goes on stdin, never argv."""
        return self._call("classify", "--service", pool, "--route", "bash", "--text-stdin", text=text)["class"]

    def state(self, pool):
        with self._lock:
            if self._state is None:
                self._state = self._call("state", "--json", "--service", "all", *self._common())["pools"]
            return self._state[pool]

    def rotate(self, pool, generation, reason="credit"):
        with self._lock:
            self.drop_cache()
            return self._call("rotate", "--service", pool, "--if-generation", str(int(generation)), "--reason", reason, *self._common())
