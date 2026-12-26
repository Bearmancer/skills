"""The rotation check bar: `rotate.py selfcheck [--list] [-k SUBSTR]`.

Offline. Every case builds a temp HOME (`HOME` and `USERPROFILE`) with fake `~/.secrets/<Vendor>.env` files and fake app
configs, and a temp copy of the skill whose `vendors.json` points every usage URL at a stub on 127.0.0.1. Behaviour cases
run `rotate.py` as a child through `python -I`; mark-level cases call `core` in-process under the same temp HOME.
Cases run side by side in worker processes, except those registered `alone`, which run one at a time after them.
`safety.no-fake-key-in-output` is the last case: it scans the output and `follow.log` of every case.
"""

import contextlib
import http.server
import json
import os
import secrets as rnd
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from rotation import core

CHECKS = []
ALONE = set()
LOG = []
FAKE_KEYS = set()
PY = [sys.executable, "-I", "-c"]


def check(name, alone=False):
	def deco(fn):
		assert name not in dict(CHECKS), f"two cases named {name}"
		CHECKS.append((name, fn))
		if alone:
			ALONE.add(name)
		return fn

	return deco


# ---------------------------------------------------------------- fixtures


def fake_key(tag):
	key = f"fakekey-{tag}-{rnd.token_hex(10)}"
	FAKE_KEYS.add(key)
	return key


def tav(used, limit):
	return {"account": {"plan_usage": used, "plan_limit": limit}}


def fire(remaining, plan=1000, end="2099-01-05T00:00:00Z"):
	return {"data": {"remainingCredits": remaining, "planCredits": plan, "billingPeriodEnd": end}}


def zen(used, limit, end="2099-01-05T00:00:00Z"):
	return {"usage_credits": used, "credit_limit": limit, "period_ends_at": end}


class Handler(http.server.BaseHTTPRequestHandler):
	def do_GET(self):
		table, path = self.server.table, urllib.parse.urlsplit(self.path).path
		key = next((v.removeprefix("Bearer ") for v in self.headers.values() if (path, v.removeprefix("Bearer ")) in table), None)
		spec = table.get((path, key)) or table.get((path, None)) or {"status": 401, "body": {"error": "Unauthorized"}}
		self.server.hits.append((path, key))
		time.sleep(spec.get("delay", 0))
		body = spec["body"] if isinstance(spec["body"], str) else json.dumps(spec["body"])
		with contextlib.suppress(OSError):
			self.send_response(spec["status"])
			self.send_header("Content-Length", str(len(body.encode())))
			self.end_headers()
			self.wfile.write(body.encode())

	def log_message(self, *_):
		pass


class Box:
	"""A temp HOME, a temp copy of the skill whose usage URLs hit the stub, and the stub itself."""

	def __enter__(self):
		self.tmp = Path(tempfile.mkdtemp(prefix="rotcheck-"))
		self.home, self.skill = self.tmp / "home", self.tmp / "skill"
		self.home.mkdir()
		self.skill.mkdir()
		shutil.copy2(core.SKILL_DIR / "rotate.py", self.skill / "rotate.py")
		shutil.copytree(core.SKILL_DIR / "rotation", self.skill / "rotation", ignore=shutil.ignore_patterns("__pycache__"))
		self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
		self.server.daemon_threads, self.server.table, self.server.hits = True, {}, []
		threading.Thread(target=self.server.serve_forever, daemon=True).start()
		self.vendors = json.loads((core.SKILL_DIR / "vendors.json").read_text(encoding="utf-8"))
		for entry in self.vendors.values():
			for source in entry["usage"]:
				source["url"] = f"http://127.0.0.1:{self.server.server_port}{urllib.parse.urlsplit(source['url']).path}"
		self.write_vendors()
		self.saved = {k: os.environ.get(k) for k in ("HOME", "USERPROFILE", "NO_PROXY", "no_proxy")}
		os.environ.update(HOME=str(self.home), USERPROFILE=str(self.home), NO_PROXY="*", no_proxy="*")
		self.saved_dir, core.SKILL_DIR = core.SKILL_DIR, self.skill
		core.LOGGED.clear()
		return self

	def __exit__(self, *_):
		core.SKILL_DIR = self.saved_dir
		for key, value in self.saved.items():
			os.environ.pop(key, None) if value is None else os.environ.__setitem__(key, value)
		self.server.shutdown()
		self.server.server_close()
		with contextlib.suppress(OSError):
			LOG.append((self.home / ".rigor" / "follow.log").read_text(encoding="utf-8"))
		shutil.rmtree(self.tmp, ignore_errors=True)

	def write_vendors(self):
		(self.skill / "vendors.json").write_text(json.dumps(self.vendors), encoding="utf-8")

	def secrets(self, vendor, lines):
		"""Write `~/.secrets/<Vendor>.env`: (label, key) pairs become `label=key`, strings are written as they are."""
		folder = self.home / ".secrets"
		folder.mkdir(exist_ok=True)
		text = "".join((f"{line[0]}={line[1]}" if isinstance(line, tuple) else line) + "\n" for line in lines)
		(folder / f"{vendor.capitalize()}.env").write_text(text, encoding="utf-8")

	def path(self, vendor, source=0):
		return urllib.parse.urlsplit(self.vendors[vendor]["usage"][source]["url"]).path

	def reply(self, vendor, key, status=200, body=None, source=0, delay=0):
		self.server.table[(self.path(vendor, source), key)] = {"status": status, "body": body if body is not None else {}, "delay": delay}

	def hits(self, vendor=None):
		return [h for h in self.server.hits if vendor is None or h[0] in {self.path(vendor, i) for i in range(len(self.vendors[vendor]["usage"]))}]

	def run(self, *args, extra_env=None, timeout=60):
		env = {k: v for k, v in os.environ.items() if k not in {e["env"] for e in self.vendors.values()}}
		env.update(extra_env or {})
		done = subprocess.run([sys.executable, "-I", str(self.skill / "rotate.py"), *args], capture_output=True, env=env, timeout=timeout, stdin=subprocess.DEVNULL)  # noqa: S603
		out, err = done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")
		LOG.extend((out, err))
		return SimpleNamespace(code=done.returncode, out=out, err=err)

	def mark(self, vendor, fp):
		path = self.home / ".rigor" / "marks" / vendor / fp
		return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

	def put_mark(self, vendor, fp, kind, until):
		assert core.write_mark(vendor, fp, kind, until)

	def state(self, vendor):
		done = self.run("state", vendor)
		assert done.code == 0, done.err
		return json.loads(done.out)["vendors"][vendor]


def pair(box, vendor, count=2, tag=None):
	"""`count` fake keys written to the vendor's secrets file; returns [(label, key, fp)]."""
	rows = [(chr(65 + i), fake_key(f"{tag or vendor}{i}")) for i in range(count)]
	box.secrets(vendor, rows)
	return [(label, key, core.fingerprint(key)) for label, key in rows]


def free_port():
	with socket.socket() as sock:
		sock.bind(("127.0.0.1", 0))
		return sock.getsockname()[1]


# ---------------------------------------------------------------- cli


@check("cli.four-commands")
def _():
	sub = next(a for a in core.build_parser()._actions if a.__class__.__name__ == "_SubParsersAction")
	assert set(sub.choices) == {"run", "next", "state", "selfcheck"}, set(sub.choices)
	with Box() as box:
		assert box.run("bogus").code == 2
		assert box.run().code == 2
		assert box.run("run", "tavily").code == 2
		assert box.run("run", "nosuchvendor", "--follow").code == 2
		listed = box.run("selfcheck", "--list")
		assert listed.code == 0 and "cli.four-commands" in listed.out


@check("cli.old-flag-exits-2")
def _():
	with Box() as box:
		assert box.run("--service", "tavily", "--next").code == 2


@check("cli.next-output")
def _():
	with Box() as box:
		(la, ka, fa), (lb, kb, fb) = pair(box, "tavily")
		first = box.run("next", "tavily")
		out = json.loads(first.out)
		assert first.code == 0 and out["vendor"] == "tavily"
		assert out["from"] == {"label": la, "fingerprint": fa} and out["to"] == {"label": lb, "fingerprint": fb}, out
		assert week_out(out["resets"]), out
		assert box.mark("tavily", fa) == {"kind": "credit", "until": out["resets"]}
		second = json.loads(box.run("next", "tavily").out)
		assert second["from"] == {"label": lb, "fingerprint": fb} and second["to"] is None
		third = json.loads(box.run("next", "tavily").out)
		assert third["from"] is None and third["to"] is None


@check("cli.no-path-argument")
def _():
	parser = core.build_parser()
	options = set()
	for action in parser._actions:
		if action.__class__.__name__ == "_SubParsersAction":
			for sub in action.choices.values():
				options.update(o for a in sub._actions for o in a.option_strings)
	assert options == {"-h", "--help", "--follow", "--list", "-k"}, options
	with Box() as box:
		assert box.run("state", str(box.home)).code == 2
		assert box.run("state", "--secrets", str(box.home)).code == 2
		assert box.run("next", "tavily", "--config", str(box.home)).code == 2


# ---------------------------------------------------------------- lint


def lint_with(change):
	vendors = core.load_vendors()
	change(vendors)
	return core.lint_vendors(vendors)


@check("lint.vendors-six-entries")
def _():
	assert core.lint_vendors(core.load_vendors()) == []
	assert lint_with(lambda v: v.pop("exa"))
	assert lint_with(lambda v: v.update(extra=dict(v["exa"])))


@check("lint.fields-present")
def _():
	assert lint_with(lambda v: v["tavily"].pop("spent_below"))
	assert lint_with(lambda v: v["tavily"].pop("fixed_env"))
	assert lint_with(lambda v: v["tavily"].update(extra=1))


@check("lint.usage-source")
def _():
	assert lint_with(lambda v: v["tavily"]["usage"][0].update(source=""))
	assert lint_with(lambda v: v["tavily"]["usage"][0].pop("source"))
	assert lint_with(lambda v: v["tavily"].update(usage=[]))
	assert all(len(core.load_vendors()[n]["usage"]) == (2 if n == "brightdata" else 1) for n in core.load_vendors())


@check("lint.command-pinned")
def _():
	assert lint_with(lambda v: v["exa"].update(command=["bun", "x", "exa-mcp-server@latest"]))
	assert lint_with(lambda v: v["exa"].update(command=["bun", "x", "exa-mcp-server"]))
	assert not lint_with(lambda v: v["exa"].update(command=["bun", "x", "@scope/pkg@1.2.3"]))


@check("lint.spent-below-number")
def _():
	for bad in (-1, "0", True, None):
		assert lint_with(lambda v, bad=bad: v["zenrows"].update(spent_below=bad)), bad
	for good in (0, 5, 0.5):
		assert not lint_with(lambda v, good=good: v["zenrows"].update(spent_below=good)), good


# ---------------------------------------------------------------- secrets


@check("secrets.first-readable-live")
def _():
	with Box() as box:
		box.secrets("tavily", ["junk", ("A", "ka"), ("B", "kb")])
		assert core.resolve("tavily").label == "A"
		assert core.resolve("tavily").fp == core.fingerprint("ka") and len(core.fingerprint("ka")) == 12


@check("secrets.skip-blank-and-hash")
def _():
	with Box() as box:
		box.secrets("tavily", ["", "   ", "# X=y", ("A", "k1")])
		keys, unreadable = core.read_secrets("tavily")
		assert [(k.line, k.label, k.key) for k in keys] == [(4, "A", "k1")] and unreadable == []


@check("secrets.unreadable-line-number-only")
def _():
	with Box() as box:
		box.secrets("tavily", ["novalue-secret-text", "B=", ("A", fake_key("t"))])
		keys, unreadable = core.read_secrets("tavily")
		assert [k.label for k in keys] == ["A"] and unreadable == [1, 2]
		done = box.run("state", "tavily")
		assert json.loads(done.out)["vendors"]["tavily"]["unreadable_lines"] == [1, 2]
		assert "novalue-secret-text" not in done.out + done.err


@check("secrets.move-line-changes-live")
def _():
	with Box() as box:
		box.secrets("tavily", [("A", "ka"), ("B", "kb")])
		assert core.resolve("tavily").label == "A"
		box.secrets("tavily", [("B", "kb"), ("A", "ka")])
		assert core.resolve("tavily").label == "B"


@check("secrets.stem-case-insensitive")
def _():
	for name in ("tavily.env", "TAVILY.env", "Tavily.ENV"):
		with Box() as box:
			folder = box.home / ".secrets"
			folder.mkdir()
			(folder / name).write_text("A=k1\n", encoding="utf-8")
			assert core.resolve("tavily").label == "A", name
			assert core.resolve("exa") is None


@check("secrets.no-quote-or-export-stripping")
def _():
	with Box() as box:
		box.secrets("tavily", ['A="quoted"', "export B=v2", " C = k3 "])
		keys, _ = core.read_secrets("tavily")
		assert [(k.label, k.key) for k in keys] == [("A", '"quoted"'), ("export B", "v2"), ("C", "k3")]


# ---------------------------------------------------------------- marks


@check("marks.path-and-json")
def _():
	with Box() as box:
		((_, _, fp), (_, _, fp2)) = pair(box, "tavily")
		until = core.utcnow() + timedelta(days=3)
		box.put_mark("tavily", fp, "credit", until)
		path = box.home / ".rigor" / "marks" / "tavily" / fp
		assert path.is_file() and json.loads(path.read_text(encoding="utf-8")) == {"kind": "credit", "until": core.iso(until)}
		assert core.read_mark("tavily", fp) == {"kind": "credit", "until": core.iso(until)}
		assert core.resolve("tavily").fp == fp2
		core.clear_mark("tavily", fp)
		assert not path.exists()


@check("marks.expired-credit-deleted")
def _():
	with Box() as box:
		((_, _, fp), _) = pair(box, "tavily")
		box.put_mark("tavily", fp, "credit", core.utcnow() - timedelta(seconds=5))
		assert core.read_mark("tavily", fp) is None and box.mark("tavily", fp) is None
		assert core.resolve("tavily").fp == fp


@check("marks.bad-key-expires-in-7-days")
def _():
	with Box() as box:
		key = fake_key("bk")
		box.secrets("tavily", [("A", key)])
		box.reply("tavily", key, 401, {"detail": {"error": "Unauthorized"}})
		keyline = core.resolve("tavily")
		assert core.check("tavily", keyline, "Tavily API error: bad") == "bad_key"
		mark = box.mark("tavily", keyline.fp)
		assert mark["kind"] == "bad_key" and abs((core.parse_iso(mark["until"]) - (core.utcnow() + timedelta(days=7))).total_seconds()) < 10, mark
		assert core.resolve("tavily") is None


@check("marks.expired-bad-key-deleted")
def _():
	with Box() as box:
		((_, _, fp), _) = pair(box, "tavily")
		box.put_mark("tavily", fp, "bad_key", core.utcnow() - timedelta(days=1))
		assert core.read_mark("tavily", fp) is None and box.mark("tavily", fp) is None


@check("marks.orphan-deleted-by-state")
def _():
	with Box() as box:
		rows = pair(box, "tavily")
		for _, key, _ in rows:
			box.reply("tavily", key, 200, tav(5, 1000))
		for folder in ("marks", "checks"):
			orphan = box.home / ".rigor" / folder / "tavily" / "deadbeef0000"
			orphan.parent.mkdir(parents=True)
			orphan.write_text("{}", encoding="utf-8")
		assert box.state("tavily")["keys"]
		for folder in ("marks", "checks"):
			assert not (box.home / ".rigor" / folder / "tavily" / "deadbeef0000").exists(), folder


@check("marks.torn-read-no-crash")
def _():
	with Box() as box:
		((_, _, fa), (lb, _, fb)) = pair(box, "tavily")
		path = box.home / ".rigor" / "marks" / "tavily" / fa
		path.parent.mkdir(parents=True)
		path.write_text('{"kind": "cre', encoding="utf-8")
		assert core.read_mark("tavily", fa)["kind"] == "unreadable" and core.resolve("tavily").fp == fb
		path.write_text('{"kind": "credit", "until": null}', encoding="utf-8")
		assert core.read_mark("tavily", fa)["kind"] == "unreadable"
		path.write_text("{}", encoding="utf-8")
		real = Path.read_text

		def locked(self, *a, **k):
			if self.name == fa:
				raise PermissionError("locked")
			return real(self, *a, **k)

		Path.read_text = locked
		try:
			assert core.read_mark("tavily", fa)["kind"] == "unreadable" and core.resolve("tavily").fp == fb
		finally:
			Path.read_text = real


@check("marks.locked-replace-no-crash")
def _():
	with Box() as box:
		target = box.home / ".rigor" / "marks" / "tavily" / "aaaaaaaaaaaa"
		real, calls = os.replace, []

		def locked(*_):
			calls.append(1)
			raise PermissionError("locked")

		os.replace = locked
		try:
			assert core.write_atomic(target, "x") is False
		finally:
			os.replace = real
		assert len(calls) == 5 and not target.exists() and not list(target.parent.glob("*.tmp*"))
		calls.clear()

		def flaky(src, dst):
			calls.append(1)
			if len(calls) < 3:
				raise PermissionError("locked")
			real(src, dst)

		os.replace = flaky
		try:
			assert core.write_atomic(target, "x") is True
		finally:
			os.replace = real
		assert target.read_text(encoding="utf-8") == "x" and len(calls) == 3


@check("marks.unreadable-counts-live")
def _():
	with Box() as box:
		((_, ka, fa), (_, kb, fb)) = pair(box, "tavily")
		path = box.home / ".rigor" / "marks" / "tavily" / fa
		path.parent.mkdir(parents=True)
		path.write_text("garbage", encoding="utf-8")
		assert core.read_mark("tavily", fa)["kind"] == "unreadable" and core.resolve("tavily").fp == fb
		box.reply("tavily", ka, 200, tav(5, 1000))
		box.reply("tavily", kb, 200, tav(5, 1000))
		rows = {r["fingerprint"]: r for r in box.state("tavily")["keys"]}
		assert rows[fa]["changed"] == "cleared" and not path.exists(), rows[fa]


# ---------------------------------------------------------------- reset


@check("reset.usage-field")
def _():
	with Box() as box:
		(_, ka, fa), (_, kb, fb) = pair(box, "firecrawl")
		box.reply("firecrawl", ka, 200, fire(0, end="2099-01-05T00:00:00Z"))
		box.reply("firecrawl", kb, 200, fire(0, end="2000-01-05T00:00:00Z"))
		rows = {r["fingerprint"]: r for r in box.state("firecrawl")["keys"]}
		assert box.mark("firecrawl", fa)["kind"] == "credit" and week_out(box.mark("firecrawl", fa)["until"]), "a later reset is capped at 7 days"
		assert rows[fa]["usage"]["reset"] == "2099-01-05T00:00:00Z"
		assert week_out(box.mark("firecrawl", fb)["until"]), "a past reset falls through to 7 days"


@check("reset.seven-day-cap")
def _():
	def at(*ymdhms):
		return datetime(*ymdhms, tzinfo=UTC)

	now = at(2026, 12, 19)
	assert core.credit_until(core.Usage(200, True, [0], [None], None, None), now) == at(2026, 12, 26)
	assert core.credit_until(core.Usage(200, True, [0], [None], at(2026, 12, 25), None), now) == at(2026, 12, 25)
	assert core.credit_until(core.Usage(200, True, [0], [None], at(2026, 12, 1), None), now) == at(2026, 12, 26)


# ---------------------------------------------------------------- usage


def read(box, vendor, key, entry=None, deadline=10):
	return core.usage_read(entry or box.vendors[vendor], key, deadline)


def week_out(until):
	return abs((core.parse_iso(until) - (core.utcnow() + timedelta(days=7))).total_seconds()) < 60


def keyed(box, vendor, tag="u"):
	key = fake_key(tag)
	box.secrets(vendor, [("A", key)])
	return key, core.resolve(vendor)


@check("usage.401-bad-key")
def _():
	with Box() as box:
		key, keyline = keyed(box, "tavily")
		box.reply("tavily", key, 401, {"detail": {"error": "Unauthorized: missing or invalid API key."}})
		usage = read(box, "tavily", key)
		assert usage.status == 401 and usage.spent is None and usage.error is None and core.is_bad_key(usage)
		assert core.check("tavily", keyline, "x") == "bad_key" and box.mark("tavily", keyline.fp)["kind"] == "bad_key"
	with Box() as box:
		key, keyline = keyed(box, "brightdata")
		for source in (0, 1):
			box.reply("brightdata", key, 401, "Invalid credentials", source=source)
		assert core.is_bad_key(read(box, "brightdata", key))
	with Box() as box:  # a 402 answer counts as spent: the key gets a credit mark until the fallback reset
		key, keyline = keyed(box, "tavily")
		box.reply("tavily", key, 402, {"detail": "The API key has exceeded its spending budget"})
		usage = read(box, "tavily", key)
		assert usage.status == 402 and usage.spent is True and usage.error is None and core.is_spent(usage) and "spending budget" in usage.bodies[0], usage
		assert core.check("tavily", keyline, "x") == "credit"
		assert box.mark("tavily", keyline.fp)["kind"] == "credit" and week_out(box.mark("tavily", keyline.fp)["until"])


@check("usage.remaining-at-spent-below-credit")
def _():
	with Box() as box:
		key, keyline = keyed(box, "firecrawl")
		box.reply("firecrawl", key, 200, fire(0))
		usage = read(box, "firecrawl", key)
		assert usage.spent is True and core.is_spent(usage) and usage.remaining == [0] and usage.limit == [1000]
		assert core.check("firecrawl", keyline, "Tool failed") == "credit"
		assert box.mark("firecrawl", keyline.fp)["kind"] == "credit" and week_out(box.mark("firecrawl", keyline.fp)["until"])


@check("usage.remaining-positive-no-mark")
def _():
	with Box() as box:
		key, keyline = keyed(box, "firecrawl")
		box.reply("firecrawl", key, 200, fire(7))
		usage = read(box, "firecrawl", key)
		assert usage.spent is False and usage.remaining == [7]
		assert core.check("firecrawl", keyline, "Tool failed") is None and box.mark("firecrawl", keyline.fp) is None


@check("usage.unknown-no-mark")
def _():
	bodies = [(200, {"data": {}}), (200, "not json"), (200, [1]), (200, {"data": {"remainingCredits": "5"}}), (200, {"data": {"remainingCredits": None}}), (500, {"error": "x"}), (403, {"error": "x"})]
	for status, body in bodies:
		with Box() as box:
			key, keyline = keyed(box, "firecrawl")
			box.reply("firecrawl", key, status, body)
			usage = read(box, "firecrawl", key)
			assert usage.spent is None and usage.error and not core.is_bad_key(usage), (status, body, usage)
			assert core.check("firecrawl", keyline, "x") is None and box.mark("firecrawl", keyline.fp) is None


@check("usage.network-error-no-mark")
def _():
	with Box() as box:
		key, keyline = keyed(box, "tavily")
		box.vendors["tavily"]["usage"][0]["url"] = f"http://127.0.0.1:{free_port()}/usage"
		box.write_vendors()
		usage = read(box, "tavily", key)
		assert usage.status is None and usage.spent is None and usage.error
		assert core.check("tavily", keyline, "x") is None and box.mark("tavily", keyline.fp) is None


@check("usage.limit-minus-used")
def _():
	with Box() as box:
		key, _ = keyed(box, "zenrows")
		for used, spent in ((4000, False), (5000, True), (6000, True)):
			box.reply("zenrows", key, 200, zen(used, 5000))
			usage = read(box, "zenrows", key)
			assert usage.spent is spent and usage.remaining == [5000 - used] and usage.limit == [5000], (used, usage)
		entry = json.loads(json.dumps(box.vendors["firecrawl"]))
		entry["usage"][0]["used"] = "data.used"
		fkey = fake_key("f")
		box.reply("firecrawl", fkey, 200, {"data": {"remainingCredits": 0, "planCredits": 1000, "used": 1025}})
		assert read(box, "firecrawl", fkey, entry).spent is True
		box.reply("firecrawl", fkey, 200, {"data": {"remainingCredits": 500, "planCredits": 1000, "used": 1025}})
		assert read(box, "firecrawl", fkey, entry).spent is False, "a remaining path wins over limit minus used"


@check("usage.every-source-spent-brightdata")
def _():
	with Box() as box:
		key, keyline = keyed(box, "brightdata")
		box.reply("brightdata", key, 200, {"balance": -0.01}, source=0)
		box.reply("brightdata", key, 200, {"left_credits": 0}, source=1)
		usage = read(box, "brightdata", key)
		assert usage.spent is True and usage.remaining == [-0.01, 0]
		assert core.check("brightdata", keyline, "Usage limit reached") == "credit"


@check("usage.brightdata-one-source-above-not-spent")
def _():
	with Box() as box:
		key, keyline = keyed(box, "brightdata")
		for balance, credits in ((-0.01, 5), (2, 0), (5, -5)):
			box.reply("brightdata", key, 200, {"balance": balance}, source=0)
			box.reply("brightdata", key, 200, {"left_credits": credits}, source=1)
			assert read(box, "brightdata", key).spent is False, (balance, credits)
		assert core.check("brightdata", keyline, "x") is None and box.mark("brightdata", keyline.fp) is None
		box.reply("brightdata", key, 402, "payment required", source=0)
		box.reply("brightdata", key, 200, {"left_credits": 5}, source=1)
		usage = read(box, "brightdata", key)
		assert usage.status == 402 and usage.spent is False, "a 402 on one source with the other above spent_below is not spent"
		assert core.check("brightdata", keyline, "y") is None and box.mark("brightdata", keyline.fp) is None


@check("usage.brightdata-mixed-401-unknown")
def _():
	with Box() as box:
		key, keyline = keyed(box, "brightdata")
		box.reply("brightdata", key, 200, {"balance": 3}, source=0)
		box.reply("brightdata", key, 401, "Invalid credentials", source=1)
		usage = read(box, "brightdata", key)
		assert usage.spent is None and not core.is_bad_key(usage) and usage.error and "trials/free_tier" in usage.error, usage
		assert core.check("brightdata", keyline, "x") is None and box.mark("brightdata", keyline.fp) is None


@check("usage.brightdata-missing-billing-read-visible-unknown")
def _():
	with Box() as box:
		key, keyline = keyed(box, "brightdata")
		box.reply("brightdata", key, 200, {"balance": 3}, source=0)
		box.reply("brightdata", key, 403, "forbidden", source=1)
		usage = read(box, "brightdata", key)
		assert usage.spent is None and usage.remaining == [3, None] and usage.error == "trials/free_tier 403: key lacks permission", usage
		assert core.check("brightdata", keyline, "x") is None and box.mark("brightdata", keyline.fp) is None


@check("usage.spent-below-threshold")
def _():
	with Box() as box:
		key, _ = keyed(box, "firecrawl")
		entry = json.loads(json.dumps(box.vendors["firecrawl"]))
		entry["spent_below"] = 5
		for remaining, spent in ((5, True), (6, False), (4.99, True), (0, True)):
			box.reply("firecrawl", key, 200, fire(remaining))
			assert read(box, "firecrawl", key, entry).spent is spent, remaining


@check("usage.tavily-plan-credits")
def _():
	with Box() as box:
		key, keyline = keyed(box, "tavily")
		assert len(box.vendors["tavily"]["usage"]) == 1
		box.reply("tavily", key, 200, tav(1001, 1000))
		usage = read(box, "tavily", key)
		assert usage.spent is True and usage.remaining == [-1] and usage.limit == [1000] and usage.reset is None
		now = core.utcnow()
		assert core.credit_until(usage, now) == now + timedelta(days=7)
		box.reply("tavily", key, 200, tav(10, 1000))
		assert read(box, "tavily", key).spent is False
		box.reply("tavily", key, 200, tav(10, None))
		assert read(box, "tavily", key).spent is None


@check("usage.deadline-caps-total", alone=True)
def _():
	assert core.USAGE_DEADLINE == 10
	with Box() as box:
		key, _ = keyed(box, "brightdata")
		box.reply("brightdata", key, 200, {"balance": 3}, source=0, delay=1.5)
		box.reply("brightdata", key, 200, {"left_credits": 3}, source=1, delay=1.5)
		start = time.monotonic()
		usage = read(box, "brightdata", key, deadline=2.0)
		elapsed = time.monotonic() - start
		assert elapsed < 2.4 and usage.spent is None and "deadline" in usage.error, (elapsed, usage)
		assert len(box.hits("brightdata")) == 1, "the second source is not called with under 1 s left"


# ---------------------------------------------------------------- script


def run_script(box, vendor, code, *args, extra_env=None):
	return box.run("run", vendor, "--", *PY, code, *args, extra_env=extra_env)


def last_line(text):
	return json.loads(text.rstrip().splitlines()[-1])


@check("script.child-exit-code")
def _():
	with Box() as box:
		(_, ka, _), _ = pair(box, "tavily")
		box.reply("tavily", ka, 200, tav(1, 1000))
		done = run_script(box, "tavily", "import sys; print('out'); sys.exit(3)")
		assert done.code == 3 and done.out.replace("\r\n", "\n") == "out\n"
		assert run_script(box, "tavily", "pass").code == 0
		assert box.mark("tavily", core.fingerprint(ka)) is None


@check("script.rotated-75")
def _():
	with Box() as box:
		(la, ka, fa), (lb, kb, fb) = pair(box, "tavily")
		box.reply("tavily", ka, 401, {"detail": {"error": "Unauthorized"}})
		code = f"import os, sys, hashlib; fp = hashlib.sha256(os.environ['TAVILY_API_KEY'].encode()).hexdigest()[:12]; print(fp); sys.exit(1 if fp == '{fa}' else 0)"
		failed = run_script(box, "tavily", code)
		assert failed.code == 75 and last_line(failed.err) == {"vendor": "tavily", "outcome": "rotated", "label": lb, "fingerprint": fb}, failed
		assert box.mark("tavily", fa)["kind"] == "bad_key"
		retry = run_script(box, "tavily", code)
		assert retry.code == 0 and retry.out.strip() == fb


@check("script.spent-69")
def _():
	with Box() as box:
		((_, ka, fa),) = pair(box, "tavily", count=1)
		box.reply("tavily", ka, 200, tav(1001, 1000))
		marker = box.home / "ran"
		code = f"import sys, pathlib; pathlib.Path(r'{marker}').write_text('x'); sys.stderr.write('Payment required'); sys.exit(1)"
		failed = run_script(box, "tavily", code)
		want = {"vendor": "tavily", "outcome": "spent", "resets": box.mark("tavily", fa)["until"]}
		assert failed.code == 69 and last_line(failed.err) == want and week_out(want["resets"]), failed
		marker.unlink()
		again = run_script(box, "tavily", code)
		assert again.code == 69 and last_line(again.err) == want and not marker.exists(), "no key is live: nothing is started"


@check("script.stdout-json-error-only")
def _():
	flagged = (1, "boom", '{"error": "json-boom"}')
	assert core.flagged_text_script(0, "e", '{"error": 1}') is None
	assert "json-boom" in core.flagged_text_script(*flagged) and "boom" in core.flagged_text_script(*flagged)
	assert core.flagged_text_script(1, "e", '{"result": "plain-boom"}') == "e"
	assert core.flagged_text_script(1, "e", "plain-boom") == "e"
	cases = [('sys.stdout.write(\'{"error": "json-boom"}\')', True), ('sys.stdout.write(\'{"result": "plain-boom"}\')', False), ("sys.stdout.write('plain-boom')", False)]
	for write, expect_in_log in cases:
		with Box() as box:
			((_, ka, _),) = pair(box, "tavily", count=1)
			box.reply("tavily", ka, 200, tav(1, 1000))
			assert run_script(box, "tavily", f"import sys; {write}; sys.exit(1)").code == 1
			log = (box.home / ".rigor" / "follow.log").read_text(encoding="utf-8")
			assert " checked " in log and ("-boom" in log) is expect_in_log, (write, log)


# ---------------------------------------------------------------- env


@check("env.strips-other-vendor-vars")
def _():
	with Box() as box:
		((_, key, fp),) = pair(box, "exa", count=1)
		names = {entry["env"] for entry in box.vendors.values()}
		stale = {name: fake_key(f"stale-{name}") for name in names}
		done = run_script(box, "exa", "import os, json, hashlib; names = json.loads(os.environ['WATCH']); print(json.dumps({n: n in os.environ for n in names})); print(hashlib.sha256(os.environ['EXA_API_KEY'].encode()).hexdigest()[:12])", extra_env={**stale, "WATCH": json.dumps(sorted(names))})
		present, fingerprint = done.out.splitlines()
		assert done.code == 0 and {n for n, there in json.loads(present).items() if there} == {"EXA_API_KEY"}, done
		assert fingerprint == fp, "the child holds the live key, not the stale variable"


@check("env.zenrows-autosignup-false")
def _():
	with Box() as box:
		pair(box, "zenrows", count=1)
		done = run_script(box, "zenrows", "import os; print(os.environ.get('ZENROWS_AUTO_SIGNUP'))", extra_env={"ZENROWS_AUTO_SIGNUP": "true"})
		assert done.out.strip() == "false"


# ---------------------------------------------------------------- state


@check("state.shape")
def _():
	with Box() as box:
		ka, kb = fake_key("sa"), fake_key("sb")
		box.secrets("tavily", [("A", ka), "novalue", ("B", kb)])
		box.reply("tavily", ka, 200, tav(10, 1000))
		box.reply("tavily", kb, 200, tav(1001, 1000))
		done = box.run("state")
		report = json.loads(done.out)
		assert set(report) == {"vendors", "apps"} and set(report["vendors"]) == {"apify", "brightdata", "exa", "firecrawl", "tavily", "zenrows"}
		tavily = report["vendors"]["tavily"]
		assert set(tavily) == {"keys", "unreadable_lines"} and tavily["unreadable_lines"] == [2]
		first, second = tavily["keys"]
		assert set(first) == {"line", "label", "fingerprint", "live", "mark", "usage", "changed"}
		assert set(first["usage"]) == {"status", "spent", "remaining", "limit", "reset", "error", "body"}
		assert (first["line"], first["label"], first["live"], first["changed"], first["mark"]) == (1, "A", True, None, None), first
		assert first["usage"] == {"status": 200, "spent": False, "remaining": [990], "limit": [1000], "reset": None, "error": None, "body": [None]}
		assert (second["line"], second["live"], second["changed"], second["mark"]["kind"]) == (3, False, "marked", "credit"), second
		assert report["vendors"]["exa"] == {"keys": [], "unreadable_lines": []}
		assert set(report["apps"]) == {"claude_code", "opencode", "unexpected"}


@check("state.marks-401")
def _():
	with Box() as box:
		(_, ka, fa), (_, kb, fb) = pair(box, "tavily")
		box.reply("tavily", ka, 401, {"detail": {"error": f"INVALID_API_KEY {ka}"}})
		box.reply("tavily", kb, 200, tav(1, 1000))
		rows = {r["fingerprint"]: r for r in box.state("tavily")["keys"]}
		excerpt = rows[fa]["usage"]["body"][0]
		assert "INVALID_API_KEY" in excerpt and ka not in excerpt and "[masked]" in excerpt and rows[fb]["usage"]["body"] == [None], excerpt
		assert rows[fa]["changed"] == "marked" and rows[fa]["usage"]["status"] == 401 and rows[fa]["mark"]["kind"] == "bad_key" and not rows[fa]["live"]
		assert abs((core.parse_iso(rows[fa]["mark"]["until"]) - (core.utcnow() + timedelta(days=7))).total_seconds()) < 60 and rows[fb]["live"]
		again = {r["fingerprint"]: r for r in box.state("tavily")["keys"]}
		assert again[fa]["changed"] is None and again[fa]["mark"] == rows[fa]["mark"]


@check("state.marks-spent")
def _():
	with Box() as box:
		(_, ka, fa), (_, kb, fb) = pair(box, "firecrawl")
		box.reply("firecrawl", ka, 200, fire(0, end="2099-03-01T00:00:00Z"))
		box.reply("firecrawl", kb, 200, fire(40))
		rows = {r["fingerprint"]: r for r in box.state("firecrawl")["keys"]}
		assert rows[fa]["changed"] == "marked" and rows[fa]["mark"]["kind"] == "credit" and week_out(rows[fa]["mark"]["until"]) and rows[fa]["usage"]["spent"] is True
		assert rows[fb]["changed"] is None and rows[fb]["live"]


@check("state.clears-credit")
def _():
	with Box() as box:
		(_, ka, fa), _ = pair(box, "tavily")
		box.put_mark("tavily", fa, "credit", core.utcnow() + timedelta(days=9))
		box.reply("tavily", ka, 200, tav(5, 1000))
		row = box.state("tavily")["keys"][0]
		assert row["changed"] == "cleared" and row["mark"] is None and row["live"] and box.mark("tavily", fa) is None


@check("state.clears-bad-key")
def _():
	with Box() as box:
		(_, ka, fa), (_, kb, fb) = pair(box, "tavily")
		for fp in (fa, fb):
			box.put_mark("tavily", fp, "bad_key", core.utcnow() + timedelta(days=3))
		box.reply("tavily", ka, 200, tav(5, 1000))
		box.reply("tavily", kb, 401, {"detail": {"error": "Unauthorized"}})
		rows = {r["fingerprint"]: r for r in box.state("tavily")["keys"]}
		assert rows[fa]["changed"] == "cleared" and box.mark("tavily", fa) is None
		assert rows[fb]["changed"] is None and box.mark("tavily", fb)["kind"] == "bad_key", "a 401 never clears a bad_key mark"
	with Box() as box:  # Exa-style no-balance source: a clean 2xx proves the key good, never spent
		(_, ka, fa), (_, kb, fb), (_, kc, fc) = pair(box, "exa", 3)
		until = core.utcnow() + timedelta(days=3)
		box.put_mark("exa", fa, "bad_key", until)
		box.put_mark("exa", fb, "credit", until)
		(core.marks_dir("exa") / fc).write_text("{", encoding="utf-8")
		for key in (ka, kb, kc):
			box.reply("exa", key, 200, {"object": "list", "data": []})
		rows = {r["fingerprint"]: r for r in box.state("exa")["keys"]}
		assert rows[fa]["changed"] == "cleared" and box.mark("exa", fa) is None
		assert rows[fb]["changed"] is None and box.mark("exa", fb)["kind"] == "credit" and not rows[fb]["live"], "a no-balance 2xx never clears a credit mark"
		assert rows[fc]["changed"] == "cleared" and box.mark("exa", fc) is None, "an unreadable mark is rewritten by a clean 2xx"


@check("state.unknown-unchanged")
def _():
	with Box() as box:
		(_, ka, fa), (_, kb, fb) = pair(box, "tavily")
		until = core.utcnow() + timedelta(days=3)
		box.put_mark("tavily", fa, "credit", until)
		box.put_mark("tavily", fb, "bad_key", until)
		box.reply("tavily", ka, 500, "oops")
		box.reply("tavily", kb, 200, "not json")
		rows = {r["fingerprint"]: r for r in box.state("tavily")["keys"]}
		assert all(r["changed"] is None and r["usage"]["spent"] is None and r["mark"] for r in rows.values()), rows
	with Box() as box:
		key, _ = keyed(box, "brightdata")
		box.reply("brightdata", key, 200, {"balance": 3}, source=0)
		box.reply("brightdata", key, 401, "Invalid credentials", source=1)
		row = box.state("brightdata")["keys"][0]
		assert row["changed"] is None and row["mark"] is None and row["usage"]["spent"] is None


def put_config(box, name, text):
	path = box.home / name
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_text(text, encoding="utf-8")


def entry_script(box):
	# `state` runs the box's copy, so its entry names that copy's rotate.py, resolved as core.SKILL_PATH is.
	return str((box.skill / "rotate.py").resolve())


def cc(box, vendor):
	return {"type": "stdio", "command": sys.executable, "args": ["-I", entry_script(box), "run", vendor, "--follow"]}


def oc(box, vendor):
	return {"type": "local", "command": [sys.executable, "-I", entry_script(box), "run", vendor, "--follow"]}


@check("state.app-entry-matches-same-file")
def _():
	# An entry that names the same interpreter and rotate.py by another spelling (a link, a `.` step, another slash or case) is ok.
	def entry(python, script):
		return {"type": "stdio", "command": python, "args": ["-I", script, "run", "tavily", "--follow"]}

	assert core.entry_matches("claude_code", "tavily", entry(core.PYTHON, core.SKILL_PATH))
	assert core.entry_matches("claude_code", "tavily", entry(core.PYTHON, os.path.join(os.path.dirname(core.SKILL_PATH), ".", "rotate.py")))
	assert core.entry_matches("claude_code", "tavily", entry(core.PYTHON.upper(), core.SKILL_PATH.replace("\\", "/")))
	with tempfile.TemporaryDirectory() as tmp:
		link = Path(tmp) / "rotate.py"
		try:
			link.symlink_to(core.SKILL_PATH)
		except OSError:
			link = None
		if link is not None:
			assert core.entry_matches("claude_code", "tavily", entry(core.PYTHON, str(link)))
		other = Path(tmp) / "other.py"
		other.write_text("", encoding="utf-8")
		assert not core.entry_matches("claude_code", "tavily", entry(core.PYTHON, str(other)))
	assert not core.entry_matches("claude_code", "tavily", {**entry(core.PYTHON, core.SKILL_PATH), "env": {}})
	assert not core.entry_matches("claude_code", "exa", entry(core.PYTHON, core.SKILL_PATH))
	assert core.entry_matches("opencode", "tavily", {"type": "local", "command": [core.PYTHON, "-I", core.SKILL_PATH, "run", "tavily", "--follow"]})
	# A relative script, an argv folded into `command`, or a path that cannot be resolved is never ok.
	assert not core.entry_matches("claude_code", "tavily", entry(core.PYTHON, "rotate.py"))
	assert not core.entry_matches("claude_code", "tavily", {"type": "stdio", "command": [core.PYTHON, "-I", core.SKILL_PATH, "run", "tavily", "--follow"], "args": "x"})
	assert not core.entry_matches("claude_code", "tavily", entry(core.PYTHON, core.SKILL_PATH + "\0"))
	with Box() as box:
		# `state` itself uses the same-file match: a `.` step in the script path reads ok.
		dotted = cc(box, "tavily")
		dotted["args"][1] = os.path.join(os.path.dirname(dotted["args"][1]), ".", "rotate.py")
		put_config(box, ".claude.json", json.dumps({"mcpServers": {"tavily": dotted}}))
		assert json.loads(box.run("state", "tavily").out)["apps"]["claude_code"]["tavily"] == "ok"


@check("state.apps-ok-missing-differs")
def _():
	with Box() as box:
		differs = cc(box, "exa")
		differs["args"] = ["-I", entry_script(box), "run", "exa"]
		put_config(box, ".claude.json", json.dumps({"mcpServers": {"tavily": cc(box, "tavily"), "exa": differs, "browse": {"type": "stdio", "command": "x"}}}))
		jsonc = '{\n  // servers\n  "mcp": {"servers": {\n    "tavily": ' + json.dumps(oc(box, "tavily")) + ',  /* trailing comma next */\n    "zenrows": ' + json.dumps({**oc(box, "zenrows"), "disabled": True}) + ",\n  }},\n}\n"
		put_config(box, ".config/opencode/opencode.jsonc", jsonc)
		apps = json.loads(box.run("state").out)["apps"]
		assert apps["claude_code"] == {"apify": "missing", "brightdata": "missing", "exa": "differs", "firecrawl": "missing", "tavily": "ok", "zenrows": "missing"}, apps
		assert apps["opencode"]["tavily"] == "ok" and apps["opencode"]["zenrows"] == "differs" and apps["opencode"]["exa"] == "missing"
		assert apps["unexpected"] == []
		assert json.loads(box.run("state", "tavily").out)["apps"]["claude_code"] == {"tavily": "ok"}
	with Box() as box:
		apps = json.loads(box.run("state").out)["apps"]
		assert set(apps["claude_code"].values()) == {"missing"} and set(apps["opencode"].values()) == {"missing"}


@check("state.apps-unexpected")
def _():
	with Box() as box:
		servers = {"tavily": {**cc(box, "tavily"), "env": {"TAVILY_API_KEY": "x"}}, "exa": {**cc(box, "exa"), "headersHelper": "node h.mjs"}, "apify": {**cc(box, "apify"), "type": "stdio", "args": ["--token", "${APIFY_TOKEN}"]}, "browse": {"type": "stdio", "command": "x", "env": {"A": "b"}}}
		put_config(box, ".claude.json", json.dumps({"mcpServers": servers}))
		put_config(box, ".config/opencode/opencode.jsonc", json.dumps({"mcp": {"servers": {"firecrawl": {**oc(box, "firecrawl"), "environment": {"FIRECRAWL_API_KEY": "{env:FIRECRAWL_API_KEY}"}}, "zenrows": oc(box, "zenrows")}}}))
		unexpected = json.loads(box.run("state").out)["apps"]["unexpected"]
		text = "\n".join(unexpected)
		for name in ("claude_code tavily", "claude_code exa", "claude_code apify", "opencode firecrawl"):
			assert name in text, (name, unexpected)
		assert "opencode zenrows" not in text and "browse" not in text and "headersHelper" in text and "{env:" in text and "${" in text


@check("state.brightdata-billing-read-visible")
def _():
	with Box() as box:
		key, keyline = keyed(box, "brightdata")
		box.reply("brightdata", key, 200, {"balance": 3}, source=0)
		box.reply("brightdata", key, 403, "forbidden", source=1)
		row = box.state("brightdata")["keys"][0]
		assert row["usage"]["spent"] is None and row["usage"]["remaining"] == [3, None] and row["usage"]["error"] == "trials/free_tier 403: key lacks permission", row
		assert row["mark"] is None and row["changed"] is None and row["live"]


# ---------------------------------------------------------------- safety


@check("safety.windows-non-exe-refused")
def _():
	with tempfile.TemporaryDirectory() as tmp:
		marker = Path(tmp) / "ran"
		for name in ("tool.cmd", "tool.bat"):
			script = Path(tmp) / name
			script.write_text(f'@echo off\r\necho x > "{marker}"\r\n', encoding="utf-8")
			try:
				core.spawn([str(script)], dict(os.environ), subprocess.DEVNULL)
			except OSError as exc:
				assert "only .exe" in str(exc), exc
			else:
				raise AssertionError(f"{name} was started")
		time.sleep(0.3)
		assert not marker.exists()
	try:
		core.spawn(["definitely-not-a-program-xyz"], dict(os.environ), subprocess.DEVNULL)
	except FileNotFoundError:
		pass
	else:
		raise AssertionError("a missing program was accepted")
	proc = core.spawn([sys.executable, "-I", "-c", "pass"], dict(os.environ), subprocess.DEVNULL)
	assert proc.wait() == 0


@check("safety.entry-line-resolved-at-run-time")
def _():
	text = (core.SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
	assert "<python> -I <key-rotation dir>/rotate.py run <vendor> --follow" in text, "the client entry line"
	assert core.PYTHON == sys.executable and Path(core.SKILL_PATH) == Path(core.__file__).resolve().parent.parent / "rotate.py"
	assert Path(core.SKILL_PATH).is_file()


from rotation import selfcheck_follow  # noqa: E402, F401 - registers the gate, negative, log and follow cases before the last case


@check("safety.no-fake-key-in-output", alone=True)
def _():
	def leaks(texts):
		return sorted({key for key in FAKE_KEYS for text in texts if key in text})

	planted = fake_key("planted")
	assert leaks([f"out {planted} out"]) == [planted], "the scan finds a planted key"
	with Box() as box:
		(_, ka, fa), _ = pair(box, "tavily")
		box.reply("tavily", ka, 200, tav(5, 1000))
		keyline = core.resolve("tavily")
		core.log_event("checked", "tavily", keyline, f'{{"isError": true, "text": "key {ka} refused"}}', "none")
		box.run("state", "tavily")
		box.run("next", "tavily")
		run_script(box, "tavily", "import sys; sys.stderr.write('failed'); sys.exit(1)")
		log = (box.home / ".rigor" / "follow.log").read_text(encoding="utf-8")
		assert "[masked]" in log and ka not in log and fa in log
	assert leaks(LOG) == [], "a fake key reached output or follow.log"


def attempt(name):
	"""Run one check: whether it passed, its output line, and what it added to what the last case scans."""
	try:
		dict(CHECKS)[name]()
		passed, line = True, f"PASS {name}"
	except (Exception, SystemExit) as exc:  # noqa: BLE001 - a case fails on any error or exit
		passed, line = False, f"FAIL {name}: {type(exc).__name__}: {exc}"
	logged = LOG[:]
	LOG.clear()
	return passed, line, logged, set(FAKE_KEYS)


def run(list_only, substr):
	chosen = [name for name, _ in CHECKS if substr in name]
	if list_only:
		print("\n".join(chosen))
		return 0
	failed = []

	def report(name, passed, line, logged, keys):
		LOG.extend(logged)
		FAKE_KEYS.update(keys)
		print(line, file=sys.stderr, flush=True)
		if not passed:
			failed.append(name)

	# Cases change the environment and `core`'s globals, so they run side by side in processes, never in threads.
	# The `alone` cases run here afterwards, in order: a limit on elapsed time can fail falsely beside busy workers, and
	# the last case scans what all the others handed back.
	pooled = [name for name in chosen if name not in ALONE]
	with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
		for name, result in zip(pooled, pool.map(attempt, pooled), strict=True):
			report(name, *result)
	for name in chosen:
		if name in ALONE:
			report(name, *attempt(name))
	print(json.dumps({"passed": len(chosen) - len(failed), "failed": failed}))
	return 1 if failed else 0
