"""Cut whole-title or whole-disc MKVs into one checked MKV per work, publish the works and the bonuses, then delete the source.

uv run firstcurate.py <manifest.json>

The manifest's fields are in ../references/cut.md. A run checks the manifest, reads and decodes each source, cuts each work
and compares it with its source packet by packet, proves that every packet of the source is in a work and that every title
of the original disc is accounted for, publishes, and only then deletes. A run that was stopped goes on where it stopped: a
work that is already there is checked again, never overwritten. The run log is <manifest>-runlog.jsonl beside the manifest,
one JSON object a line. Exit 0 = the last line is FOLDER PASS, 1 = stopped, with the reason printed.
"""

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import disc as D
import mkv as M
import names as N
import proof as P

FIELDS = {"folder", "outputs", "publishTo", "bonuses", "clips", "discSource", "discTitles", "losses", "acceptedFaults", "preVerifiedNote"}
OLD_FIELDS = {"moves": "use bonuses", "vacuum": "use clips", "deleteAfterVerify": "use clips, each with its seconds and why", "folderRename": "rename the folder by itself"}
PART = "~unfinished.mkv"
MINUTE = 60


def short(sec):
	"""How much of a title may be missing. A disc states its lengths to the picture."""
	return 2 + 0.002 * sec


def is_number(value):
	return isinstance(value, (int, float)) and not isinstance(value, bool)


class Job:
	"""A manifest, with its names as paths."""

	def __init__(self, m):
		self.m, self.folder = m, Path(m.get("folder") or "?")
		self.library = Path(m["publishTo"]) if m.get("publishTo") else None
		self.disc = Path(m["discSource"]) if m.get("discSource") else None
		self.outputs, self.bonuses = m.get("outputs") or [], m.get("bonuses") or []
		self.clips, self.titles = m.get("clips") or [], m.get("discTitles") or []
		self.losses, self.accepted = m.get("losses") or [], m.get("acceptedFaults") or {}
		self.read, self.table = {}, {}
		self.sources = list(dict.fromkeys(o.get("source") for o in self.outputs))

	def target(self, item):
		return Path(item["to"]) if item.get("to") else self.library

	def targets(self):
		return list(dict.fromkeys(t for x in (*self.outputs, *self.bonuses) if (t := self.target(x))))


def span(o, marks):
	"""Start and end of a work in its source. The end is the next chapter's start, or None at the end of the source."""
	first, last = o["chapters"][0], o["chapters"][-1]
	return 0.0 if first == 1 else marks[first - 1][0], marks[last][0] if last < len(marks) else None


def name_errors(job):
	"""Names that could reach a file outside the folder, or mean two things at once."""
	every = [*(o.get("name") for o in job.outputs), *job.sources, *(c.get("file") for c in job.clips), *(b.get(k) for b in job.bonuses for k in ("file", "name")), *(x.get("source") for x in job.losses)]
	bad = [f"not a plain file name: {n!r}" for n in dict.fromkeys(every) if not N.bare(n)]
	if bad:
		return bad
	works, sources, clips, bonus = ({n.casefold() for n in x} for x in ((o["name"] for o in job.outputs), job.sources, (c["file"] for c in job.clips), (b["file"] for b in job.bonuses)))
	new = [(str(job.target(x) or job.folder).casefold(), x["name"].casefold()) for x in (*job.outputs, *job.bonuses)]
	bad += [f"two files would be {n} in {d}" for d, n in sorted({x for x in new if new.count(x) > 1})]
	bad += [f"{n} is a source and a work at once: rename the source first" for n in sorted(works & sources)]
	bad += [f"{n} is a bonus and a work or source at once" for n in sorted(bonus & (works | sources))]
	return bad + [f"{n} is a clip that goes and has another part in this manifest" for n in sorted(clips & (works | sources | bonus))]


def output_errors(job, o):
	bad, ch, names = [], o.get("chapters") or [], o.get("chapterNames") or []
	if o.get("title", o["name"].removesuffix(".mkv")) != o["name"].removesuffix(".mkv"):
		bad.append("title and name differ")
	bad += N.violations(o["name"], names, [job.folder, *([job.target(o)] if job.target(o) else [])])
	if len(names) != len(ch):
		bad.append(f"{len(ch)} chapters but {len(names)} chapter names")
	if not ch or ch[0] < 1 or ch != list(range(ch[0], ch[0] + len(ch))):
		return [*bad, f"chapters must count up from 1 without a hole, got {ch}"]
	src = job.folder / o["source"]
	if not src.is_file():
		return [*bad, f"source missing: {o['source']} (a run that stopped while it deleted goes on with the same manifest, unchanged)"]
	marks = M.chapters(src)
	if ch[-1] > len(marks):
		return [*bad, f"{o['source']} has {len(marks)} chapters, not {ch[-1]}"]
	start, end = span(o, marks)
	if not (job.folder / o["name"]).exists() and (end or M.seconds(src)) - start < MINUTE:
		bad.append("under a minute: make it a chapter of the work beside it")
	return bad


def title_errors(job, log):
	"""What is wrong with the list of the disc's titles, before any file is read. The list is compared with the disc's own table."""
	if why := D.refusal(job.disc, [job.folder, *job.targets()]):
		return [f"discSource {job.disc} refused: {why}"]
	reason, left, bad = job.accepted.get(job.disc.name), {}, []
	try:
		table, left, unused = D.titles(job.disc)
		job.table = {t["title"]: t for t in table}
		if unused:
			bad += P.settle(log, job.disc.name, f"holds what is in no title: {', '.join(unused)}: look at it", reason)
	except (OSError, ValueError, LookupError) as e:
		if bad := P.settle(log, job.disc.name, f"has a title table that can't be read ({e}): show the user your own list", reason):
			return bad
	clips, used, rows = {c["file"].casefold() for c in job.clips}, {}, set()
	parts = [p.resolve() for p in D.parts(job.disc)]
	for t in job.titles:
		n, stated = t.get("title"), job.table.get(t.get("title"))
		if n in rows or not isinstance(n, int) or not is_number(t.get("seconds")):
			bad.append(f"disc title {n}: each needs its own number and its seconds")
			continue
		rows.add(n)
		if bool(t.get("files")) == ("loss" in t) or any(k in t and not P.settled(t[k]) for k in ("loss", "short")):
			bad.append(f"disc title {n}: needs files, or a loss: {P.REASON}")
		if job.table and not stated:
			bad.append(f"disc title {n} {left.get(n, 'is not on the disc')}: leave it out")
		elif stated and abs(stated["seconds"] - t["seconds"]) > short(stated["seconds"]):
			bad.append(f"disc title {n} lasts {stated['seconds']} s, not {t['seconds']}")
		for f in t.get("files") or []:
			path = Path(f)
			if not N.bare(f) and (not path.is_absolute() or job.folder.resolve() in path.resolve().parents or any(p in path.resolve().parents for p in parts)):
				bad.append(f"disc title {n}: {f} must be a name in the folder, or the full path of a file that is neither there nor on the disc")
			key = (f if N.bare(f) else str(path.resolve())).casefold()
			if key in used:
				bad.append(f"{f} stands for disc titles {used[key]} and {n}")
			if key in clips:
				bad.append(f"disc title {n} is only in {f}, a clip that goes: a title that goes is a loss")
			used[key] = n
	bad += [f"{s} belongs to no title of the disc" for s in job.sources if s.casefold() not in used]
	bad += [f"disc title {n} ({M.clock(t['seconds'])}) is not in discTitles" for n, t in job.table.items() if n not in rows]
	return bad if rows else [*bad, "discSource needs discTitles: every title of the disc"]


def loss_errors(job, x):
	"""A slip in a time could give up a movement, so a chapter that starts inside a loss has to be named."""
	if x["source"] not in job.sources or not P.settled(x.get("why")) or not all(is_number(x.get(k)) for k in ("from", "to")):
		return [f"losses: {x} needs source, from, to and why: {P.REASON}"]
	marks = M.chapters(job.folder / x["source"]) if (job.folder / x["source"]).is_file() else []
	inside = [i for i, (t, _) in enumerate(marks, 1) if x["from"] - 1 < t < x["to"] - 1]
	return [] if inside == (x.get("chapters") or []) else [f"losses: {x['source']} {x['from']} to {x['to']} s takes chapters {inside}: name them in chapters"]


def errors(job, log):
	"""Everything that can be known to be wrong before the first long read."""
	bad = [f"unknown field {k}" + (f": {OLD_FIELDS[k]}" if k in OLD_FIELDS else "") for k in job.m if k not in FIELDS]
	if not job.folder.is_absolute() or not job.folder.is_dir():
		return [*bad, f"no such folder, or not its full path: {job.folder}"]
	if bad := bad + name_errors(job):
		return bad
	if not job.outputs and not P.settled(job.m.get("preVerifiedNote")):
		bad.append(f"no outputs: preVerifiedNote has to say who checked what stays: {P.REASON}")
	for t in job.targets():
		if not t.is_absolute() or P.same_file(t, job.folder):
			bad.append(f"{t} is the folder itself, or no full path: leave publishTo out when the works stay where they are")
	if P.STAGING.resolve() in job.folder.resolve().parents and not all(job.target(o) for o in job.outputs):
		bad.append("no publishTo: the works would stay in staging")
	bad += [f"{o['name']}: {why}" for o in job.outputs for why in output_errors(job, o)]
	for b in job.bonuses:
		bad += [f"bonus {b['name']}: {why}" for why in N.violations(b["name"], [], [job.target(b)] if job.target(b) else [])]
		if not b.get("to"):
			bad.append(f"bonus {b['file']}: needs to, the folder where it goes")
	bad += [f"missing: {x['file']}" for x in (*job.clips, *job.bonuses) if not (job.folder / x["file"]).is_file()]
	for c in job.clips:
		if not is_number(c.get("seconds")) or not P.settled(c.get("why")) or Path(c["file"]).suffix.lower() not in D.FILM:
			bad.append(f"clip {c['file']}: has to be a film, with its seconds and why: {P.REASON}")
		elif (job.folder / c["file"]).is_file() and abs(M.seconds(job.folder / c["file"]) - c["seconds"]) > 2:
			bad.append(f"clip {c['file']} lasts {M.seconds(job.folder / c['file']):.1f} s, not {c['seconds']}: is this the folder you mean?")
	bad += [why for x in job.losses for why in loss_errors(job, x)]
	known = {*job.sources, *(f for t in job.titles for f in t.get("files") or []), job.disc and job.disc.name}
	bad += [f"acceptedFaults: {f} has to be a file or disc of this manifest, with {P.REASON}" for f, why in job.accepted.items() if not P.settled(why) or f not in known]
	if job.library and not any((d / "tags.json").is_file() for d in (job.folder, job.library)):
		bad.append(f"no tags.json in {job.folder}")
	if job.titles and not job.disc:
		bad.append("discTitles without discSource: nothing would be compared")
	return bad + (title_errors(job, log) if job.disc else [])


def cut(job, o, source, marks):
	"""Cut from the keyframe at or before the work's start, and set its chapters by where that keyframe came to lie."""
	start, end = span(o, marks)
	part, seek, near = job.folder / PART, [], 0
	if o["chapters"][0] > 1:
		pts, keys = source.video.pts, source.keys
		near = max((k for k in keys if pts[k] <= start + 1e-3), key=lambda k: pts[k], default=0)
		after = min((pts[k] for k in keys if pts[k] > pts[near]), default=pts[near] + 0.4)
		# A little past the keyframe: at its very time ffmpeg may take the one before it.
		seek = ["-ss", f"{min(pts[near] + 0.2, (pts[near] + after) / 2) - source.start:.6f}"]
	until = ["-to", f"{end - source.start:.6f}"] if end is not None else []
	M.read(["ffmpeg", "-nostdin", "-y", "-v", "error", *seek, *until, "-i", job.folder / o["source"], *source.maps, "-map", "0:t?", "-map_chapters", "-1", "-c", "copy", "-avoid_negative_ts", "make_zero", part])
	head = M.Packets(part, first=10)
	place = next(iter(M.places(head, source, near)), None)
	if place is None:
		raise ValueError("the cut doesn't begin with a picture of its source")
	shift = head.video.pts[0] - source.video.pts[place]
	M.write_chapters(part, [(0.0, o["chapterNames"][0]), *((marks[n - 1][0] + shift, name) for n, name in zip(o["chapters"][1:], o["chapterNames"][1:]))])
	M.write_title(part, o["name"].removesuffix(".mkv"))
	part.rename(job.folder / o["name"])


def check(job, o, source, marks, existing):
	"""Compare a work with its part of the source. Returns the checks, and which packets of each track of the source it holds."""
	path, stem = job.folder / o["name"], o["name"].removesuffix(".mkv")
	stored, own, held = M.titles(path), M.chapters(path), []
	# A work that was renamed after its cut may keep a key or nickname in its stored titles.
	plain = tuple(map(N.plain, stored)) if existing else stored
	found = {
		"title": "" if plain == (stem, stem) else f"stored titles are {stored}",
		"chapters": "" if [n for _, n in own] == o["chapterNames"] else f"chapters are {[n for _, n in own]}",
		"content": "",
	}
	start, end = span(o, marks)
	pts, keys = source.video.pts, sorted(source.video.pts[k] for k in source.keys)
	try:
		held, shift = M.align(M.Packets(path), source, min(range(len(pts)), key=lambda i: abs(pts[i] - start)))
		a, b = pts[held[0][0]], max(pts[i] for i in held[0])
		want = [0.0, *(marks[n - 1][0] + shift for n in o["chapters"][1:])]
		if not found["chapters"] and any(abs(t - w) > 1 for (t, _), w in zip(own, want)):
			found["chapters"] = f"chapters start at {[M.clock(t) for t, _ in own]}, in the source at {[M.clock(t) for t in want]}"
		earliest = ([0.0, 0.0] + [k for k in keys if k <= start])[-2] - 2
		latest = next((k for k in keys if k > (end or source.end)), source.end) + 2
		if not earliest <= a <= start + 5 or b > latest or b < (end or source.end) - 5:
			found["content"] = f"it holds {M.clock(a)} to {M.clock(b)} of the source, its chapters are {M.clock(start)} to {M.clock(end or source.end)}"
	except ValueError as e:
		found["content"] = f"no piece of the source: {e}"
	return found, held


def holes(source, held, marks):
	"""The parts of a source that no work holds: (kind of track, from, to, chapters that start there)."""
	found = []
	for track, got in zip(source.tracks, held):
		runs = []
		for t in sorted(t for t, g in zip(track.pts, got) if not g):
			if runs and t - runs[-1][1] < 1:
				runs[-1][1] = t
			else:
				runs.append([t, t])
		found += [(track.kind, a, b, [i for i, (start, _) in enumerate(marks, 1) if a - 1 <= start <= b]) for a, b in runs]
	return found


def prove_source(job, name, log):
	"""Read one source, cut and check its works. Returns what is not proven, and the gist of the source."""
	path = job.folder / name
	print(f"--- {name}: reading")
	source, marks = M.Packets(path), M.chapters(path)
	size = gist(source)
	if why := faults(job, name, path, source, log):
		return why, size
	held = [bytearray(len(t.pts)) for t in source.tracks]
	for o in (o for o in job.outputs if o["source"] == name):
		work = job.folder / o["name"]
		existing = work.exists()
		print(f"--- {o['name']}" + (": it is there, checked again, never overwritten" if existing else ""))
		if not existing:
			cut(job, o, source, marks)
		job.read[work] = P.listing(work)
		found, places = check(job, o, source, marks, existing)
		bad = [f"{k}: {v}" for k, v in found.items() if v]
		P.emit(log, {"rowType": "output", "output": o["name"], "source": name, "bytes": work.stat().st_size, "existed": existing, "checks": found, "pass": not bad})
		if bad:
			return [f"{o['name']}: {x}" for x in bad], size
		print("    titles and chapters are right, and it is a piece of its source, packet for packet")
		for got, where in zip(held, places):
			for i in where:
				got[i] = 1
	bad = []
	for kind, a, b, inside in holes(source, held, marks):
		text = f"{name}: {kind} {M.clock(a)} to {M.clock(b)}" + (f" (chapters {', '.join(map(str, inside))})" if inside else "")
		loss = next((x for x in job.losses if x["source"] == name and x["from"] - 0.1 <= a and b <= x["to"] + 0.1), None)
		if loss:
			P.emit(log, {"rowType": "loss", "what": text, "why": loss["why"]})
			print(f"    GIVEN UP: {text}: {loss['why']}")
		else:
			bad.append(f"{text} is in no work")
	return bad, size


def gist(packets):
	return {"seconds": packets.end, "sound": packets.sound, "subtitles": packets.subtitles, "picture": M.picture(packets)}


def faults(job, name, path, packets, log):
	"""The faults of a rip that the user hasn't accepted. A yes is for this very file."""
	why = M.faults(path, packets)
	return P.settle(log, f"{name}:", "; ".join(why), job.accepted.get(name), [*P.seen(path), *M.kinds(why)]) if why else []


def prove_titles(job, sizes, log):
	"""Whether the files of each disc title are whole and sound, and hold as much as the title: its length in every angle, its sound
	tracks and its subtitles."""
	bad, films = [], {}
	for t in job.titles:
		held = []
		for f in t.get("files") or []:
			if f not in sizes:
				path = job.folder / f
				if not path.is_file():
					return [*bad, f"disc title {t['title']}: no such file: {f}"]
				print(f"--- {f}: reading")
				job.read[path] = P.listing(path)
				packets = M.Packets(path)
				sizes[f] = gist(packets)
				bad += faults(job, f, path, packets, log)
			held.append(sizes[f])
			if (other := films.setdefault(sizes[f]["picture"], f)) != f:
				bad.append(f"{other} and {f} hold the same film: one of two titles isn't ripped")
		if not held:
			continue
		stated = job.table.get(t["title"], {"seconds": t["seconds"], "angles": 1, "sound": 0, "subtitles": 0})
		total, want, why = sum(h["seconds"] for h in held), stated["seconds"] * stated["angles"], []
		# Works overlap: each begins at a keyframe before its chapter.
		if total < want - short(want) or total > want + short(want) + len(held):
			why.append(f"lasts {want:.1f} s" + (f" in {stated['angles']} angles" if stated["angles"] > 1 else "") + f", its files {total:.1f} s")
		for kind, what in (("sound", "sound tracks"), ("subtitles", "subtitles")):
			fewest = min(h[kind] for h in held)
			# MakeMKV leaves out subtitles that are the same as others, so fewer are common, and none is not.
			if fewest < stated[kind] and (kind == "sound" or not fewest):
				why.append(f"has {stated[kind]} {what}, its files {fewest}")
			elif fewest < stated[kind]:
				print(f"    disc title {t['title']} has {stated[kind]} {what}, its files {fewest}")
		if why:
			bad += P.settle(log, f"disc title {t['title']}", "; ".join(why), t.get("short"))
		elif abs(total - want) > 0.5:
			print(f"    disc title {t['title']} lasts {want:.1f} s, its files {total:.1f} s")
	return bad


def finish_up(job, going, log, key):
	"""Publish, write the proof, delete."""
	P.still_as_read(job.read)
	pairs = []
	for b in job.bonuses:
		stem = b["name"].removesuffix(".mkv")
		if M.titles(job.folder / b["file"]) != (stem, stem):
			M.write_title(job.folder / b["file"], stem)
		pairs.append((job.folder / b["file"], job.target(b) / b["name"]))
	moved = [o for o in job.outputs if job.target(o)]
	pairs += [(job.folder / o["name"], job.target(o) / o["name"]) for o in moved]
	if job.library and (job.folder / "tags.json").is_file():
		pairs.append((job.folder / "tags.json", job.library / "tags.json"))
	kept = P.publish(pairs, log)
	leaving = {str(p).casefold() for p in (*(p for _, p, _ in going), *(src for src, _ in pairs))}
	stay = dict.fromkeys([*(job.folder / o["name"] for o in job.outputs), *(job.folder / f for t in job.titles for f in t.get("files") or [])])
	kept += [P.in_place(p) for p in stay if str(p).casefold() not in leaving]
	goes = [*going, *(("published copy", src, P.listing(src)) for src, _ in pairs)]
	empty = [*([job.folder] if pairs and job.targets() else []), *([job.disc] if job.disc and job.disc.is_dir() else [])]
	return P.finish(log, P.prove(log, key, kept, goes, empty), fresh=True)


def curate(manifest):
	raw = manifest.read_bytes()
	job, key, log = Job(P.parse(raw)), hashlib.sha256(raw).hexdigest(), manifest.with_name(manifest.stem + "-runlog.jsonl")
	with P.lock([job.folder, *job.targets()]):
		state, row = P.state(log, key)
		if state == "done":
			print("done by an earlier run\nFOLDER PASS")
			return 0
		if state == "proven":
			print("proven by an earlier run: finishing its deletions")
			return P.finish(log, row)
		if bad := errors(job, log):
			raise SystemExit("manifest refused, nothing changed:\n  " + "\n  ".join(bad))
		if job.m.get("preVerifiedNote"):
			P.emit(log, {"rowType": "note", "folder": str(job.folder), "note": job.m["preVerifiedNote"]})
		parts = D.parts(job.disc) if job.disc else []
		going = [(what, p, P.listing(p)) for what, p in [*(("clip", job.folder / c["file"]) for c in job.clips), *(("source", job.folder / s) for s in job.sources), *(("original disc", p) for p in parts)]]
		unproven, sizes = [], {}
		for name in job.sources:
			why, sizes[name] = prove_source(job, name, log)
			if unproven := unproven + why:
				break
		if job.disc and not unproven:
			unproven = prove_titles(job, sizes, log)
		if unproven:
			P.emit(log, {"rowType": "stopped", "folder": str(job.folder), "unproven": unproven})
			print("stopped; nothing repaired, every source kept:\n  " + "\n  ".join(unproven))
			return 1
		return finish_up(job, going, log, key)


def main(argv):
	if len(argv) != 1 or not Path(argv[0]).is_file():
		print(__doc__)
		return 1
	try:
		return curate(Path(argv[0]).resolve())
	except (OSError, RuntimeError, ValueError, LookupError, TypeError, AttributeError) as e:
		raise SystemExit(f"stopped: {e!r}\nNothing is deleted but what a line above says") from e


if __name__ == "__main__":
	sys.stdout.reconfigure(encoding="utf-8")
	sys.exit(main(sys.argv[1:]))
