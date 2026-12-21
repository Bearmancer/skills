"""Append-only ask state, `run/asks.jsonl` (ADR 0033, 0037); `rr asks` prints it.

The `*.ask.md` and `*.reply.md` files stay the agent's contract. The driver appends one snapshot row per
change of an ask and derives the state from them: an ask's state is its last row, and the first read of a
run that only has files backfills the rows from those files.
Row: ts, ask (file stem), step (stem minus digest; a newer ask of the same step supersedes the older digests),
key (step collapsed to `extract.<source>`; the ceiling counts distinct keys), digest, role, status
(asked | answered | superseded), batch, answered_by (the loading agent's `--model`; null on a backfilled
reply), asked_at (file mtime, an upper bound, on a backfilled ask), answered_at, backfill.
"""

import argparse
import json
import os
import re
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path

STORE = "asks.jsonl"
# Bytes before the read offset kept to tell an appended asks.jsonl from a rewritten one.
SEAL_BYTES = 64
ASKED, ANSWERED, SUPERSEDED = "asked", "answered", "superseded"
STATUSES = (ASKED, ANSWERED, SUPERSEDED)
GATHERING_STEPS = ("ingest.", "discover.", "extract.", "verify.", "aspects.", "fetch.")
FIELDS = ("ts", "ask", "step", "key", "digest", "role", "status", "batch", "answered_by", "asked_at", "answered_at", "seq", "backfill")
_DIGEST_TAIL = re.compile(r"-([0-9a-f]{10})$")
_LOCK = threading.RLock()
_WARNED = set()


def stamp(epoch=None):
	moment = datetime.fromtimestamp(epoch, UTC) if epoch is not None else datetime.now(UTC)
	return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def ask_name(path):
	return Path(path).name.removesuffix(".ask.md").removesuffix(".reply.md")


def step_name(path):
	return _DIGEST_TAIL.sub("", ask_name(path))


def ceiling_key(step):
	parts = step.split(".")
	return f"extract.{parts[1]}" if parts[0] == "extract" and len(parts) > 1 else step


def read_head(path):
	try:
		head = Path(path).read_text(encoding="utf-8").split("---", 1)[0]
	except OSError as err:
		print(f"warning: unreadable ask head {path}: {err}", file=sys.stderr)
		return None
	out = {"role": "default", "step": "", "fresh": False, "files": []}
	inside = False
	for line in head.splitlines():
		if line.startswith("attached files:"):
			inside = True
			continue
		if inside and line.startswith("- "):
			out["files"].append(line[2:].strip())
			continue
		inside = False
		if line.startswith("role:"):
			out["role"] = line.split(":", 1)[1].strip() or "default"
		elif line.startswith("step:"):
			out["step"] = line.split(":", 1)[1].strip()
		elif line.startswith("fresh subagent:"):
			out["fresh"] = "yes" in line
	return out


def _identity(st):
	"""Which file a stat result belongs to: a replaced asks.jsonl forces a full reload."""
	return (st.st_dev, st.st_ino)


def _mtime(path):
	try:
		return path.stat().st_mtime
	except OSError as err:
		print(f"warning: cannot stat {path}: {err}", file=sys.stderr)
		return None


class AskStore:
	def __init__(self, directory, model=None, write=True):
		self.dir = Path(directory)
		self.path = self.dir / STORE
		self.model = model
		self.write = write
		self._last = None
		self._n = 0
		# Incremental reads (ADR 0037): the byte offset and line count of asks.jsonl already applied,
		# the file's identity, and whether memory may differ from that file prefix.
		self._offset = 0
		self._lines = 0
		self._identity = None
		self._seal = b""
		self._dirty = True

	def _apply(self, row):
		self._n += 1
		self._last[row["ask"]] = row

	def _load(self):
		self._last, self._n, self._offset, self._lines, self._seal, self._dirty = {}, 0, 0, 0, b"", False
		self._read_new()

	def _parse(self, line, number):
		"""One row of asks.jsonl, or None with a warning (once per row number) when it is not an ask row."""
		try:
			row = json.loads(line)
			if not isinstance(row, dict) or not set(FIELDS) <= row.keys() or row["status"] not in STATUSES or not isinstance(row["seq"], int):
				raise ValueError("not an ask row")
		except ValueError as err:
			if (str(self.path), number) not in _WARNED:
				_WARNED.add((str(self.path), number))
				print(f"warning: skipped unreadable row {number} of {self.path}: {err}", file=sys.stderr)
			return None
		return row

	def _read_new(self):
		"""Apply the rows appended to asks.jsonl since the last read.

		Whole lines move the offset. The bytes just before the offset must still be the ones read last time,
		else the file was rewritten and is read from the start. A last line with no newline is read as the old
		full read did, but leaves the offset before it and marks memory dirty, so the next read starts afresh.
		"""
		try:
			with self.path.open("rb") as fh:
				self._identity = _identity(os.fstat(fh.fileno()))
				fh.seek(self._offset - len(self._seal))
				data = fh.read()
		except FileNotFoundError:
			return
		if not data.startswith(self._seal):
			self._last, self._n, self._offset, self._lines, self._seal = {}, 0, 0, 0, b""
			self._read_new()
			return
		data = data[len(self._seal) :]
		end = data.rfind(b"\n") + 1
		for line in data[:end].decode("utf-8").splitlines():
			self._lines += 1
			if line.strip() and (row := self._parse(line, self._lines)) is not None:
				self._apply(row)
		self._advance(data[:end])
		if data[end:].strip():
			self._dirty = True
			for i, line in enumerate(data[end:].decode("utf-8").splitlines(), self._lines + 1):
				if line.strip() and (row := self._parse(line, i)) is not None:
					self._apply(row)

	def _advance(self, consumed):
		self._offset += len(consumed)
		self._seal = (self._seal + consumed)[-SEAL_BYTES:]

	def _refresh(self):
		"""Bring memory up to the file: a full reload when memory may differ from it, else the new rows only."""
		try:
			st = self.path.stat()
			size, same = st.st_size, _identity(st) == self._identity
		except FileNotFoundError:
			size, same = 0, self._identity is None
		if self._last is None or self._dirty or size < self._offset or not same:
			self._load()
		else:
			self._read_new()

	def _ensure(self):
		if self._last is None:
			self._load()

	def _record(self, rows):
		if self.write:
			self.dir.mkdir(parents=True, exist_ok=True)
			text = "".join(json.dumps(r, ensure_ascii=True, sort_keys=True) + "\n" for r in rows)
			with self.path.open("ab+") as fh:
				size = fh.seek(0, 2)
				torn = False
				if size:
					fh.seek(size - 1)
					torn = fh.read(1) != b"\n"
				payload = (("\n" if torn else "") + text).encode("utf-8")
				fh.write(payload)
				fh.flush()
				alone = fh.tell() == size + len(payload)
				written = _identity(os.fstat(fh.fileno()))
			# Memory stays a prefix of the file only when nothing else appended since the last read, or during this write.
			if alone and size == self._offset and written == (self._identity or written):
				self._identity = written
				self._advance(payload)
				self._lines += len(rows)
			else:
				self._dirty = True
		else:
			self._dirty = True
		for row in rows:
			self._apply(row)

	def _fresh(self, name, role, asked_at, backfill):
		digest = _DIGEST_TAIL.search(name)
		step = step_name(name)
		return {
			"ts": stamp(),
			"ask": name,
			"step": step,
			"key": ceiling_key(step),
			"digest": digest.group(1) if digest else None,
			"role": role,
			"status": ASKED,
			"batch": None,
			"answered_by": None,
			"asked_at": asked_at,
			"answered_at": None,
			"seq": self._n,
			"backfill": backfill,
		}

	def asked(self, name, role, bump=True):
		with _LOCK:
			self._ensure()
			rec = self._last.get(name)
			if rec is not None and not bump:
				return
			if rec is not None and rec["status"] == ASKED and all(other["seq"] <= rec["seq"] for other in self._last.values() if other["step"] == rec["step"] and (self.dir / f"{other['ask']}.ask.md").exists()):
				return
			if rec is None:
				self._record([self._fresh(name, role, stamp(), False)])
				return
			self._record([{**rec, "ts": stamp(), "role": role, "status": ASKED, "asked_at": stamp(), "answered_at": None, "answered_by": None, "batch": None, "seq": self._n, "backfill": False}])

	def answered(self, name, reply):
		with _LOCK:
			self._ensure()
			rec = self._last.get(name)
			if rec is None:
				self.sync()
				return
			if rec["answered_at"] is not None:
				return
			self._record([{**rec, "ts": stamp(), "status": SUPERSEDED if rec["status"] == SUPERSEDED else ANSWERED, "answered_at": stamp(_mtime(Path(reply))), "answered_by": self.model}])

	def batched(self, assignment):
		with _LOCK:
			self._ensure()
			rows = [{**rec, "ts": stamp(), "batch": batch} for name, batch in assignment.items() if (rec := self._last.get(name)) is not None and rec["batch"] != batch]
			if rows:
				self._record(rows)

	def _scan(self):
		"""The ask files as (mtime, name) in (mtime, file name) order, and the names that have a reply: one listing."""
		asks, replies = [], set()
		try:
			entries = list(os.scandir(self.dir))
		except OSError:
			return asks, replies
		for entry in entries:
			name = os.path.normcase(entry.name)
			if name.endswith(".ask.md"):
				try:
					# On Windows a DirEntry's stat is the listing's; a fresh stat matches Path.stat.
					st = os.stat(entry.path) if os.name == "nt" else entry.stat()
				except OSError as err:
					print(f"warning: cannot stat {entry.path}: {err}", file=sys.stderr)
					continue
				asks.append((st.st_mtime, entry.name))
			elif name.endswith(".reply.md") and (not entry.is_symlink() or os.path.exists(entry.path)):
				replies.add(name[: -len(".reply.md")])
		asks.sort()
		return [(m, n[: -len(".ask.md")]) for m, n in asks], replies

	def sync(self):
		with _LOCK:
			self._refresh()
			files, replies = self._scan()
			for mtime, name in files:
				rec = self._last.get(name)
				backfilled = rec is None
				if backfilled:
					head = read_head(self.dir / f"{name}.ask.md")
					self._record([self._fresh(name, head["role"] if head else "default", stamp(mtime), True)])
					rec = self._last[name]
				if os.path.normcase(name) in replies and rec["answered_at"] is None:
					self._record([{**rec, "ts": stamp(), "status": ANSWERED, "answered_at": stamp(_mtime(self.dir / f"{name}.reply.md")), "answered_by": None if backfilled else self.model}])
				elif os.path.normcase(name) not in replies and rec["answered_at"] is not None:
					self._record([{**rec, "ts": stamp(), "status": ASKED, "answered_at": None, "answered_by": None, "batch": None}])
			names = [name for _m, name in files]
			current = {}
			for name in names:
				step = self._last[name]["step"]
				if step not in current or self._last[name]["seq"] > self._last[current[step]]["seq"]:
					current[step] = name
			for name in names:
				rec = self._last[name]
				if name != current[rec["step"]]:
					want = SUPERSEDED
				else:
					want = ANSWERED if rec["answered_at"] is not None else ASKED
				if rec["status"] != want:
					self._record([{**rec, "ts": stamp(), "status": want}])
			return {name: dict(self._last[name]) for name in names}


def gathering_steps(view):
	return {rec["key"] for rec in view.values() if rec["key"].startswith(GATHERING_STEPS)}


def pending(view, gathering=False):
	return sorted(name for name, rec in view.items() if rec["status"] == ASKED and (not gathering or rec["key"].startswith(GATHERING_STEPS)))


def counts(view):
	out = dict.fromkeys(STATUSES, 0)
	for rec in view.values():
		out[rec["status"]] += 1
	return out


def by_role(view):
	keys = {}
	for rec in view.values():
		keys.setdefault(rec["role"], set()).add(rec["key"])
	return {role: len(found) for role, found in keys.items()}


def main(argv=None):
	ap = argparse.ArgumentParser(prog="rr asks", description="Status of a run's asks: answered, pending (asked) and superseded, with timing and batch. Read-only.")
	where = ap.add_mutually_exclusive_group(required=True)
	where.add_argument("--topic", help="topic slug of the run")
	where.add_argument("--dir", type=Path, help="a run directory (holds the ask files)")
	ap.add_argument("--state-root", type=Path, default=None, help="where a topic's state lives (default: ~/.rigor)")
	ap.add_argument("--status", choices=STATUSES, help="list only asks in this status")
	args = ap.parse_args(argv)
	if args.topic:
		from . import workspace

		directory = workspace.Layout(args.state_root, args.topic).run
	else:
		directory = args.dir
	if not directory.is_dir():
		print(f"error: no run directory at {directory}", file=sys.stderr)
		return 1
	view = AskStore(directory, write=False).sync()
	total = counts(view)
	print("asks: " + " · ".join(f"{s} {total[s]}" for s in (ANSWERED, ASKED, SUPERSEDED)) + f" · keys {len({r['key'] for r in view.values()})}")
	print("by role: " + (", ".join(f"{r} {n}" for r, n in sorted(by_role(view).items())) or "none"))
	rows = [r for r in view.values() if not args.status or r["status"] == args.status]
	for r in sorted(rows, key=lambda r: (r["asked_at"], r["ask"])):
		print("\t".join([r["status"], r["role"], r["ask"], r["asked_at"], r["answered_at"] or "-", r["batch"] or "-", r["answered_by"] or "-"]))
	print(f"listed {len(rows)} ask(s)")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
