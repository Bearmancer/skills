"""Cut, publish and delete made-up whole-title rips with the real tools.

Runs with: uv run test_split.py
"""

import json
import shutil
import tempfile
from pathlib import Path

import curate as C
import firstcurate as F
from namecheck import census
from testkit import encode, expect, finish, names, run

LENGTH, MARKS = 80, [0, 20, 40.2, 60]
ONE, TWO = "Brahms's Symphony No. 1 - X (1970)", "Brahms's Symphony No. 2 - X (1970)"


def works(**more):
	return [
		{"name": ONE + ".mkv", "title": ONE, "source": "A1_t00.mkv", "chapters": [1, 2], "chapterNames": ["1. Allegro", "2. Adagio"], **more},
		{"name": TWO + ".mkv", "title": TWO, "source": "A1_t00.mkv", "chapters": [3, 4], "chapterNames": ["1. Allegro: con “brio”", "2. Finale & coda"], **more},
	]


class Case:
	"""One disc: a staging folder with a whole-title rip and a clip, the original disc with scans beside it, a library."""

	def __init__(self, root, name):
		self.root = root / name
		self.stage, self.disc, self.library = self.root / "stage" / "Disc", self.root / "raw" / "Disc", self.root / "library" / "1970 - Disc"
		self.stage.mkdir(parents=True)
		shutil.copyfile(root / "A1_t00.mkv", self.stage / "A1_t00.mkv")
		shutil.copyfile(root / "clip.mkv", self.stage / "B1_t01.mkv")
		(self.stage / "tags.json").write_text("{}", encoding="utf-8")
		(self.disc / "VIDEO_TS").mkdir(parents=True)
		(self.disc / "VIDEO_TS" / "VTS_01_1.VOB").write_bytes(b"v" * 9)
		(self.disc / "Scans").mkdir()
		(self.disc / "Scans" / "front.jpg").touch()
		self.path = self.root / "manifest.json"

	def go(self, encoding="utf-8", **fields):
		base = {"folder": str(self.stage), "outputs": works(), "publishTo": str(self.library), "deleteAfterVerify": ["B1_t01.mkv"], "discSource": str(self.disc), "discTitles": [{"title": 1, "seconds": LENGTH, "files": ["A1_t00.mkv"]}, {"title": 2, "seconds": 5, "loss": "logo, approved by the owner"}]}
		self.path.write_text(json.dumps({k: v for k, v in {**base, **fields}.items() if v is not None}), encoding=encoding)
		return run("firstcurate.py", self.path)

	def untouched(self):
		return self.disc.joinpath("VIDEO_TS").is_dir() and {"A1_t00.mkv", "B1_t01.mkv", "tags.json"} <= set(names(self.stage)) and names(self.library) is None

	def rows(self):
		return [json.loads(x) for x in (self.root / "firstcurate-runlog.jsonl").read_text(encoding="utf-8").splitlines()]


def split_cases(root):
	c = Case(root, "passes")
	code, out = c.go(encoding="utf-8-sig")
	expect("a covered disc passes", code == 0 and out.rstrip().endswith("FOLDER PASS"), out)
	expect("the works and tags.json are in the library", names(c.library) == sorted([ONE + ".mkv", TWO + ".mkv", "tags.json"]))
	expect("the published names and titles are clean", census([c.library]) == [], census([c.library]))
	expect("the staging folder is gone", not c.stage.exists())
	expect("the disc is gone, the scans beside it are kept", names(c.disc) == ["Scans"])
	kinds = [r["rowType"] for r in c.rows()]
	expect("everything is proven and published before the first deletion", max(i for i, k in enumerate(kinds) if k in ("output", "published", "proven")) < min(i for i, k in enumerate(kinds) if k.endswith("-deleted")), kinds)

	c = Case(root, "hole")
	code, out = c.go(outputs=works()[:1])
	expect("a chapter in no work stops the run", code == 1 and "chapters not in any output: [3, 4]" in out, out)
	expect("a stopped run deletes, moves and publishes nothing", c.untouched())
	code, out = c.go()
	expect("the next run keeps the good work and finishes", code == 0 and "checked again, never overwritten" in out, out)

	c = Case(root, "refusals")
	outputs = works()
	for label, fields, want in [
		("a hole in the chapters", {"outputs": [{**outputs[0], "chapters": [1, 3]}]}, "count up from 1 without a hole"),
		("too few chapter names", {"outputs": [{**outputs[0], "chapterNames": ["1. Allegro"]}]}, "2 chapters but 1 chapter names"),
		("a name that is not the title", {"outputs": [{**outputs[0], "title": "Other"}]}, "name != title"),
		("a key in the name", {"outputs": [{**outputs[0], "name": "Brahms's Symphony No. 1 in C minor - X (1970).mkv", "title": "Brahms's Symphony No. 1 in C minor - X (1970)"}]}, "carries a key or nickname"),
		("two works of one name", {"outputs": [outputs[0], outputs[0]]}, "share a name"),
		("a missing source", {"outputs": [{**outputs[0], "source": "C1_t02.mkv"}]}, "source missing"),
		("a clip that is also a source", {"deleteAfterVerify": ["A1_t00.mkv"]}, "keeps or cuts"),
		("a disc folder without a disc", {"discSource": str(c.disc / "Scans")}, "not a VIDEO_TS or BDMV disc"),
		("a disc that holds the library", {"discSource": str(c.root)}, "holds or sits inside"),
		("no outputs and no note", {"outputs": []}, "no preVerifiedNote"),
		("a leftover list", {"vacuum": "v.json"}, "deleteAfterVerify"),
	]:
		code, out = c.go(**fields)
		expect(f"{label} is refused before the cut", code == 1 and want in out and "---" not in out and c.untouched(), out)

	c = Case(root, "disc titles")
	for label, rows, want in [
		("no list of the disc's titles", None, "discSource needs discTitles"),
		("a title of another length", [{"title": 1, "seconds": LENGTH + 40, "files": ["A1_t00.mkv"]}], f"{LENGTH + 40} s on the disc"),
		("a title in no file", [{"title": 1, "seconds": LENGTH, "files": ["A1_t00.mkv"]}, {"title": 2, "seconds": 70, "files": ["C1_t02.mkv"]}], "no such file: C1_t02.mkv"),
		("a source that is no title of this disc", [{"title": 1, "seconds": 5, "files": ["B1_t01.mkv"]}], "A1_t00.mkv belongs to no title"),
	]:
		code, out = c.go(discTitles=rows)
		expect(f"{label} keeps everything", code == 1 and want in out and c.untouched(), out)

	c = Case(root, "clash")
	c.library.mkdir(parents=True)
	(c.library / (TWO + ".mkv")).write_bytes(b"another film")
	code, out = c.go()
	expect("a published work is never overwritten", code == 1 and "exists with other content" in out and (c.library / (TWO + ".mkv")).read_bytes() == b"another film", out)
	expect("a refused publication deletes nothing", c.disc.joinpath("VIDEO_TS").is_dir() and (c.stage / "A1_t00.mkv").exists() and (c.stage / (TWO + ".mkv")).exists())

	c = Case(root, "cut short")
	real, F.delete_disc = F.delete_disc, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt())
	c.go(discTitles=None)
	c.path.write_text(json.dumps({**json.loads(c.path.read_text(encoding="utf-8")), "discTitles": [{"title": 1, "seconds": LENGTH, "files": ["A1_t00.mkv"]}]}), encoding="utf-8")
	F.LOG, F.WORK = c.root / "firstcurate-runlog.jsonl", c.root
	try:
		F.curate(c.path)
		expect("the made-up stop happens", False)
	except KeyboardInterrupt:
		pass
	F.delete_disc = real
	expect("stopped between two deletions", not (c.stage / "A1_t00.mkv").exists() and c.disc.joinpath("VIDEO_TS").is_dir())
	moved = c.library / (ONE + ".mkv")
	moved.rename(moved.with_suffix(".away"))
	code, out = run("firstcurate.py", c.path)
	expect("a work that went missing stops the second run", code == 1 and "missing or changed since" in out and c.disc.joinpath("VIDEO_TS").is_dir(), out)
	moved.with_suffix(".away").rename(moved)
	code, out = run("firstcurate.py", c.path)
	expect("the second run finishes the deletions", code == 0 and names(c.disc) == ["Scans"] and not c.stage.exists(), out)

	c = Case(root, "in the library")
	fields = {"publishTo": None, "deleteAfterVerify": None, "discSource": None, "discTitles": None}
	shutil.copyfile(c.stage / "A1_t00.mkv", c.root / "again.mkv")
	code, out = c.go(**fields)
	expect("without a disc or a library folder, the source alone goes", code == 0 and names(c.stage) == sorted(["B1_t01.mkv", ONE + ".mkv", TWO + ".mkv", "tags.json"]) and "left in the folder: B1_t01.mkv" in out, out)
	(c.root / "again.mkv").rename(c.stage / "A1_t00.mkv")
	C.write_title(c.stage / (ONE + ".mkv"), "Brahms's Symphony No. 1 in C minor - X (1970)", c.root)
	code, out = c.go(**{**fields, "outputs": works(), "folderRename": "1970 - Brahms"})
	expect("a renamed work whose stored title keeps the key still proves a source", code == 0 and names(c.stage.parent) == ["1970 - Brahms"], out)
	c.stage = c.stage.parent / "1970 - Brahms"
	code, out = run("firstcurate.py", c.path)
	expect("a finished run says so when it is started again", code == 0 and "done by an earlier run" in out, out)
	code, out = c.go(**{**fields, "outputs": [], "preVerifiedNote": "checked by hand", "discSource": str(c.disc), "discTitles": [{"title": 1, "seconds": LENGTH, "files": [ONE + ".mkv", TWO + ".mkv"]}]})
	expect("a disc whose works are already filed goes on its titles alone", code == 0 and names(c.disc) == ["Scans"], out)

	c = Case(root, "locked")
	with C.folder_lock(c.stage):
		code, out = c.go()
	expect("a second writer is refused", code == 1 and "another run is writing" in out and c.untouched(), out)

	flat = c.root / "flat"
	flat.mkdir()
	for n in ("VIDEO_TS.IFO", "VTS_01_1.VOB", "cover.jpg"):
		(flat / n).touch()
	expect("a flat VIDEO_TS is a disc", F.disc_refusal(c.stage, flat) is None)
	F.LOG = c.root / "flat.jsonl"
	F.delete_disc(c.stage, flat)
	expect("of a flat VIDEO_TS only the disc files go", names(flat) == ["cover.jpg"])


with tempfile.TemporaryDirectory() as tmp:
	base = Path(tmp).resolve()
	encode(base / "A1_t00.mkv", LENGTH)
	encode(base / "clip.mkv", 5)
	C.apply_chapters(base / "A1_t00.mkv", C.chapters_xml([(t, str(t)) for t in MARKS]), base)
	split_cases(base)
finish()
