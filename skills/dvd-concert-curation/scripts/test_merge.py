"""Plan, merge, re-cut, publish and delete made-up movement rips with the real tools.

Runs with: uv run test_merge.py
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import curate as C
from namecheck import census
from testkit import encode, expect, finish, names, run


def chapter(n, kind="music", work='Symphony No. 5 in C minor, Op. 67 "Fate"', movement="", number="", **more):
	return {"chapter": n, "kind": kind, "composer_display": "Ludwig van Beethoven", "work": work, "movement": movement, "movement_number": number, "conductor": "X", "orchestra": "Y", "performance_year": 1970, "seconds": 20, "confidence": "high", **more}


def merge_cases(root):
	def folder(name):
		d = root / name
		d.mkdir()
		for i, src in ((1, "clip20a"), (2, "clip20b"), (3, "clip")):
			shutil.copyfile(root / f"{src}.mkv", d / f"T00-0{i} - part.mkv")
		shutil.copyfile(root / "clip.mkv", d / "T00-04 - trailer.mkv")
		shutil.copyfile(root / "clip.mkv", d / "title 01.mkv")
		body = {"titles": [{"title_file": "title 00.mkv", "chapters": [chapter(1, movement="Allegro con brio", number="1"), chapter(2, movement="Andante", number="2"), chapter(3, "applause", work="", seconds=5), chapter(4, "trailer", work="", seconds=5)]}]}
		(d / "tags.json").write_text(json.dumps(body), encoding="utf-8")
		return d

	name = "Beethoven's Symphony No. 5, Op. 67 - X and Y (1970).mkv"
	d, plan, library = folder("merge"), root / "plan.json", root / "merged library"
	code, out = run("curate.py", "plan", d, "--out", plan, "--publish-to", library)
	planned = json.loads(plan.read_text(encoding="utf-8"))
	expect("the plan names the work without key and nickname", code == 0 and [o["outputName"] for o in planned["outputs"]] == [name], out)
	before = names(d)
	stage = root / "staging" / "Disc"
	common = ("curate.py", "merge", d, "--manifest", plan, "--out-dir", stage, "--approved-by", "test")
	code, out = run(*common)
	expect("a merge without --delete-sources deletes nothing", code == 0 and names(d) == before and names(stage) == [name], out)
	expect("chapters are named, applause included", C.chapter_titles(stage / name) == ["1. Allegro con brio", "2. Andante", "Applause"])
	expect("the first chapter starts at zero", C.title_atoms(stage / name)[0]["start"] == 0)
	code, out = run("curate.py", "verify", d, "--manifest", plan, "--out-dir", stage)
	expect("verify passes and changes nothing", code == 0 and names(d) == before and names(stage) == [name], out)

	real, C.delete_files = C.delete_files, lambda paths, *a: (real(list(paths)[:1], *a), (_ for _ in ()).throw(KeyboardInterrupt()))
	argv, sys.argv = sys.argv, [*map(str, common), "--delete-sources"]
	try:
		C.main()
		expect("the made-up stop happens", False)
	except KeyboardInterrupt:
		pass
	finally:
		C.delete_files, sys.argv = real, argv
	expect("stopped after one deletion", "T00-01 - part.mkv" not in names(d) and "T00-02 - part.mkv" in names(d))
	code, out = run(*common, "--delete-sources")
	expect("the second run finishes the deletions", code == 0 and names(d) == ["T00-04 - trailer.mkv", "tags.json", "title 01.mkv"] and not stage.exists() and "left in the folder: T00-04 - trailer.mkv" in out, out)
	expect("the merged work is in the library", names(library) == [name, "tags.json"] and census([library]) == [], census([library]))

	d, plan = folder("failing"), root / "plan2.json"
	run("curate.py", "plan", d, "--out", plan)
	encode(d / name, 5)
	code, out = run("curate.py", "merge", d, "--manifest", plan, "--out-dir", d, "--approved-by", "test", "--delete-sources")
	expect("a work that fails its checks keeps every source", code == 1 and "T00-01 - part.mkv" in names(d) and "FOLDER FAIL" in out, out)

	d, plan, plan_b, cut = folder("recut"), root / "plan3.json", root / "plan3b.json", root / "recut out"
	subprocess.run(["mkvmerge", "-q", "-o", str(d / "title 00.mkv"), *[x for i in (1, 2, 3, 4) for x in (["+"] if i > 1 else []) + [str(next(d.glob(f"T00-0{i}*")))]]], check=False)
	body = json.loads((d / "tags.json").read_text(encoding="utf-8"))
	starts, at = [], 0.0
	for i, c in enumerate(body["titles"][0]["chapters"], 1):
		starts.append((at, str(i)))
		c["seconds"] = C.probe_header(next(d.glob(f"T00-0{i}*")))["seconds"]
		at += c["seconds"]
	(d / "tags.json").write_text(json.dumps(body), encoding="utf-8")
	C.apply_chapters(d / "title 00.mkv", C.chapters_xml(starts), root)
	run("curate.py", "plan", d, "--out", plan)
	run("curate.py", "merge", d, "--manifest", plan, "--out-dir", d, "--approved-by", "test")
	code, out = run("curate.py", "plan", d, "--strategy", "b", "--manifest", plan, "--out", plan_b)
	expect("strategy B plans from the kept title rip", code == 0, out)
	code, out = run("curate.py", "merge", d, "--manifest", plan_b, "--out-dir", cut, "--approved-by", "test")
	expect("strategy B cuts the same work", code == 0 and name in names(cut), out)
	code, out = run("curate.py", "merge", d, "--manifest", plan_b, "--out-dir", cut, "--approved-by", "test", "--delete-sources")
	expect("strategy B never deletes", code == 1 and "not for strategy B" in out, out)

	flat = root / "flat publish"
	code, out = run("curate.py", "publish", cut, "--to", flat)
	expect("publish copies the works", code == 0 and names(flat) == [name] and C.sha256(flat / name) == C.sha256(cut / name), out)


def small_cases():
	for display, want in [("Johann Strauss II", "Strauss's"), ("Ludwig van Beethoven", "Beethoven's"), ("Sammy Davis, Jr.", "Davis's")]:
		expect(f"surname of {display}", C.possessive({"composer_display": display}) == want, C.possessive({"composer_display": display}))


with tempfile.TemporaryDirectory() as tmp:
	base = Path(tmp).resolve()
	encode(base / "clip.mkv", 5)
	encode(base / "clip20a.mkv", 20, 300)
	encode(base / "clip20b.mkv", 20, 600)
	small_cases()
	merge_cases(base)
finish()
