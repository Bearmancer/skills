"""Cut, publish and delete made-up whole-title rips with the real tools: uv run test_cut.py"""

import json
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import firstcurate as F
import mkv as M
import proof as P
from namecheck import census
from testkit import dvd, encode, expect, finish, names, run

LENGTH, MARKS = 140, [0, 20, 68.3, 100]
ONE, TWO = "Brahms's Symphony No. 1 - X (1970).mkv", "Brahms's Symphony No. 2 - X (1970).mkv"
TALK = "Böhm interview - X (1970).mkv"
WORKS = [
	{"name": ONE, "source": "A1_t00.mkv", "chapters": [1, 2], "chapterNames": ["1. Allegro", "2. Adagio"]},
	{"name": TWO, "source": "A1_t00.mkv", "chapters": [3, 4], "chapterNames": ["1. Allegro: con “brio”", "2. Finale & coda"]},
]
STAGED = {"A1_t00.mkv", "B1_t01.mkv", "B2_t02.mkv", "tags.json"}


def tool(*args):
	subprocess.run([str(a) for a in args], check=True, capture_output=True)


class Case:
	"""One disc: a staging folder with a whole-title rip, a clip and a talk, the original disc with scans beside it, a library."""

	def __init__(self, root, name):
		self.root = root / name
		self.stage, self.disc = self.root / "stage" / "Disc", self.root / "raw" / "Disc"
		self.library, self.spoken = self.root / "library" / "1970 - Disc", self.root / "spoken" / "Extras" / "Böhm"
		self.stage.mkdir(parents=True)
		for src, to in (("rip", "A1_t00"), ("clip", "B1_t01"), ("talk", "B2_t02")):
			shutil.copyfile(root / f"{src}.mkv", self.stage / f"{to}.mkv")
		(self.stage / "tags.json").write_text("{}", encoding="utf-8")
		dvd(self.disc / "VIDEO_TS", [LENGTH, 5, 12])
		(self.disc / "Scans").mkdir()
		(self.disc / "Scans" / "front.jpg").touch()
		self.path = self.root / "manifest.json"
		self.titles = [{"title": 1, "seconds": LENGTH, "files": ["A1_t00.mkv"]}, {"title": 2, "seconds": 5, "loss": "logo, accepted by the owner"}, {"title": 3, "seconds": 12, "files": ["B2_t02.mkv"]}]
		self.fields = {
			"folder": str(self.stage),
			"outputs": WORKS,
			"publishTo": str(self.library),
			"bonuses": [{"file": "B2_t02.mkv", "name": TALK, "to": str(self.spoken)}],
			"deleteAfterVerify": ["B1_t01.mkv"],
			"discSource": str(self.disc),
			"discTitles": self.titles,
		}

	def write(self, encoding="utf-8", **more):
		self.fields = {k: v for k, v in {**self.fields, **more}.items() if v is not None}
		self.path.write_text(json.dumps(self.fields), encoding=encoding)

	def go(self, **more):
		self.write(**more)
		return run("firstcurate.py", self.path)

	def untouched(self):
		return "VIDEO_TS" in names(self.disc) and STAGED <= set(names(self.stage)) and names(self.library) is None and names(self.spoken) is None

	def rows(self):
		return P.rows(self.root / "manifest-runlog.jsonl")


def passes(root):
	c = Case(root, "passes")
	source = M.Packets(c.stage / "A1_t00.mkv")
	code, out = c.go(encoding="utf-8-sig")
	expect("a covered disc passes", code == 0 and out.rstrip().endswith("FOLDER PASS"), out)
	expect("the works and tags.json are in the library, the talk with the spoken files", names(c.library) == sorted([ONE, TWO, "tags.json"]) and names(c.spoken) == [TALK])
	expect("the published names and titles are clean", census([c.library, c.spoken]) == [], census([c.library, c.spoken]))
	expect("the staging folder is gone", not c.stage.exists())
	expect("the disc is gone, the scans beside it are kept", names(c.disc) == ["Scans"])
	kinds = [r["rowType"] for r in c.rows()]
	expect("everything is published and proven before the first deletion", max(i for i, k in enumerate(kinds) if k in ("output", "published", "proven")) < kinds.index("deleted"), kinds)
	held, shift = M.align(M.Packets(c.library / TWO), source, 0)
	at = source.video.pts[held[0][0]]
	expect("a work begins with the last keyframe before its chapter", held[0][0] in source.keys and at <= MARKS[2] and not any(at < source.video.pts[k] <= MARKS[2] for k in source.keys), at)
	marks = M.chapters(c.library / TWO)
	expect("the first mark is at zero, the next where it is in the source", marks[0][0] == 0 and abs(marks[1][0] - shift - MARKS[3]) < 0.002, (marks, shift))
	code, out = run("firstcurate.py", c.path)
	expect("a finished run says so when it is started again", code == 0 and "done by an earlier run" in out, out)
	c.stage.mkdir()
	for f in (*STAGED - {"A1_t00.mkv"},):
		shutil.copyfile(root / "clip.mkv", c.stage / f)
	shutil.copyfile(root / "clip.mkv", c.stage / "A1_t00.mkv")
	code, out = run("firstcurate.py", c.path)
	expect("a new rip under the old names is not proven by the old run", code == 1 and STAGED <= set(names(c.stage)), out)


def refusals(root):
	c = Case(root, "refusals")
	first, talk = WORKS[0], {"file": "B2_t02.mkv", "name": TALK, "to": str(c.spoken)}
	keyed = "Brahms's Symphony No. 1 in C minor - X (1970).mkv"
	shutil.copyfile(root / "clip.mkv", c.stage / ONE)
	os.link(c.stage / ONE, c.stage / "Same.mkv")
	(c.stage / ONE).unlink()
	for label, fields, want in [
		("a hole in the chapters", {"outputs": [{**first, "chapters": [1, 3]}]}, "count up from 1 without a hole"),
		("a chapter that isn't there", {"outputs": [{**first, "chapters": [4, 5]}]}, "has 4 chapters, not 5"),
		("too few chapter names", {"outputs": [{**first, "chapterNames": ["1. Allegro"]}]}, "2 chapters but 1 chapter names"),
		("a title that is not the name", {"outputs": [{**first, "title": "Other"}]}, "title and name differ"),
		("a key in the name", {"outputs": [{**first, "name": keyed}]}, "carries a key or nickname"),
		("a work under a minute", {"outputs": [{**first, "chapters": [1], "chapterNames": ["1. Allegro"]}]}, "under a minute"),
		("two works of one name", {"outputs": [first, {**WORKS[1], "name": ONE.upper().replace(".MKV", ".mkv")}]}, "two files would be"),
		("a missing source", {"outputs": [{**first, "source": "C1_t02.mkv"}]}, "source missing"),
		("a source that is a work", {"outputs": [{**first, "name": "A1_t00.mkv"}]}, "a source and a work at once"),
		("a clip that is a source", {"deleteAfterVerify": ["a1_t00.MKV"]}, "has another part"),
		("a clip that is a bonus", {"deleteAfterVerify": ["B2_t02.mkv"]}, "has another part"),
		("a clip that isn't there", {"deleteAfterVerify": ["C9_t09.mkv"]}, "missing: C9_t09.mkv"),
		("a path as a clip", {"deleteAfterVerify": ["../Disc/A1_t00.mkv"]}, "not a plain file name"),
		("a path as a source", {"outputs": [{**first, "source": "./A1_t00.mkv"}]}, "not a plain file name"),
		("a name that Windows shortens", {"deleteAfterVerify": ["A1_t00.mkv "]}, "not a plain file name"),
		("a bonus without a place", {"bonuses": [{**talk, "to": None}]}, "needs to"),
		("a bonus that isn't there", {"bonuses": [{**talk, "file": "C9_t09.mkv"}]}, "missing: C9_t09.mkv"),
		("the folder itself as the library", {"publishTo": str(c.stage)}, "the folder itself"),
		("a way round to the folder itself", {"publishTo": str(c.stage.parent / "x" / ".." / "Disc")}, "the folder itself"),
		("a disc folder without a disc", {"discSource": str(c.disc / "Scans")}, "no VIDEO_TS, BDMV"),
		("a disc that isn't there", {"discSource": str(c.disc / "Nope")}, "it isn't there"),
		("no outputs and no note", {"outputs": []}, "preVerifiedNote"),
		("an old field", {"moves": []}, "unknown field moves: use bonuses"),
		("a fault accepted without a reason", {"acceptedFaults": {"A1_t00.mkv": True}}, "needs a reason"),
		("a loss without a reason", {"losses": [{"source": "A1_t00.mkv", "from": 0, "to": 9}]}, "needs source, from, to and why"),
	]:
		was = dict(c.fields)
		code, out = c.go(**fields)
		c.fields = was
		expect(f"{label} is refused before anything is read", code == 1 and want in out and "manifest refused" in out and c.untouched(), out)

	one, two, three = c.titles
	for label, rows, want in [
		("no list of the disc's titles", None, "disc title 1 (0:02:20.0) is not in discTitles"),
		("a title that the list leaves out", [one, three], "disc title 2 (0:00:05.0) is not in discTitles"),
		("a title that the disc doesn't have", [*c.titles, {"title": 4, "seconds": 3, "loss": "x"}], "disc title 4 is not on the disc"),
		("another length than the disc states", [{**one, "seconds": 100}, two, three], "lasts 140.0 s, not 100"),
		("a loss without a word on who accepted it", [one, {**two, "loss": True}, three], "disc title 2: needs files, or a loss"),
		("one file for two titles", [one, {"title": 2, "seconds": 5, "files": ["B2_t02.mkv"]}, three], "stands for disc titles 2 and 3"),
		("a title that only a deleted clip holds", [one, {"title": 2, "seconds": 5, "files": ["b1_t01.mkv"]}, three], "a title that goes is a loss"),
		("a title in the disc's own files", [one, {"title": 2, "seconds": 5, "files": [str(c.disc / "VIDEO_TS" / "VTS_01_1.VOB")]}, three], "neither there nor on the disc"),
		("a title that is no copy of another", [one, {"title": 2, "seconds": 5, "same": 1}, three], "is not the same title"),
		("a source that is no title of this disc", [{**one, "files": ["C.mkv"]}, two, three], "A1_t00.mkv belongs to no title"),
	]:
		was = dict(c.fields)
		code, out = c.go(discTitles=rows)
		c.fields = was
		expect(f"{label} is refused", code == 1 and want in out and c.untouched(), out)
	with P.lock([c.stage]):
		code, out = c.go()
	expect("a second writer is refused", code == 1 and "another run is writing" in out and c.untouched(), out)
	with P.lock([c.library]):
		code, out = c.go()
	expect("a second writer in the library folder is refused", code == 1 and "another run is writing" in out and c.untouched(), out)


def unproven(root):
	c = Case(root, "hole")
	code, out = c.go(outputs=WORKS[:1])
	expect("a chapter in no work stops the run", code == 1 and "(chapters 3, 4) is in no work" in out, out)
	expect("a stopped run deletes and publishes nothing", c.untouched())
	code, out = c.go(losses=[{"source": "A1_t00.mkv", "from": 68, "to": LENGTH, "why": "no music, accepted by the owner"}])
	expect("an accepted loss of that part passes, and the good work was kept", code == 0 and "checked again, never overwritten" in out and names(c.library) == [ONE, "tags.json"], out)

	def bad(label, want, change, **fields):
		c = Case(root, label)
		change(c)
		code, out = c.go(**fields)
		expect(f"{label} keeps everything", code == 1 and want in out and "VIDEO_TS" in names(c.disc) and "A1_t00.mkv" in names(c.stage) and names(c.library) is None, out)
		return c

	def shorten(name, share):
		def change(c):
			os.truncate(c.stage / name, int((c.stage / name).stat().st_size * share))

		return change

	def damage(name):
		def change(c):
			with (c.stage / name).open("r+b") as f:
				f.seek(int((c.stage / name).stat().st_size * 0.4))
				f.write(b"\0" * 60000)

		return change

	def made(*args, name=ONE):
		def change(c):
			tool("ffmpeg", "-y", "-v", "error", "-i", c.stage / "A1_t00.mkv", *args, "-map_chapters", "-1", "-c", "copy", c.stage / name)
			label(c)

		return change

	def label(c):
		M.write_chapters(c.stage / ONE, [(0, "1. Allegro"), (20, "2. Adagio")])
		M.write_title(c.stage / ONE, ONE.removesuffix(".mkv"))

	def scratched():
		c = bad("a damaged rip", "decode errors", damage("A1_t00.mkv"))
		code, out = c.go(acceptedFaults={"A1_t00.mkv": "the disc is scratched, accepted by the owner"})
		expect("a damaged rip that the user accepts goes through", code == 0, out)

	with ThreadPoolExecutor() as pool:
		for job in [
			pool.submit(scratched),
			pool.submit(bad, "a rip that stops early", "its last packet ends at", shorten("A1_t00.mkv", 0.97)),
			pool.submit(bad, "a bonus title that stops early", "B2_t02.mkv: its header says", shorten("B2_t02.mkv", 0.6)),
			pool.submit(bad, "a title of another length", "disc title 3 lasts 12 s, its files 5", lambda c: shutil.copyfile(root / "clip.mkv", c.stage / "B2_t02.mkv")),
			pool.submit(bad, "a work that is there and ends early", "is in no work", made("-t", "66")),
			pool.submit(bad, "a work that is there and holds another part", "it holds 0:00:", made("-ss", "45", "-t", "70")),
			pool.submit(bad, "a work that is there without its sound", "its tracks are", made("-t", "69", "-map", "0:v")),
			pool.submit(bad, "a work that is there and was made from something else", "no piece of the source", lambda c: (encode(c.stage / ONE, 69, 300), label(c))),
			pool.submit(bad, "a work that is there and is damaged", "no piece of the source", lambda c: (made("-t", "69")(c), damage(ONE)(c))),
		]:
			job.result()

	c = Case(root, "clash")
	c.library.mkdir(parents=True)
	(c.library / TWO).write_bytes(b"another film")
	code, out = c.go()
	expect("a published work is never overwritten", code == 1 and "exists with other content" in out and (c.library / TWO).read_bytes() == b"another film", out)
	expect("a refused publication deletes nothing", "VIDEO_TS" in names(c.disc) and STAGED | {ONE, TWO} <= set(names(c.stage)))


def stopped(root):
	c = Case(root, "stopped")
	c.write()
	real, count = P.emit, 0

	def emit(log, row):
		real(log, row)
		if row["rowType"] == "deleted":
			raise KeyboardInterrupt

	P.emit = emit
	try:
		while not c.rows() or c.rows()[-1]["rowType"] != "finished":
			count += 1
			try:
				F.curate(c.path)
			except KeyboardInterrupt:
				if count == 2:
					# The source is gone, the disc is still there.
					work = c.library / ONE
					whole = work.read_bytes()
					work.write_bytes(b"\0" * len(whole))
					code, out = run("firstcurate.py", c.path)
					expect("a published work that was damaged since stops the next run", code == 1 and "missing or changed since" in out and "VIDEO_TS" in names(c.disc), out)
					work.write_bytes(whole)
					extra = c.disc / "VIDEO_TS" / "VTS_09_1.VOB"
					extra.write_bytes(b"new")
					code, out = run("firstcurate.py", c.path)
					expect("a file that is new on the disc stops the next run", code == 1 and "new or changed since the proof" in out and extra.exists(), out)
					extra.unlink()
			if count > 20:
				break
	finally:
		P.emit = real
	expect("a run that stops after every deletion still ends", 6 < count < 20 and not c.stage.exists() and names(c.disc) == ["Scans"] and names(c.library) == sorted([ONE, TWO, "tags.json"]) and names(c.spoken) == [TALK], count)

	c = Case(root, "edited")
	c.write(discTitles=None, discSource=None, deleteAfterVerify=None)
	real = F.prove_source

	def prove(*args):
		c.write(deleteAfterVerify=["B1_t01.mkv"])
		return real(*args)

	F.prove_source = prove
	try:
		F.curate(c.path)
	finally:
		F.prove_source = real
	expect("a manifest that is edited during the run is not what was proven", P.state(c.root / "manifest-runlog.jsonl", P.sha256(c.path)) == ("new", None) and "B1_t01.mkv" in names(c.stage))


def in_the_library(root):
	c = Case(root, "library")
	alone = {"publishTo": None, "bonuses": None, "deleteAfterVerify": None, "discSource": None, "discTitles": None}
	code, out = c.go(**alone)
	expect("without a disc or a library folder, the source alone goes", code == 0 and names(c.stage) == sorted([*STAGED - {"A1_t00.mkv"}, ONE, TWO]), out)
	shutil.copyfile(root / "rip.mkv", c.stage / "A1_t00.mkv")
	M.write_title(c.stage / ONE, "Brahms's Symphony No. 1 in C minor - X (1970)")
	code, out = c.go(acceptedFaults={})
	expect("a renamed work whose stored title keeps the key still proves a source", code == 0 and "A1_t00.mkv" not in names(c.stage), out)
	code, out = c.go(outputs=[], preVerifiedNote="checked by hand", discSource=str(c.disc), discTitles=[{**c.titles[0], "files": [ONE, TWO]}, c.titles[1], {**c.titles[2], "files": [str(c.stage / "B2_t02.mkv")]}])
	expect("a full path into the folder is refused", code == 1 and "neither there nor on the disc" in out, out)
	code, out = c.go(discTitles=[{**c.titles[0], "files": [ONE, TWO]}, *c.titles[1:]])
	expect("a disc whose works are already filed goes on its titles alone", code == 0 and names(c.disc) == ["Scans"] and {ONE, TWO, "B2_t02.mkv"} <= set(names(c.stage)), out)


def other_sources(root):
	"""A Blu-ray rip with a second sound track and subtitles, whose clock starts late."""
	folder = root / "bluray"
	folder.mkdir()
	encode(root / "h.mkv", LENGTH, codec="bluray")
	(root / "s.srt").write_text("1\n00:00:01,000 --> 00:00:03,000\nhello\n\n2\n00:01:25,000 --> 00:01:28,000\nthere\n", encoding="utf-8")
	late = ["--sync", "0:3700", "--sync", "1:3650"]
	tool("mkvmerge", "-o", folder / "A1_t00.mkv", *late, root / "h.mkv", "--no-video", "--sync", "1:3700", root / "rip.mkv", root / "s.srt")
	M.write_chapters(folder / "A1_t00.mkv", [(t + 3.7 if t else 0, str(t)) for t in MARKS])
	path = root / "bluray.json"
	path.write_text(json.dumps({"folder": str(folder), "outputs": WORKS}), encoding="utf-8")
	code, out = run("firstcurate.py", path)
	expect("a Blu-ray rip with more tracks and a late clock is cut without a loss", code == 0 and names(folder) == [ONE, TWO], out)
	expect("each work has every track, one without a line in it too", [len(M.Packets(folder / n).codecs) for n in (ONE, TWO)] == [4, 4])


with tempfile.TemporaryDirectory() as tmp:
	base = Path(tmp).resolve()
	encode(base / "rip.mkv", LENGTH)
	encode(base / "clip.mkv", 5, 300)
	encode(base / "talk.mkv", 12, 200)
	M.write_chapters(base / "rip.mkv", [(t, str(t)) for t in MARKS])
	# As MakeMKV writes them, with the chapters at the front.
	tool("mkvmerge", "-o", base / "front.mkv", base / "rip.mkv")
	(base / "front.mkv").replace(base / "rip.mkv")
	with ThreadPoolExecutor() as pool:
		for job in [pool.submit(part, base) for part in (passes, refusals, unproven, stopped, in_the_library, other_sources)]:
			job.result()
finish()
