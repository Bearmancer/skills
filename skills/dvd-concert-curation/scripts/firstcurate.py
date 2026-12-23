"""Cut whole-title or whole-disc MKVs into one verified MKV per work, publish the works, then delete the source.

uv run firstcurate.py <manifest.json>

The manifest's fields are in ../references/manifest.md. The order of a run: check the manifest, cut and check every work,
prove that the works cover each source, prove that every title of the original disc is accounted for, publish, delete.
Nothing is deleted, moved or published before everything above it passed. A run that was stopped goes on where it stopped:
a work that is already there is checked again, never overwritten. The run log is firstcurate-runlog.jsonl beside the
manifest, one JSON object a line. Exit 0 = the last line is FOLDER PASS, 1 = stopped, with the reason printed.
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import curate as C

DISC_DIRS = {"VIDEO_TS", "AUDIO_TS", "JACKET_P", "BDMV", "CERTIFICATE", "AACS", "ANY!", "MAKEMKV"}
DISC_FILES = {".vob", ".ifo", ".bup"}
TITLE_SLACK = 15.0


def log(row):
	row.setdefault("timestamp", C.now())
	C.emit(LOG, row)
	print(f"  runlog: {json.dumps(row, ensure_ascii=False)[:240]}")


def stats(o, atoms, pkts, header, allp):
	"""Cut geometry + expected size, independent of whether the output exists.

	expectedBytes sums the packet sizes of ALL streams in the cut range (the cut is a
	faithful stream copy, so the output's byte count equals the source's bytes whose
	pts fall inside the range). Per-stream bit-rate math fails on mixed tracks (a
	DTS-HD MA stream reports bits_per_sample 24 but is compressed), so no audio-rate
	arithmetic is attempted here."""
	idx = o["chapters"]
	a0 = atoms[idx[0] - 1]
	last = atoms[idx[-1] - 1]
	nominal_start = a0["start"]
	nominal_end = last["end"] if last["end"] is not None else (atoms[idx[-1]]["start"] if len(atoms) > idx[-1] else header["seconds"])
	keys = [p for p, k, _ in pkts if k and p <= nominal_start + 1e-6]
	if not keys:
		raise RuntimeError(f"no keyframe at/before {nominal_start:.3f}s in {o['source']}")
	cut_start = max(keys)
	chapter_times = [0.0] + [round(atoms[n - 1]["start"] - cut_start, 6) for n in idx[1:]]
	range_sec = nominal_end - cut_start
	range_video = sum(sz for p, _, sz in pkts if cut_start <= p < nominal_end)
	expected = sum(sz for t, sz in allp if cut_start <= t < nominal_end)
	return {"cutStart": round(cut_start, 6), "nominalEnd": round(nominal_end, 6), "chapterTimes": chapter_times, "rangeSec": round(range_sec, 3), "rangeVideoBytes": range_video, "audioTruth": "range packets, all streams", "expectedBytes": int(expected)}


def _all_stream_packets(path):
	code, text = C.run_out(["ffprobe", "-v", "error", "-show_entries", "packet=pts_time,size", "-of", "json", str(path)])
	if code != 0:
		raise RuntimeError(f"ffprobe packet scan failed on {path}")
	return [(float(x["pts_time"]), int(x["size"])) for x in json.loads(text).get("packets", []) if x.get("pts_time") not in (None, "N/A") and x.get("size") is not None]


def cut_one(folder, o, c):
	part = folder / C.PART
	src = folder / o["source"]
	seek = ["-ss", f"{c['cutStart']:.6f}", "-to", f"{c['nominalEnd']:.6f}"]
	_, vcodec = C.run_out(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(src)])
	args = ["-i", src, *seek] if vcodec.strip() == "mpeg2video" else [*seek, "-i", src]
	code, text = C.run(["ffmpeg", "-y", "-v", "error", *args, "-map", "0", "-c", "copy", "-avoid_negative_ts", "make_zero", part])
	if code:
		raise RuntimeError(f"ffmpeg cut exit {code}: {text[-400:]}")
	chap_code = C.apply_chapters(part, C.chapters_xml(zip(c["chapterTimes"], o["chapterNames"])), WORK)
	title_code, _ = C.write_title(part, o["title"], WORK)
	part.rename(folder / o["name"])
	return {"ffmpegExit": code, "ffmpegMessages": text.splitlines()[:5], "chaptersPropeditExit": chap_code, "titlePropeditExit": title_code}


def error_key(line):
	return re.sub(r"\d+", "#", re.sub(r"(?<=@ )[0-9a-fA-Fx]+", "", line)).strip()


def decode_errors(source_args):
	r = subprocess.run(["ffmpeg", "-nostdin", "-v", "repeat+error", *source_args, "-map", "0:v", "-map", "0:a", "-f", "null", "-"], capture_output=True)
	lines = r.stderr.decode("utf-8", "replace").splitlines()
	return r.returncode, Counter(error_key(x) for x in lines if x.strip())


def gaps(spans, seconds, chapter_count, mapped, slack=2.0):
	missing = sorted(set(range(1, chapter_count + 1)) - set(mapped))
	found = [f"chapters not in any output: {missing}"] if missing else []
	if not chapter_count:
		found.append("source has no chapters to match")
	reached = 0.0
	for start, end in [*sorted(spans), (seconds, seconds)]:
		if start - reached > slack:
			found.append(f"{reached:.1f}-{start:.1f} s not in any output")
		reached = max(reached, end)
	return found


def checks(folder, o, c, existing=False):
	out_path = folder / o["name"]
	src = folder / o["source"]
	got = C.chapter_titles(out_path)
	want = o["chapterNames"]
	out_sec = C.video_seconds(out_path)
	tol = max(2.0, 0.05 * c["rangeSec"])
	out_bytes = out_path.stat().st_size
	size_pct = (out_bytes - c["expectedBytes"]) / c["expectedBytes"] * 100
	cut_exit, cut_errors = decode_errors(["-i", out_path])
	src_exit, src_errors = decode_errors(["-ss", f"{c['cutStart']:.6f}", "-to", f"{c['nominalEnd']:.6f}", "-i", src])
	added = dict(cut_errors - src_errors)
	segment = C.segment_title(out_path)
	gtitle = C.global_title(out_path)
	# A work that was renamed after its cut may keep a key or nickname in its stored title.
	stored = (C.plain(segment), C.plain(gtitle)) if existing else (segment, gtitle)
	in_codecs, out_codecs = C.streams(src), C.streams(out_path)
	cs = {
		"chapters": {"expected": want, "actual": got, "pass": got == want},
		"duration": {"rangeSec": c["rangeSec"], "outputSec": round(out_sec, 3), "deltaSec": round(out_sec - c["rangeSec"], 3), "toleranceSec": round(tol, 3), "pass": abs(out_sec - c["rangeSec"]) <= tol},
		"codecs": {"input": in_codecs, "output": out_codecs, "pass": out_codecs == in_codecs},
		"size": {"truth": f"range video packets + {c['audioTruth']}", "expectedBytes": c["expectedBytes"], "outputBytes": out_bytes, "deltaPct": round(size_pct, 4), "bandPct": 2.0, "pass": abs(size_pct) <= 2.0},
		"decode": {"cutExit": cut_exit, "sourceExit": src_exit, "cutErrors": cut_errors.total(), "sourceErrors": src_errors.total(), "addedErrors": added, "pass": cut_exit in (0, src_exit) and not added},
		"title": {"expected": o["title"], "segment": segment, "global": gtitle, "stem": out_path.stem, "pass": stored == (o["title"], o["title"]) and out_path.stem == o["title"]},
	}
	return cs, all(x["pass"] for x in cs.values())


def disc_parts(disc):
	"""What of `disc` is the disc itself: an .iso, or the VIDEO_TS and BDMV folders and their companions, or the loose files of
	a flat VIDEO_TS. Scans, covers and notes beside them are not."""
	if disc.is_file():
		return [disc]
	if disc.name.upper() in DISC_DIRS:
		return [disc]
	inside = sorted(disc.iterdir())
	if (disc / "VIDEO_TS.IFO").is_file():
		return [p for p in inside if p.is_file() and p.suffix.lower() in DISC_FILES]
	return [p for p in inside if p.is_dir() and p.name.upper() in DISC_DIRS]


def disc_refusal(folder, disc, publish_to=None):
	"""Why `disc` may not be deleted as an original disc, or None."""
	if not disc.exists():
		return None
	d = disc.resolve()
	for f in (folder.resolve(), *([publish_to.resolve()] if publish_to else [])):
		if d == f or d in f.parents or f in d.parents:
			return "holds or sits inside the folder of the works"
	if d.is_file():
		return None if d.suffix.lower() == ".iso" else "a file that is not an .iso"
	if not any(p.name.upper() in ("VIDEO_TS", "BDMV") or p.suffix.lower() == ".ifo" for p in disc_parts(d)):
		return "not a VIDEO_TS or BDMV disc"
	if any(d.rglob("*.mkv")):
		return "holds MKV files"
	return None


def disc_gaps(rows, seconds_of, sources):
	"""Titles of the original disc that no file accounts for, and sources that belong to no title of it."""
	if not rows:
		return ["discSource needs discTitles: every title of the disc, with its seconds and its files or its accepted loss"]
	found, named = [], set()
	for t in rows:
		label = f"disc title {t.get('title')}"
		if t.get("loss"):
			continue
		files = t.get("files") or []
		lengths = [seconds_of(f) for f in files]
		named |= set(files)
		if not files or None in lengths:
			found.append(f"{label}: no such file: {', '.join(f for f, n in zip(files, lengths) if n is None) or 'none named'}")
		elif abs(sum(lengths) - float(t["seconds"])) > TITLE_SLACK:
			found.append(f"{label}: {t['seconds']} s on the disc, {sum(lengths):.1f} s in {', '.join(files)}")
	return found + [f"{s} belongs to no title of the disc" for s in sources if s not in named]


def manifest_errors(m, folder):
	"""Everything that can be known to be wrong before the first long decode."""
	outputs, bad = m.get("outputs") or [], []
	publish_to = Path(m["publishTo"]) if m.get("publishTo") else None
	if not outputs and not m.get("preVerifiedNote"):
		bad.append("no outputs and no preVerifiedNote; nothing deletes without verified works")
	if publish_to and m.get("folderRename"):
		bad.append("publishTo and folderRename exclude each other: name the library folder in publishTo")
	moves, clips = m.get("moves") or [], m.get("deleteAfterVerify") or []
	works = [n.lower() for n in [*(o["name"] for o in outputs), *(new for _, new in moves)]]
	if len(set(works)) != len(works):
		bad.append("two outputs or moves share a name")
	bad += [f"deleteAfterVerify names {c}, which this manifest keeps or cuts" for c in clips if c.lower() in {*works, *(o["source"].lower() for o in outputs), *(old.lower() for old, _ in moves)}]
	if m.get("vacuum"):
		bad.append("vacuum is for folders that are already curated; name the leftover clips in deleteAfterVerify")
	for o in outputs:
		ch, names = o.get("chapters") or [], o.get("chapterNames") or []
		if not ch or ch[0] < 1 or ch != list(range(ch[0], ch[0] + len(ch))):
			bad.append(f"{o['name']}: chapters must count up from 1 without a hole, got {ch}")
		if len(names) != len(ch):
			bad.append(f"{o['name']}: {len(ch)} chapters but {len(names)} chapter names")
		bad += [f"{o['name']}: {why}" for why in C.name_violations({"outputName": o["name"], "mkvTitle": o["title"], "sources": [{"chapterName": n} for n in names]}, [folder, *([publish_to] if publish_to else [])])]
		if C.plain(o["title"]) != o["title"]:
			bad.append(f"{o['name']}: carries a key or nickname; expected '{C.plain(o['title'])}'")
		if not (folder / o["source"]).is_file():
			bad.append(f"{o['name']}: source missing: {o['source']}")
	for old, new in moves:
		if (folder / old).exists() and (folder / new).exists():
			bad.append(f"moves: {new} exists already")
	if m.get("discSource") and (why := disc_refusal(folder, Path(m["discSource"]), publish_to)):
		bad.append(f"discSource {m['discSource']} refused: {why}")
	return bad


def delete_disc(folder, disc):
	if not disc.exists():
		log({"rowType": "disc-already-gone", "folder": str(folder), "disc": str(disc)})
		return
	parts = disc_parts(disc)
	sz = sum(q.stat().st_size for p in parts for q in ([p] if p.is_file() else p.rglob("*")) if q.is_file())
	for p in parts:
		p.unlink() if p.is_file() else shutil.rmtree(p)
	kept = sorted(p.name for p in disc.iterdir()) if disc.is_dir() else []
	if disc.is_dir() and not kept:
		disc.rmdir()
	log({"rowType": "disc-deleted", "folder": str(folder), "disc": str(disc), "bytes": sz, "kept": kept})
	print(f"    original disc deleted: {disc} ({sz} B)" + (f"; kept beside it: {', '.join(kept)}" if kept else ""))


def purge(folder, sources, disc=None, clips=(), staged=(), publish_to=None):
	"""Every deletion of a run, each skipped when it was done before."""
	if disc is not None and (why := disc_refusal(folder, Path(disc), publish_to)):
		raise SystemExit(f"discSource {disc} refused: {why}; every source kept")
	C.delete_files(clips, "clip-deleted", LOG, folder)
	C.delete_files(sources, "source-deleted", LOG, folder)
	if disc is not None:
		delete_disc(folder, Path(disc))
	C.delete_files(staged, "staged-copy-deleted", LOG, folder)


def finish(m, folder):
	publish_to = Path(m["publishTo"]) if m.get("publishTo") else None
	outputs = [folder / o["name"] for o in m.get("outputs") or []]
	sources = dict.fromkeys(folder / o["source"] for o in m.get("outputs") or [])
	staged = [*outputs, *(folder / new for _, new in m.get("moves") or []), folder / "tags.json"] if publish_to else []
	purge(folder, sources, m.get("discSource"), [folder / c for c in m.get("deleteAfterVerify") or []], staged, publish_to)
	left = sorted(p.name for p in folder.iterdir())
	if publish_to and not left:
		folder.rmdir()
	elif left := [n for n in left if publish_to or n.lower().endswith(".mkv") and folder / n not in outputs]:
		print("    left in the folder: " + ", ".join(left))
	if m.get("folderRename"):
		new = folder.parent / m["folderRename"]
		folder.rename(new)
		log({"rowType": "folder-renamed", "folder": str(folder), "to": str(new)})
	log({"rowType": "folder-summary", "folder": str(folder), "pass": True, "left": left})
	print("FOLDER PASS")
	return 0


def cut_all(m, folder):
	"""Cut and check every output. Returns why the sources are not proven, and the length of each source."""
	atoms, pkts, header, allp, spans, mapped = {}, {}, {}, {}, {}, {}
	for o in m.get("outputs") or []:
		src = folder / o["source"]
		row = {"rowType": "output", "folder": str(folder), "output": o["name"], "pass": False, "error": None}
		print(f"--- {o['name']}")
		try:
			if src not in atoms:
				atoms[src], header[src], pkts[src], allp[src] = C.title_atoms(src), C.probe_header(src), C.video_packet_index(src), _all_stream_packets(src)
			c = stats(o, atoms[src], pkts[src], header[src], allp[src])
			row.update(c)
			existing = (folder / o["name"]).exists()
			if existing:
				print("    existing output: checked again, never overwritten")
			else:
				row.update(cut_one(folder, o, c))
			row["checks"], row["pass"] = checks(folder, o, c, existing)
			spans.setdefault(src, []).append((c["cutStart"], c["nominalEnd"]))
			mapped.setdefault(src, []).extend(o["chapters"])
			for k, v in row["checks"].items():
				print(f"    {k}: {'PASS' if v['pass'] else 'FAIL'}  " + json.dumps({x: y for x, y in v.items() if x not in ("pass", "messages", "expected", "actual")}, ensure_ascii=False)[:220])
		except Exception as e:
			row["error"] = str(e)
			print(f"    FAILED: {e}")
		log(row)
		if not row["pass"]:
			return [f"{o['name']} did not pass"], {}
	unproven = [f"{s.name}: {g}" for s in spans for g in gaps(spans[s], header[s]["seconds"], len(atoms[s]), mapped[s])]
	return unproven, {s.name: header[s]["seconds"] for s in spans}


def curate(mp):
	m = C.read_json(mp)
	folder = Path(m["folder"])
	publish_to = Path(m["publishTo"]) if m.get("publishTo") else None
	with C.folder_lock(folder):
		if row := C.proven_row(LOG, mp):
			if m.get("folderRename") and not folder.exists() and (folder.parent / m["folderRename"]).is_dir():
				print("done by an earlier run\nFOLDER PASS")
				return 0
			C.still_there(row)
			print("proven by an earlier run: finishing its deletions")
			return finish(m, folder)
		if not folder.is_dir():
			raise SystemExit(f"folder missing: {folder}")
		if bad := manifest_errors(m, folder):
			raise SystemExit("manifest refused, nothing changed:\n  " + "\n  ".join(bad))
		if m.get("preVerifiedNote"):
			log({"rowType": "pre-verified-note", "folder": str(folder), "note": m["preVerifiedNote"]})
		unproven, lengths = cut_all(m, folder)
		if m.get("discSource") and not unproven:

			def seconds_of(name):
				return lengths.get(name) or (C.probe_header(folder / name)["seconds"] if (folder / name).is_file() else None)

			unproven = disc_gaps(m.get("discTitles"), seconds_of, lengths)
		if unproven:
			log({"rowType": "source-kept", "folder": str(folder), "unproven": unproven})
			print("stopped; nothing repaired, every source kept:\n  " + "\n  ".join(unproven))
			return 1
		for old, new in m.get("moves") or []:
			if (folder / old).exists():
				C.write_title(folder / old, Path(new).stem, WORK)
				(folder / old).rename(folder / new)
				log({"rowType": "moved", "folder": str(folder), "from": old, "to": new})
		works = [folder / o["name"] for o in m.get("outputs") or []]
		if publish_to:
			tags = [folder / "tags.json"] if (folder / "tags.json").is_file() else []
			C.publish([*works, *(folder / new for _, new in m.get("moves") or []), *tags], publish_to, LOG, folder)
			works = [publish_to / p.name for p in works]
		log({"rowType": "proven", "folder": str(folder), "manifestSha256": C.sha256(mp), "outputs": {str(p): p.stat().st_size for p in works}})
		return finish(m, folder)


def main():
	global WORK, LOG
	if len(sys.argv) != 2 or not Path(sys.argv[1]).is_file():
		print(__doc__)
		return 1
	mp = Path(sys.argv[1]).resolve()
	LOG = mp.parent / "firstcurate-runlog.jsonl"
	with tempfile.TemporaryDirectory(prefix="firstcurate-") as tmp:
		WORK = Path(tmp)
		return curate(mp)


if __name__ == "__main__":
	sys.stdout.reconfigure(encoding="utf-8")
	sys.exit(main())
