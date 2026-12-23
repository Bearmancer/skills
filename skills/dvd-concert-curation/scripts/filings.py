"""Audit the concert library against the spoken-word library and every tags.json. Reads only.

uv run filings.py [<library> <spoken>]

Without arguments the two roots are DVD_LIBRARY and DVD_SPOKEN. Each finding is one of:

- a talk, interview, documentary or rehearsal of its own inside the concert library
- the same programme in both libraries (equal running time and streams)
- a folder with media and no tags.json in it or in its parent
- a tags.json title whose file sits in either library under another name, with no nonMusic... flag that names it
- a tags.json title whose file is nowhere, with no lossAccepted flag that names it
- a lossAccepted flag whose file exists
- a media file that ffprobe can't read

Source names (`title NN`, `_tNN`, `VTS_NN_N`), names with `(title rip)` and a title named after the folder's `disc` field
are inputs, not works, and are skipped. So are _rips, .incomplete and Scans.
Exit 0 = clean, 1 = findings, 2 = a root is missing.
"""

import json
import os
import re
import sys
from pathlib import Path

import mkv as M
from names import plain

MEDIA = (".mkv", ".mp4", ".m4v", ".m2ts", ".ts")
NON = {"talk", "documentary", "interview", "rehearsal"}
SPOKEN_RX = re.compile(
	r"(?i)\b(interview|rehearsal|discussion|conversation|documentary|film|portrait|"
	r"talk|commentary|master ?class|behind the scenes|making of|dirigentenleven|mein traum)\b"
)
SOURCE_RX = re.compile(r"(?i)^(title[ _]\d+|[a-z]\d+_t\d+|.*_t\d{1,3}|vts_\d+_\d+)\.mkv$")
SKIP = {"_rips", ".incomplete", "$RECYCLE.BIN", "Scans"}


def probe(path):
	try:
		j = json.loads(M.read(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-print_format", "json", path]))
		return float(j["format"]["duration"]), tuple(sorted(f"{s['codec_type']}:{s['codec_name']}" for s in j["streams"]))
	except Exception:
		return None


def read_tags(folder):
	for f in (folder / "tags.json", folder.parent / "tags.json"):
		if f.is_file():
			return json.loads(f.read_text(encoding="utf-8-sig")), f
	return None, None


def titles_of(tags):
	if not tags:
		return []
	if isinstance(tags, list):
		return [{"title_file": t.get("title") or t.get("title_file"), "chapters": [t]} for t in tags if isinstance(t, dict)]
	return tags.get("titles") or []


def nonmusic(title):
	chapters = [c for c in title.get("chapters") or [] if isinstance(c, dict)]
	kinds = {str(c.get("kind") or "").lower() for c in chapters}
	if kinds:
		secs = {k: sum(float(c.get("seconds") or c.get("duration_seconds") or 0) for c in chapters if str(c.get("kind") or "").lower() == k) for k in kinds}
		return max(secs, key=secs.get) in NON
	return bool(SPOKEN_RX.search(str(title.get("programme") or "")))


def media(root):
	return [p for p in sorted(root.rglob("*")) if p.suffix.lower() in MEDIA and p.is_file() and not SKIP & set(p.parts)]


def toks(stem):
	return {t for t in re.split(r"[^0-9a-zà-ÿ]+", plain(stem).lower()) if len(t) > 1}


def lost_of(tags):
	"""title_file names an owner accepted as lost: flags `{key: lossAccepted, detail: "<title_file>; <who and when>"}`."""
	flags = tags.get("flags") or [] if isinstance(tags, dict) else []
	return {str(x.get("detail", "")).split(";", 1)[0].strip() for x in flags if isinstance(x, dict) and x.get("key") == "lossAccepted"}


def audit(library, spoken, probe=probe):
	filed, dupes, unrecorded, renamed, missing, stale, unread = [], [], [], [], [], [], []
	lib, spo = media(library), media(spoken)
	keep = {}
	for p in spo:
		sig = probe(p)
		if sig:
			keep[sig] = p
		else:
			unread.append(p)
	seen = set()
	for p in lib:
		sig = probe(p)
		if not sig:
			unread.append(p)
		if sig and sig in keep and keep[sig] not in seen:
			seen.add(keep[sig])
			dupes.append((p, keep[sig]))
		tags, tagfile = read_tags(p.parent)
		title = next((t for t in titles_of(tags) if str(t.get("title_file") or "").lower() == p.name.lower()), None)
		if title is not None and nonmusic(title):
			filed.append((p, "recorded " + ",".join(sorted({str(c.get("kind")) for c in title.get("chapters") or []}))))
		elif title is None and SPOKEN_RX.search(p.name):
			filed.append((p, "spoken-word name, no tags record"))
		elif tagfile is None:
			unrecorded.append(p)
	stems = [(s, toks(s.stem)) for s in lib + spo if toks(s.stem)]
	records = [p for p in sorted(library.rglob("tags.json")) + sorted(spoken.rglob("tags.json")) if not SKIP & set(p.parts)]
	# The works of one disc share performers and year. A file that is a title by its own name is no other title under a new one.
	own = {frozenset(toks(Path(str(t.get("title_file") or "")).stem)) for p in records for t in titles_of(read_tags(p.parent)[0])}
	free = [(f, s) for f, s in stems if frozenset(s) not in own]
	for p in records:
		tags, _ = read_tags(p.parent)
		disc = str(tags.get("disc") or "") if isinstance(tags, dict) else ""
		moved = [seg for x in (tags.get("flags") or []) if isinstance(x, dict) and str(x.get("key", "")).startswith("nonMusic") for seg in re.split(r"[\\/]", str(x.get("detail", "")))] if isinstance(tags, dict) else []
		lost = lost_of(tags)
		for t in titles_of(tags):
			name = str(t.get("title_file") or "")
			stem = Path(name).stem
			if not name.lower().endswith(MEDIA) or "(title rip)" in name.lower() or SOURCE_RX.match(name) or (stem and stem in disc):
				continue
			key = toks(stem)
			if not key:
				continue
			exact = next((f for f, s in stems if s == key), None)
			if exact:
				if name in lost:
					stale.append((p, name))
				continue
			if name in lost:
				continue
			best, score, extra = None, 0.0, 0
			for f, s in free:
				r = len(key & s) / len(key)
				if (r, -len(s - key)) > (score, -extra):
					best, score, extra = f, r, len(s - key)
			if best and score >= 0.6 and any(seg.startswith(Path(best).name) for seg in moved):
				continue
			(renamed if score >= 0.6 and best else missing).append((p, name, f"{best} [{score:.2f}]" if best else ""))
	return filed, dupes, sorted(set(unrecorded)), renamed, missing, stale, unread


def main(argv, probe=probe):
	roots = argv or [os.environ.get("DVD_LIBRARY"), os.environ.get("DVD_SPOKEN")]
	if len(roots) != 2 or not all(roots):
		print("set DVD_LIBRARY and DVD_SPOKEN, or pass both folders")
		return 2
	library, spoken = Path(roots[0]), Path(roots[1])
	if not library.is_dir() or not spoken.is_dir():
		print(f"missing root: {library if not library.is_dir() else spoken}")
		return 2
	filed, dupes, unrecorded, renamed, missing, stale, unread = audit(library, spoken, probe)
	for label, items in (
		("non-music filed in library", [(a, b) for a, b in filed]),
		("filed in both libraries", [(a, f"keeper {b}") for a, b in dupes]),
		("folder with media and no tags.json", [(p, "") for p in unrecorded]),
		("tags.json title filed under another name (add a nonMusicRelocated flag)", [(p, f"{n} -> {hint}") for p, n, hint in renamed]),
		("tags.json title with no file anywhere (add a lossAccepted flag once the owner accepts the loss)", [(p, n) for p, n, _ in missing]),
		("lossAccepted flag on a title whose file exists (remove the flag)", stale),
		("media file that ffprobe can't read", [(p, "") for p in unread]),
	):
		print(f"\n{label}: {len(items)}")
		for a, b in items:
			print(f"  {a}" + (f"  {b}" if b else ""))
	n = len(filed) + len(dupes) + len(unrecorded) + len(renamed) + len(missing) + len(stale) + len(unread)
	print(f"\n{n} finding(s)")
	return int(bool(n))


if __name__ == "__main__":
	sys.stdout.reconfigure(encoding="utf-8")
	sys.exit(main(sys.argv[1:]))
