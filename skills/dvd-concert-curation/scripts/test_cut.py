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
CLIP = {"file": "B1_t01.mkv", "seconds": 5, "why": "the logo, title 2; the owner"}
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
			"clips": [CLIP],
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
	tool("ffmpeg", "-y", "-v", "error", "-i", root / "clip.mkv", "-map", "0:v", "-c", "copy", c.stage / "copy.mp4")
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
		("a clip that is a source", {"clips": [{**CLIP, "file": "a1_t00.MKV"}]}, "has another part"),
		("a clip that is a bonus", {"clips": [{**CLIP, "file": "B2_t02.mkv"}]}, "has another part"),
		("a clip that isn't there", {"clips": [{**CLIP, "file": "C9_t09.mkv"}]}, "missing: C9_t09.mkv"),
		("a path as a clip", {"clips": [{**CLIP, "file": "../Disc/A1_t00.mkv"}]}, "not a plain file name"),
		("a clip of another length", {"clips": [{**CLIP, "seconds": 9}]}, "lasts 5.0 s, not 9"),
		("a clip without a word on why it goes", {"clips": [{**CLIP, "why": "pending"}]}, "has to be a film, with its seconds and why"),
		("a clip of another kind and length", {"clips": [{**CLIP, "file": "copy.mp4", "seconds": 9}]}, "copy.mp4 lasts 5.0 s, not 9"),
		("a clip that is no film", {"clips": [{**CLIP, "file": "tags.json"}]}, "has to be a film"),
		("a path as a source", {"outputs": [{**first, "source": "./A1_t00.mkv"}]}, "not a plain file name"),
		("a name that Windows shortens", {"clips": [{**CLIP, "file": "A1_t00.mkv "}]}, "not a plain file name"),
		("a bonus without a place", {"bonuses": [{**talk, "to": None}]}, "needs to"),
		("a bonus that isn't there", {"bonuses": [{**talk, "file": "C9_t09.mkv"}]}, "missing: C9_t09.mkv"),
		("the folder itself as the library", {"publishTo": str(c.stage)}, "the folder itself"),
		("a way round to the folder itself", {"publishTo": str(c.stage.parent / "x" / ".." / "Disc")}, "the folder itself"),
		("a disc folder without a disc", {"discSource": str(c.disc / "Scans")}, "no VIDEO_TS, BDMV"),
		("a list of titles without a disc", {"discSource": None}, "discTitles without discSource"),
		("a disc that isn't there", {"discSource": str(c.disc / "Nope")}, "it isn't there"),
		("no outputs and no note", {"outputs": []}, "preVerifiedNote"),
		("a note that is a question", {"outputs": [], "preVerifiedNote": "checked?"}, "preVerifiedNote"),
		("an old field", {"moves": []}, "unknown field moves: use bonuses"),
		("the old list of clips", {"deleteAfterVerify": ["B1_t01.mkv"]}, "unknown field deleteAfterVerify: use clips"),
		("a length that is no number", {"clips": [{**CLIP, "seconds": float("nan")}]}, "NaN is no number"),
		("a fault accepted without a reason", {"acceptedFaults": {"A1_t00.mkv": True}}, "with a text that says what it is"),
		("a fault accepted for a file of another disc", {"acceptedFaults": {"C1_t02.mkv": "scratched, the owner"}}, "has to be a file or disc of this manifest"),
		("a loss without a reason", {"losses": [{"source": "A1_t00.mkv", "from": 0, "to": 9}]}, "needs source, from, to and why"),
		("a loss that is still a question", {"losses": [{"source": "A1_t00.mkv", "from": 0, "to": 9, "why": "applause?"}]}, "needs source, from, to and why"),
		("a loss that takes a chapter it doesn't name", {"losses": [{"source": "A1_t00.mkv", "from": 60, "to": 80, "why": "black; the owner"}]}, "takes chapters [3]: name them"),
	]:
		was = dict(c.fields)
		code, out = c.go(**fields)
		c.fields = was
		expect(f"{label} is refused before anything is read", code == 1 and want in out and "nothing changed" in out and "reading" not in out and c.untouched(), out)

	one, two, three = c.titles
	for label, rows, want in [
		("no list of the disc's titles", None, "disc title 1 (0:02:20.0) is not in discTitles"),
		("a title that the list leaves out", [one, three], "disc title 2 (0:00:05.0) is not in discTitles"),
		("a title that the disc doesn't have", [*c.titles, {"title": 4, "seconds": 3, "loss": "x"}], "disc title 4 is not on the disc"),
		("another length than the disc states", [{**one, "seconds": 100}, two, three], "lasts 140.0 s, not 100"),
		("a title twice", [*c.titles, three], "disc title 3: each needs its own number"),
		("a title without a length", [one, {**two, "seconds": None}, three], "disc title 2: each needs its own number and its seconds"),
		("a title that is short without a reason", [{**one, "short": "why?"}, two, three], "disc title 1: needs files, or a loss"),
		("a loss without a word on who accepted it", [one, {**two, "loss": True}, three], "disc title 2: needs files, or a loss"),
		("one file for two titles", [one, {"title": 2, "seconds": 5, "files": ["B2_t02.mkv"]}, three], "stands for disc titles 2 and 3"),
		("a title that only a deleted clip holds", [one, {"title": 2, "seconds": 5, "files": ["b1_t01.mkv"]}, three], "a title that goes is a loss"),
		("a title in the disc's own files", [one, {"title": 2, "seconds": 5, "files": [str(c.disc / "VIDEO_TS" / "VTS_01_1.VOB")]}, three], "neither there nor on the disc"),
		("a source that is no title of this disc", [{**one, "files": ["C.mkv"]}, two, three], "A1_t00.mkv belongs to no title"),
	]:
		was = dict(c.fields)
		code, out = c.go(discTitles=rows)
		c.fields = was
		expect(f"{label} is refused", code == 1 and want in out and c.untouched(), out)

	def disc(label, want, *lengths, change=lambda c: None, **more):
		shutil.rmtree(c.disc / "VIDEO_TS")
		dvd(c.disc / "VIDEO_TS", lengths, **more)
		change(c)
		code, out = c.go()
		expect(f"{label} is refused", code == 1 and want in out and c.untouched(), out)

	both = [(0, 99)], [(100, 199)], [(200, 299)]
	disc("a row for a title that only repeats another", "disc title 3 only plays what is in title 1: leave it out", LENGTH, 5, LENGTH, cells=[both[0], both[1], both[0]])
	disc("a title table that can't be read", "can't be read", LENGTH, 5, 12, change=lambda c: (c.disc / "VIDEO_TS" / "VTS_01_0.IFO").write_bytes(b"x"))
	disc("film on the disc that no title plays", "holds what is in no title: VTS_02", LENGTH, 5, 12, change=lambda c: (c.disc / "VIDEO_TS" / "VTS_02_1.VOB").touch())
	(c.disc / "VIDEO_TS" / "VTS_02_1.VOB").unlink()

	def errors(**fields):
		return "; ".join(F.errors(F.Job({k: v for k, v in {**c.fields, **fields}.items() if v is not None}), c.root / "x.jsonl"))

	shutil.rmtree(c.disc / "VIDEO_TS")
	dvd(c.disc / "VIDEO_TS", [LENGTH, 5, 12])
	expect("the manifest is right again", not errors(), errors())
	(c.stage / "tags.json").rename(c.root / "tags.json")
	expect("a library folder needs its tags.json", "no tags.json" in errors(), errors())
	(c.root / "tags.json").rename(c.stage / "tags.json")
	real, P.STAGING = P.STAGING, c.root / "stage"
	try:
		expect("works never stay in staging", "stay in staging" in errors(publishTo=None, outputs=WORKS) and not errors(), errors(publishTo=None))
	finally:
		P.STAGING = real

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
	code, out = c.go(losses=[{"source": "A1_t00.mkv", "from": 68, "to": LENGTH, "chapters": [3, 4], "why": "no music, accepted by the owner"}])
	expect("what is given up is printed as it is", "GIVEN UP: A1_t00.mkv: video 0:01:08.3 to 0:02:20.0 (chapters 3, 4)" in out, out)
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

	def gap(name, a, b, *tracks):
		"""Leave out what lies between two times, as a rip over a scratch may."""

		def change(c):
			old = (c.stage / name).replace(c.root / "whole.mkv")
			drop = [x for t in tracks for x in (f"-bsf:{t}", f"noise=drop=gte(pts*tb\\,{a})*lt(pts*tb\\,{b})")]
			tool("ffmpeg", "-y", "-v", "error", "-i", old, "-map", "0", "-c", "copy", *drop, c.stage / name)

		return change

	def altered(*args):
		"""The works of a good run, one of them changed with mkvmerge or mkvpropedit."""

		def change(c):
			cut = c.root / "cut.json"
			cut.write_text(json.dumps({"folder": str(c.stage), "outputs": WORKS}), encoding="utf-8")
			run("firstcurate.py", cut)
			shutil.copyfile(root / "rip.mkv", c.stage / "A1_t00.mkv")
			if args[0] == "mkvmerge":
				old = (c.stage / ONE).rename(c.root / "old.mkv")
				tool("mkvmerge", "-o", c.stage / ONE, *args[1:], old)
			else:
				tool("mkvpropedit", c.stage / ONE, *args[1:])

		return change

	def made(*args, name=ONE):
		def change(c):
			tool("ffmpeg", "-y", "-v", "error", "-i", c.stage / "A1_t00.mkv", *args, "-map_chapters", "-1", "-c", "copy", c.stage / name)
			label(c)

		return change

	def label(c):
		M.write_chapters(c.stage / ONE, [(0, "1. Allegro"), (20, "2. Adagio")])
		M.write_title(c.stage / ONE, ONE.removesuffix(".mkv"))

	def no_table():
		c = bad("a disc whose title table is damaged", "show the user your own list", lambda c: (c.disc / "VIDEO_TS" / "VTS_01_0.IFO").write_bytes(b"x"))
		reason = "its table is damaged, titles read by MakeMKV; the owner"
		code, out = c.go(acceptedFaults={"Disc": reason}, discTitles=[{**c.titles[0], "seconds": 200}, *c.titles[1:]])
		expect("without a table the list itself has to fit", code == 1 and "disc title 1 lasts 200.0 s, its files 140.0 s" in out and "VIDEO_TS" in names(c.disc), out)
		code, out = c.go(discTitles=c.titles)
		expect("a list that the user accepts stands in for a damaged table", code == 0, out)

	def changed():
		c = Case(root, "changed")
		c.write()
		real = F.prove_titles

		def prove(*args):
			with (c.stage / TWO).open("ab") as f:
				f.write(b"x")
			return real(*args)

		F.prove_titles = prove
		try:
			F.curate(c.path)
			expect("a work that changes after its check stops the run", False)
		except SystemExit as e:
			expect("a work that changes after its check stops the run", "changed since it was checked" in str(e) and c.untouched(), e)
		finally:
			F.prove_titles = real

	def early_yes():
		c = Case(root, "early yes")
		gap("A1_t00.mkv", 80, 90, "v", "a")(c)
		c.go()
		shutil.copyfile(root / "rip.mkv", c.stage / "A1_t00.mkv")
		gap("A1_t00.mkv", 40, 50, "v", "a")(c)
		reason = {"A1_t00.mkv": "a scratch at the start; the owner"}
		code, out = c.go(acceptedFaults=reason)
		expect("a yes from before the finding, to another gap, stops the run", code == 1 and "no video from 0:00:40" in out and "given before a run had found this" in out and c.untouched(), out)
		code, out = c.go(acceptedFaults=reason, discTitles=[{**c.titles[0], "short": "pending"}, *c.titles[1:]])
		expect("a reason that is a question is refused", code == 1 and "disc title 1: needs files, or a loss" in out, out)
		code, out = c.go(discTitles=c.titles)
		expect("the same yes after it goes through", code == 0 and "ACCEPTED: A1_t00.mkv: no video from 0:00:40" in out, out)

	def doubled():
		c = Case(root, "doubled")
		shutil.rmtree(c.disc / "VIDEO_TS")
		dvd(c.disc / "VIDEO_TS", [LENGTH, 12, 12])
		tool("mkvmerge", "-o", c.stage / "B3_t03.mkv", c.stage / "B2_t02.mkv")
		code, out = c.go(discTitles=[c.titles[0], {"title": 2, "seconds": 12, "files": ["B3_t03.mkv"]}, c.titles[2]])
		expect("one film under two names stands for one title", code == 1 and "B3_t03.mkv and B2_t02.mkv hold the same film" in out and c.untouched(), out)

	def scratched():
		c = bad("a damaged rip", "decode errors", damage("A1_t00.mkv"))
		code, out = c.go(acceptedFaults={"A1_t00.mkv": "the disc is scratched, accepted by the owner"})
		expect("a damaged rip that the user accepts goes through", code == 0, out)

	def other_disc(label, want, *lengths, **more):
		"""The rip is as good as it was, but the disc has more. A reason lets it through."""

		def change(c):
			shutil.rmtree(c.disc / "VIDEO_TS")
			dvd(c.disc / "VIDEO_TS", lengths, **more)

		rows = [{"title": 1, "seconds": lengths[0], "files": ["A1_t00.mkv"], "short": "the same in the other; the owner"}, {"title": 2, "seconds": 5, "loss": "logo; the owner"}, {"title": 3, "seconds": 12, "files": ["B2_t02.mkv"], "short": "the same; the owner"}]
		c = bad(label, want, change, discTitles=[{k: v for k, v in row.items() if k != "short"} for row in rows])
		code, out = c.go(discTitles=rows)
		expect(f"{label} goes through with a reason", code == 0 and "ACCEPTED: disc title 1" in out, out)

	with ThreadPoolExecutor() as pool:
		for job in [
			pool.submit(scratched),
			pool.submit(no_table),
			pool.submit(bad, "a rip that stops early", "its last packet ends at", shorten("A1_t00.mkv", 0.97)),
			pool.submit(bad, "a bonus title that stops early", "B2_t02.mkv: its header says", shorten("B2_t02.mkv", 0.6)),
			pool.submit(bad, "a title of another length", "disc title 3 lasts 12.0 s, its files 5", lambda c: shutil.copyfile(root / "clip.mkv", c.stage / "B2_t02.mkv")),
			pool.submit(bad, "a rip with a hole", "no video from 0:00:40", gap("A1_t00.mkv", 40, 50, "v", "a")),
			pool.submit(bad, "a rip that loses its sound for a while", "no audio from 0:00:30", gap("A1_t00.mkv", 30, 33, "a")),
			pool.submit(bad, "a bonus title with a hole", "B2_t02.mkv: no audio from 0:00:0", gap("B2_t02.mkv", 4, 8, "a")),
			pool.submit(bad, "a work that is there with its sound beside the picture", "its audio lies +0.10 s beside its picture", altered("mkvmerge", "--sync", "1:100")),
			pool.submit(bad, "a work that is there in another shape", "set up otherwise", altered("mkvpropedit", "--edit", "track:v1", "--set", "display-width=300")),
			pool.submit(bad, "a work that is there with a mark in the wrong place", "chapters start at", lambda c: (altered("mkvpropedit", "--edit", "info", "--set", "muxing-application=x")(c), M.write_chapters(c.stage / ONE, [(0, "1. Allegro"), (35, "2. Adagio")]))),
			pool.submit(other_disc, "a title that lasts longer than its rip", "lasts 143.0 s, its files 140", 143, 5, 12),
			pool.submit(other_disc, "a title of two angles", "lasts 280.0 s in 2 angles, its files 140", LENGTH, 5, 12, angles=2),
			pool.submit(other_disc, "a title with a sound track that wasn't ripped", "has 2 sound tracks, its files 1", LENGTH, 5, 12, sound=2),
			pool.submit(other_disc, "a title whose subtitles weren't ripped", "has 2 subtitles, its files 0", LENGTH, 5, 12, subtitles=[2, 0, 0]),
			pool.submit(other_disc, "a title that lasts shorter than its rip", "lasts 130.0 s, its files 140", 130, 5, 12),
			pool.submit(early_yes),
			pool.submit(doubled),
			pool.submit(bad, "a work that is there and ends early", "is in no work", made("-t", "66")),
			pool.submit(bad, "a work that is there and holds another part", "it holds 0:00:", made("-ss", "45", "-t", "70")),
			pool.submit(bad, "a work that is there without four seconds of its middle", "isn't there", altered("mkvmerge", "--split", "parts:00:00:00-00:00:40,+00:00:44-00:01:08")),
			pool.submit(bad, "a work that is there without its sound", "its tracks are", made("-t", "69", "-map", "0:v")),
			pool.submit(bad, "a work that is there and was made from something else", "no piece of the source", lambda c: (encode(c.stage / ONE, 69, 300), label(c))),
			pool.submit(bad, "a work that is there and is damaged", "no piece of the source", lambda c: (made("-t", "69")(c), damage(ONE)(c))),
		]:
			job.result()

	changed()
	c = bad("a loss that ends too early", "0:01:08.3 to 0:02:20.0 (chapters 3, 4) is in no work", lambda c: None, outputs=WORKS[:1], losses=[{"source": "A1_t00.mkv", "from": 68, "to": 120, "chapters": [3, 4], "why": "no music; the owner"}])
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

	c = Case(root, "stays")
	c.write(publishTo=None, bonuses=None, clips=None, discTitles=[{**c.titles[0]}, c.titles[1], {**c.titles[2], "files": ["B2_t02.mkv"]}])
	P.emit = emit
	try:
		F.curate(c.path)
	except KeyboardInterrupt:
		pass
	finally:
		P.emit = real
	os.truncate(c.stage / "B2_t02.mkv", 9)
	code, out = run("firstcurate.py", c.path)
	expect("a file that stays where it is and was damaged since stops the next run", code == 1 and "missing or changed since" in out and "VIDEO_TS" in names(c.disc), out)

	c = Case(root, "edited")
	c.write(discTitles=None, discSource=None, clips=None)
	real = F.prove_source

	def prove(*args):
		c.write(clips=[CLIP])
		return real(*args)

	F.prove_source = prove
	try:
		F.curate(c.path)
	finally:
		F.prove_source = real
	expect("a manifest that is edited during the run is not what was proven", P.state(c.root / "manifest-runlog.jsonl", P.sha256(c.path)) == ("new", None) and "B1_t01.mkv" in names(c.stage))


def in_the_library(root):
	c = Case(root, "library")
	alone = {"publishTo": None, "bonuses": None, "clips": None, "discSource": None, "discTitles": None}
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


def with_a_cover(root):
	folder = root / "cover"
	folder.mkdir()
	tool("ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=size=64x64", "-frames:v", "1", root / "cover.jpg")
	tool("mkvmerge", "-o", folder / "A1_t00.mkv", "--attach-file", root / "cover.jpg", root / "rip.mkv")
	path = root / "cover.json"
	path.write_text(json.dumps({"folder": str(folder), "outputs": WORKS}), encoding="utf-8")
	code, out = run("firstcurate.py", path)
	expect("a picture that is attached to a rip is no film", code == 0 and names(folder) == [ONE, TWO], out)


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
		for job in [pool.submit(part, base) for part in (passes, refusals, unproven, stopped, in_the_library, other_sources, with_a_cover)]:
			job.result()
finish()
