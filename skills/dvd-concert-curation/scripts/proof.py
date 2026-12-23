"""What stands between a source and its deletion: one writer, checked copies, and a proof in the run log.

The proof names every file that stays and every file that goes. The deletions work through that list and nothing else, so a
run that was stopped goes on from it, and a file that is new or changed since the proof stops it.
"""

import contextlib
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import time
from pathlib import Path

PART = "~copying.part"
STAGING = Path(os.environ.get("DVD_STAGING") or Path(tempfile.gettempdir()) / "dvd-staging")
OPEN_QUESTION = re.compile(r"\?|\b(pending|tbd|todo)\b", re.I)
REASON = "a text that says what it is and who accepted it, without a question in it (?, pending, tbd, todo)"


def parse(raw):
	"""A manifest or plan. A field that stands twice, or a number that is none, is a slip and not a choice."""

	def once(pairs):
		names = [k for k, _ in pairs]
		if twice := {k for k in names if names.count(k) > 1}:
			raise SystemExit(f"nothing changed: {', '.join(sorted(twice))} stands twice in one object")
		return dict(pairs)

	def refuse(word):
		raise SystemExit(f"nothing changed: {word} is no number")

	return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=once, parse_constant=refuse)


def settled(value):
	"""Whether a text says why something is given up, and is no note that somebody still has to say so."""
	return isinstance(value, str) and bool(value.strip()) and not OPEN_QUESTION.search(value)


def same_file(a, b):
	"""Whether two paths lead to one file or folder. A cloud drive may give every file the number 0, which proves nothing."""
	if a.resolve() == b.resolve():
		return True
	return a.exists() and b.exists() and a.stat().st_ino != 0 and a.samefile(b)


def sha256(path):
	with Path(path).open("rb") as f:
		return hashlib.file_digest(f, "sha256").hexdigest()


@contextlib.contextmanager
def one_writer(folder):
	"""The system frees the lock when the process ends, however it ends. It lives on the local disk, because a cloud drive may not lock."""
	d = Path(tempfile.gettempdir()) / "dvd-curation-locks"
	d.mkdir(parents=True, exist_ok=True)
	key = hashlib.sha1(str(folder).lower().encode("utf-8")).hexdigest()
	with (d / f"{key}.lock").open("a+b") as f:
		f.seek(0)
		try:
			if sys.platform == "win32":
				import msvcrt

				msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
			else:
				import fcntl

				fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
		except OSError:
			raise SystemExit(f"another run is writing in {folder}; nothing changed") from None
		yield


@contextlib.contextmanager
def lock(folders):
	with contextlib.ExitStack() as held:
		for f in sorted({Path(f).resolve() for f in folders if f}):
			held.enter_context(one_writer(f))
		yield


def emit(log, row):
	"""Add one JSON object as a line. A power cut can leave the line before unfinished; it stays by itself."""
	row = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **row}
	with log.open("a+b") as f:
		f.seek(0, os.SEEK_END)
		if f.tell():
			f.seek(-1, os.SEEK_END)
			if f.read(1) != b"\n":
				f.write(b"\n")
		f.write((json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8"))
		f.flush()
		os.fsync(f.fileno())


def rows(log):
	found = []
	for line in log.read_text(encoding="utf-8", errors="replace").splitlines() if log.is_file() else []:
		with contextlib.suppress(ValueError):
			found.append(json.loads(line))
	return [r for r in found if isinstance(r, dict)]


def settle(log, subject, found, reason, key=None):
	"""What a run found, as a list of one line, or an empty list when the user has accepted it. A reason that was written before
	any run had found this is about something else, so the first run that finds it stops and shows it. `key` is what has to be the
	same in both runs, when that is not `found`."""
	key = json.loads(json.dumps(key or found))
	before = any(r.get("rowType") == "found" and r.get("subject") == subject and r.get("key") == key for r in rows(log))
	if before and reason:
		emit(log, {"rowType": "accepted", "subject": subject, "found": found, "why": reason})
		print(f"    ACCEPTED: {subject} {found}: {reason}")
		return []
	if not before:
		emit(log, {"rowType": "found", "subject": subject, "found": found, "key": key})
	return [f"{subject} {found}" + ("; the reason was given before a run had found this: show it to the user, then run again" if reason else "")]


def seen(path):
	st = Path(path).stat()
	return [st.st_size, int(st.st_mtime)]


def listing(path):
	"""Each file at or below path, with its size and time."""
	path = Path(path)
	if path.is_symlink() or path.is_junction():
		raise SystemExit(f"{path} is a link to another place; nothing deleted")
	files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
	return {p.relative_to(path).as_posix(): seen(p) for p in files}


def unchanged(now, was):
	return was is not None and now[0] == was[0] and abs(now[1] - was[1]) <= 2


def still_as_read(listings):
	"""Stop when a file is not what a check read. `listings` has the listing of each from before that."""
	if bad := [str(p) for p, was in listings.items() if not p.is_file() or not unchanged(seen(p), was["."])]:
		raise SystemExit("changed since it was checked: " + ", ".join(bad) + "; nothing deleted, every source kept")


def publish(pairs, log):
	"""Copy each file to its new path and compare the two by SHA-256. Never writes over a file; an identical one counts. Returns the files that stay."""
	kept = []
	for src, out in pairs:
		if same_file(src, out):
			raise SystemExit(f"{src} would be published onto itself; nothing deleted")
		want, state = sha256(src), "already there"
		if not out.exists():
			out.parent.mkdir(parents=True, exist_ok=True)
			if shutil.disk_usage(out.parent).free < src.stat().st_size:
				raise SystemExit(f"no room for {src.name} in {out.parent}; every source kept")
			part = out.parent / PART
			with src.open("rb") as a, part.open("wb") as b:
				shutil.copyfileobj(a, b, 1 << 22)
				b.flush()
				os.fsync(b.fileno())
			if sha256(part) != want:
				raise SystemExit(f"the copy of {src.name} in {out.parent} differs from the original; every source kept")
			part.rename(out)
			state = "copied"
		elif sha256(out) != want:
			raise SystemExit(f"{out} exists with other content; nothing written over it, every source kept")
		emit(log, {"rowType": "published", "file": str(src), "to": str(out), "sha256": want, "state": state})
		print(f"    published ({state}): {out}")
		kept.append({"path": str(out), "size": out.stat().st_size, "sha256": want})
	return kept


def in_place(path):
	size, at = seen(path)
	return {"path": str(path), "size": size, "time": at}


def prove(log, key, kept, goes, empty=()):
	"""Write the proof. `goes` holds (what it is, its path, its listing from before it was read); `empty` the folders to remove when nothing is left in them."""
	row = {"rowType": "proven", "key": key, "kept": kept, "goes": [{"what": what, "path": str(p), "files": files} for what, p, files in goes], "empty": [str(p) for p in empty]}
	emit(log, row)
	return row


def state(log, key):
	"""("new", None), ("proven", its row) or ("done", its row) for the manifest with this key."""
	row, finished = None, False
	for r in rows(log):
		if r.get("key") == key and r.get("rowType") == "proven":
			row, finished = r, False
		elif r.get("key") == key and r.get("rowType") == "finished":
			finished = True
	if row is None:
		return "new", None
	if finished:
		# Something new may have come under the old names. The old proof says nothing about it.
		return ("new", None) if any(Path(g["path"]).exists() for g in row["goes"]) else ("done", row)
	return "proven", row


def writable(function, path, _):
	os.chmod(path, stat.S_IWRITE)
	function(path)


def finish(log, row, fresh=False):
	"""Delete what the proof lists. `fresh` skips the second reading of copies that this very run has just compared."""
	stop = "; nothing deleted now, every source that is left stays"
	kept = [Path(k["path"]) for k in row["kept"]]
	for k, p in zip(row["kept"], kept):
		if not p.is_file() or not unchanged(seen(p), [k["size"], k.get("time", seen(p)[1])]) or (not fresh and "sha256" in k and sha256(p) != k["sha256"]):
			raise SystemExit(f"proven, but missing or changed since: {p}{stop}")
	for g in row["goes"]:
		p = Path(g["path"])
		if not p.exists():
			continue
		if bad := [f for f, now in listing(p).items() if not unchanged(now, g["files"].get(f))]:
			raise SystemExit(f"new or changed since the proof: {p / bad[0]}{stop}")
		if any(same_file(k, p) or p.resolve() in k.resolve().parents for k in kept):
			raise SystemExit(f"{p} is, or holds, a file that stays{stop}")
	for g in row["goes"]:
		p = Path(g["path"])
		if not p.exists():
			continue
		try:
			if p.is_dir():
				shutil.rmtree(p, onexc=writable)
			else:
				os.chmod(p, stat.S_IWRITE)
				p.unlink()
		except OSError as e:
			raise SystemExit(f"could not delete {p}: {e}. Start the same command again once it is free") from e
		size = sum(s for s, _ in g["files"].values())
		emit(log, {"rowType": "deleted", "what": g["what"], "path": str(p), "bytes": size})
		print(f"    deleted, {g['what']}: {p} ({size:,} B)")
	for d in map(Path, row["empty"]):
		if d.is_dir() and (left := sorted(p.name for p in d.iterdir())):
			print(f"    left in {d}: " + ", ".join(left))
		elif d.is_dir():
			d.rmdir()
	emit(log, {"rowType": "finished", "key": row["key"]})
	print("FOLDER PASS")
	return 0
