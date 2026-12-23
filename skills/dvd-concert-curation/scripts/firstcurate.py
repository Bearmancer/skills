"""Cut whole-title or whole-disc MKVs into one checked MKV per work, publish the works and the bonuses, then delete the source.

uv run firstcurate.py <manifest.json>

The manifest's fields are in ../references/cut.md. A run checks the manifest, reads and decodes each source, cuts each work
and compares it with its source packet by packet, proves that every packet of the source is in a work and that every title
of the original disc is accounted for, publishes, and only then deletes. A run that was stopped goes on where it stopped: a
work that is already there is checked again, never overwritten. The run log is <manifest>-runlog.jsonl beside the manifest,
one JSON object a line. Exit 0 = the last line is FOLDER PASS, 1 = stopped, with the reason printed.
"""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import disc as D
import mkv as M
import names as N
import proof as P

FIELDS = {"folder", "outputs", "publishTo", "bonuses", "discSource", "discTitles", "deleteAfterVerify", "losses", "acceptedFaults", "preVerifiedNote"}
OLD_FIELDS = {"moves": "use bonuses", "vacuum": "name the clips in deleteAfterVerify", "folderRename": "rename the folder by itself"}
PART = "~unfinished.mkv"
MINUTE = 60


def text(value):
	return isinstance(value, str) and bool(value.strip())


def slack(sec):
	return min(15.0, max(2.0, 0.01 * sec))


class Job:
	"""A manifest, with its names as paths."""

	def __init__(self, m):
		self.m, self.folder = m, Path(m.get("folder") or "?")
		self.library = Path(m["publishTo"]) if m.get("publishTo") else None
		self.disc = Path(m["discSource"]) if m.get("discSource") else None
		self.outputs, self.bonuses = m.get("outputs") or [], m.get("bonuses") or []
		self.clips, self.titles = m.get("deleteAfterVerify") or [], m.get("discTitles") or []
		self.losses, self.accepted = m.get("losses") or [], m.get("acceptedFaults") or {}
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
	every = [*(o.get("name") for o in job.outputs), *job.sources, *job.clips, *(b.get(k) for b in job.bonuses for k in ("file", "name")), *(x.get("source") for x in job.losses)]
	bad = [f"not a plain file name: {n!r}" for n in dict.fromkeys(every) if not N.bare(n)]
	if bad:
		return bad
	works, sources, clips, bonus = ({n.casefold() for n in x} for x in ((o["name"] for o in job.outputs), job.sources, job.clips, (b["file"] for b in job.bonuses)))
	new = [(str(job.target(x) or job.folder).casefold(), x["name"].casefold()) for x in (*job.outputs, *job.bonuses)]
	bad += [f"two files would be {n} in {d}" for d, n in sorted({x for x in new if new.count(x) > 1})]
	bad += [f"{n} is a source and a work at once: rename the source first" for n in sorted(works & sources)]
	bad += [f"{n} is a bonus and a work or source at once" for n in sorted(bonus & (works | sources))]
	return bad + [f"{n} is in deleteAfterVerify and has another part in this manifest" for n in sorted(clips & (works | sources | bonus))]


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


def title_errors(job):
	"""What is wrong with the list of the disc's titles, before any file is read."""
	if why := D.refusal(job.disc, [job.folder, *job.targets()]):
		return [f"discSource {job.disc} refused: {why}"]
	rows, bad, used, clips = {}, [], {}, {c.casefold() for c in job.clips}
	for t in job.titles:
		n = t.get("title")
		if n in rows or not isinstance(n, int) or not isinstance(t.get("seconds"), (int, float)):
			bad.append(f"disc title {n}: each needs its own number and its seconds")
			continue
		rows[n] = t
		if sum(bool(t.get(k)) for k in ("files", "loss", "same")) != 1 or (t.get("loss") and not text(t["loss"])):
			bad.append(f"disc title {n}: needs files, or a loss that says who accepted it, or the number of the same title")
		for f in t.get("files") or []:
			path = Path(f)
			if not N.bare(f) and (not path.is_absolute() or job.folder.resolve() in path.resolve().parents or any(d.resolve() in path.resolve().parents for d in D.parts(job.disc))):
				bad.append(f"disc title {n}: {f} must be a name in the folder, or the full path of a file that is neither there nor on the disc")
			if f.casefold() in used:
				bad.append(f'{f} stands for disc titles {used[f.casefold()]} and {n}: write "same" for a title that is on the disc twice')
			if f.casefold() in clips:
				bad.append(f"disc title {n} is only in {f}, which deleteAfterVerify names: a title that goes is a loss")
			used[f.casefold()] = n
	for n, t in rows.items():
		other = rows.get(t.get("same"))
		if t.get("same") and (not other or other is t or other.get("same") or abs(other["seconds"] - t["seconds"]) > slack(t["seconds"])):
			bad.append(f"disc title {n}: title {t['same']} is not the same title")
	bad += [f"{s} belongs to no title of the disc" for s in job.sources if s.casefold() not in used]
	try:
		table = D.dvd_titles(job.disc)
	except (OSError, ValueError, LookupError) as e:
		return [*bad, f"the title table of {job.disc} can't be read: {e}"]
	if table is None:
		return bad if rows else [*bad, "discSource needs discTitles: every title of the disc"]
	stated = {t["title"]: t["seconds"] for t in table}
	bad += [f"disc title {n} ({M.clock(s)}) is not in discTitles" for n, s in stated.items() if n not in rows]
	bad += [f"disc title {n} is not on the disc" for n in rows if n not in stated]
	return bad + [f"disc title {n} lasts {stated[n]} s, not {t['seconds']}" for n, t in rows.items() if n in stated and abs(stated[n] - t["seconds"]) > slack(stated[n])]


def errors(job):
	"""Everything that can be known to be wrong before the first long read."""
	bad = [f"unknown field {k}" + (f": {OLD_FIELDS[k]}" if k in OLD_FIELDS else "") for k in job.m if k not in FIELDS]
	if not job.folder.is_absolute() or not job.folder.is_dir():
		return [*bad, f"no such folder, or not its full path: {job.folder}"]
	if bad := bad + name_errors(job):
		return bad
	if not job.outputs and not text(job.m.get("preVerifiedNote")):
		bad.append("no outputs: preVerifiedNote must say who checked what stays")
	for t in job.targets():
		if not t.is_absolute() or t.resolve() == job.folder.resolve() or (t.exists() and t.samefile(job.folder)):
			bad.append(f"{t} is the folder itself, or no full path: leave publishTo out when the works stay where they are")
	bad += [f"{o['name']}: {why}" for o in job.outputs for why in output_errors(job, o)]
	for b in job.bonuses:
		bad += [f"bonus {b['name']}: {why}" for why in N.violations(b["name"], [], [job.target(b)] if job.target(b) else [])]
		if not b.get("to"):
			bad.append(f"bonus {b['file']}: needs to, the folder where it goes")
	bad += [f"missing: {n}" for n in (*job.clips, *(b["file"] for b in job.bonuses)) if not (job.folder / n).is_file()]
	bad += [f"losses: {x} needs source, from, to and why" for x in job.losses if x["source"] not in job.sources or not text(x.get("why")) or not all(isinstance(x.get(k), (int, float)) for k in ("from", "to"))]
	bad += [f"acceptedFaults: {f} needs a reason" for f, why in job.accepted.items() if not text(why)]
	if job.library and not any((d / "tags.json").is_file() for d in (job.folder, job.library)):
		bad.append(f"no tags.json in {job.folder}")
	return bad + (title_errors(job) if job.disc else [])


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
	M.read(["ffmpeg", "-nostdin", "-y", "-v", "error", *seek, *until, "-i", job.folder / o["source"], "-map", "0", "-map_chapters", "-1", "-c", "copy", "-avoid_negative_ts", "make_zero", part])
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
	stored, names, held = M.titles(path), [n for _, n in M.chapters(path)], []
	# A work that was renamed after its cut may keep a key or nickname in its stored titles.
	plain = tuple(map(N.plain, stored)) if existing else stored
	found = {
		"title": "" if plain == (stem, stem) else f"stored titles are {stored}",
		"chapters": "" if names == o["chapterNames"] else f"chapters are {names}",
		"content": "",
	}
	start, end = span(o, marks)
	pts, keys = source.video.pts, sorted(source.video.pts[k] for k in source.keys)
	try:
		held, _ = M.align(M.Packets(path), source, min(range(len(pts)), key=lambda i: abs(pts[i] - start)))
		a, b = pts[held[0][0]], max(pts[i] for i in held[0])
		earliest = ([0.0, 0.0] + [k for k in keys if k <= start])[-2] - 2
		latest = next((k for k in keys if k > (end or source.end)), source.end) + 2
		if not earliest <= a <= start + 5 or b > latest or b < (end or source.end) - 5:
			found["content"] = f"it holds {M.clock(a)} to {M.clock(b)} of the source, its chapters are {M.clock(start)} to {M.clock(end or source.end)}"
	except ValueError as e:
		found["content"] = f"it is no piece of the source: {e}"
	return found, held


def holes(source, held, marks, losses):
	"""The parts of a source that no work holds and no accepted loss names."""
	found = []
	for track, got in zip(source.tracks, held):
		gone = sorted(t for t, g in zip(track.pts, got) if not g and not any(x["from"] - 0.1 <= t <= x["to"] + 0.1 for x in losses))
		runs = []
		for t in gone:
			if runs and t - runs[-1][1] < 1:
				runs[-1][1] = t
			else:
				runs.append([t, t])
		for a, b in runs:
			inside = [i for i, (start, _) in enumerate(marks, 1) if a - 1 <= start <= b]
			found.append(f"{track.kind} {M.clock(a)} to {M.clock(b)}" + (f" (chapters {', '.join(map(str, inside))})" if inside else "") + " is in no work")
	return found


def prove_source(job, name, log):
	"""Read one source, cut and check its works. Returns what is not proven, and the length of its picture."""
	path = job.folder / name
	print(f"--- {name}: reading")
	source, marks = M.Packets(path), M.chapters(path)
	if why := M.faults(path, source):
		P.emit(log, {"rowType": "faults", "file": name, "faults": why, "accepted": job.accepted.get(name)})
		if name not in job.accepted:
			return [f"{name}: {x}" for x in why], source.end
	held = [bytearray(len(t.pts)) for t in source.tracks]
	for o in (o for o in job.outputs if o["source"] == name):
		existing = (job.folder / o["name"]).exists()
		print(f"--- {o['name']}" + (": it is there, checked again, never overwritten" if existing else ""))
		if not existing:
			cut(job, o, source, marks)
		found, places = check(job, o, source, marks, existing)
		bad = [f"{k}: {v}" for k, v in found.items() if v]
		P.emit(log, {"rowType": "output", "output": o["name"], "source": name, "bytes": (job.folder / o["name"]).stat().st_size, "existed": existing, "checks": found, "pass": not bad})
		if bad:
			return [f"{o['name']}: {x}" for x in bad], source.end
		print("    titles and chapters are right, and it is a piece of its source, packet for packet")
		for got, where in zip(held, places):
			for i in where:
				got[i] = 1
	return [f"{name}: {x}" for x in holes(source, held, marks, [x for x in job.losses if x["source"] == name])], source.end


def prove_titles(job, lengths, log):
	"""Whether the files of each disc title are whole, sound and as long as the title."""
	bad = []
	for t in job.titles:
		total = 0.0
		for f in t.get("files") or []:
			if f not in lengths:
				path = job.folder / f
				if not path.is_file():
					return [*bad, f"disc title {t['title']}: no such file: {f}"]
				print(f"--- {f}: reading")
				packets = M.Packets(path)
				lengths[f] = packets.end
				if (why := M.faults(path, packets)) and f not in job.accepted:
					bad += [f"{f}: {x}" for x in why]
			total += lengths[f]
		if t.get("files") and abs(total - t["seconds"]) > slack(t["seconds"]):
			bad.append(f"disc title {t['title']} lasts {t['seconds']} s, its files {total:.1f} s")
	return bad


def finish_up(job, going, log, key):
	"""Publish, write the proof, delete."""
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
	job, key, log = Job(json.loads(raw.decode("utf-8-sig"))), hashlib.sha256(raw).hexdigest(), manifest.with_name(manifest.stem + "-runlog.jsonl")
	with P.lock([job.folder, *job.targets()]):
		state, row = P.state(log, key)
		if state == "done":
			print("done by an earlier run\nFOLDER PASS")
			return 0
		if state == "proven":
			print("proven by an earlier run: finishing its deletions")
			return P.finish(log, row)
		if bad := errors(job):
			raise SystemExit("manifest refused, nothing changed:\n  " + "\n  ".join(bad))
		if job.m.get("preVerifiedNote"):
			P.emit(log, {"rowType": "note", "folder": str(job.folder), "note": job.m["preVerifiedNote"]})
		parts = D.parts(job.disc) if job.disc else []
		going = [(what, p, P.listing(p)) for what, p in [*(("clip", job.folder / c) for c in job.clips), *(("source", job.folder / s) for s in job.sources), *(("original disc", p) for p in parts)]]
		unproven, lengths = [], {}
		for name in job.sources:
			why, lengths[name] = prove_source(job, name, log)
			if unproven := unproven + why:
				break
		if job.disc and not unproven:
			unproven = prove_titles(job, lengths, log)
		if unproven:
			P.emit(log, {"rowType": "stopped", "folder": str(job.folder), "unproven": unproven})
			print("stopped; nothing repaired, every source kept:\n  " + "\n  ".join(unproven))
			return 1
		return finish_up(job, going, log, key)


def main(argv):
	if len(argv) != 1 or not Path(argv[0]).is_file():
		print(__doc__)
		return 1
	return curate(Path(argv[0]).resolve())


if __name__ == "__main__":
	sys.stdout.reconfigure(encoding="utf-8")
	sys.exit(main(sys.argv[1:]))
