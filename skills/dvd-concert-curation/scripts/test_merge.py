"""Plan, merge, publish and delete made-up movement files with the real tools: uv run test_merge.py"""

import json
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import curate as C
import mkv as M
import names as N
import proof as P
from namecheck import census
from testkit import encode, expect, finish, names, run

WORK = 'Symphony No. 5 in C minor, Op. 67 "Fate"'
NAME = "Beethoven's Symphony No. 5, Op. 67 - X and Y (1970).mkv"


def chapter(n, kind="music", work=WORK, movement="", number="", **more):
	return {"chapter": n, "kind": kind, "composer_display": "Ludwig van Beethoven", "work": work, "movement": movement, "movement_number": number, "conductor": "X", "orchestra": "Y", "performance_year": 1970, "seconds": 20, "confidence": "high", **more}


def tags(folder, *titles):
	(folder / "tags.json").write_text(json.dumps({"titles": [{"title_file": n, "chapters": c} for n, c in titles]}), encoding="utf-8")


def plan_of(folder, *titles, files=(), **more):
	"""The plan of a folder of empty files: a plan reads names and tags.json, never a film."""
	folder.mkdir()
	tags(folder, *titles)
	for f in files:
		(folder / f).touch()
	places = {"work_in": folder.parent / "work", "publish_to": None, "spoken_to": None, "research": None, "songs": False, **more}
	return C.make_plan(folder, **places)


def listed(plan):
	return [(o["name"], [s["chapterName"] for s in o["sources"]]) for o in plan["outputs"]]


def plans(root):
	four = [chapter(1, "applause", movement=""), chapter(2, movement="Allegro", number="1"), chapter(3, "applause"), chapter(4, movement="Andante", number="2"), chapter(5, "intro", movement="Titles"), chapter(6, movement="Finale", number="3"), chapter(7, "trailer")]
	plan = plan_of(root / "order", ("title 00.mkv", four), files=[f"T00-0{i} - x.mkv" for i in range(1, 8)])
	expect("a work keeps the order of the film", listed(plan) == [(NAME, ["Applause", "1. Allegro", "Applause", "2. Andante", "Titles", "3. Finale"])], plan)
	expect("a trailer stays on disk, by name", [(s["file"], s["why"]) for s in plan["stays"]] == [("T00-07 - x.mkv", "dropped, stays on disk")] and not plan["violations"] and not plan["unclassified"], plan)

	spoken = [chapter(1, movement="Allegro", number="1"), chapter(2, "rehearsal", work="Rehearsal"), chapter(3, "documentary", work="A portrait")]
	files = [f"T00-0{i} - x.mkv" for i in (1, 2, 3)]
	plan = plan_of(root / "spoken", ("title 00.mkv", spoken), files=files, publish_to=root / "library")
	expect("a rehearsal and a documentary are files of their own", [n for n, _ in listed(plan)] == [NAME, "Rehearsal - X and Y (1970).mkv", "A portrait - X and Y (1970).mkv"], plan)
	expect("they need a place outside the concert library", len(plan["violations"]) == 2, plan["violations"])
	plan = C.make_plan(root / "spoken", root / "work", root / "library", root / "spoken word", None, False)
	expect("with that place the plan is clean", not plan["violations"] and [Path(o["to"]).name for o in plan["outputs"]] == ["library", "spoken word", "spoken word"], plan)

	each = [(f"A1_t0{i}.mkv", [chapter(1, movement=m, number=str(i + 1))]) for i, m in enumerate(("Allegro", "Andante", "Finale"))]
	plan = plan_of(root / "one each", *each, files=["A1_t00.mkv", "A1_t01.mkv", "A1_t02.mkv", "B1_t03.mkv"])
	expect("titles of one movement each become one work", listed(plan) == [(NAME, ["1. Allegro", "2. Andante", "3. Finale"])], plan)
	expect("a file that tags.json doesn't know is named", plan["stays"] == [{"file": "B1_t03.mkv", "why": "no movement file"}], plan["stays"])
	plan = plan_of(root / "twice", *each, *[(n.replace("A1", "C1"), c) for n, c in each], files=[f"{d}1_t0{i}.mkv" for d in "AC" for i in range(3)])
	expect("a second performance is a second work", [len(o["sources"]) for o in plan["outputs"]] == [3, 3] and "another file has this name" in str(plan["violations"]), plan)

	plan = plan_of(root / "gap", ("title 00.mkv", spoken[:1] + [chapter(2, movement="Andante", number="2"), chapter(3, "applause")]), files=["T00-01 - x.mkv"])
	expect("a movement that wasn't ripped is named", plan["outputs"][0]["missing"] == [{"chapter": "2. Andante", "why": "not ripped"}] and "incomplete" in plan["outputs"][0]["flags"], plan)
	expect("applause that wasn't ripped is named too", [(x["chapter"], x["why"]) for x in plan["stays"]] == [(3, "not ripped")], plan["stays"])
	plan = plan_of(root / "unknown", ("title 00.mkv", spoken[:1]), ("title 01.mkv", spoken[:1]), files=["01 - x.mkv", "T00-09 - x.mkv"])
	expect("a file that fits two chapters or none is not guessed", [u["why"] for u in plan["unclassified"]] == ["2 chapters of tags.json fit its name", "0 chapters of tags.json fit its name"], plan)
	song = chapter(1, work="Yesterday", composer_display="John Lennon", soloists=["Paul McCartney"], conductor=None, orchestra=None, performance_year=1976)
	plan = plan_of(root / "songs", ("title 00.mkv", [song]), files=["T00-01 - x.mkv"], songs=True)
	expect("a song is named by its artist", listed(plan)[0][0] == "Yesterday - Paul McCartney (1976).mkv", plan)
	corrections = root / "overrides.json"
	corrections.write_text(json.dumps({"title 00.mkv|1": {"performance_year": 1977}}), encoding="utf-8-sig")
	plan = C.make_plan(root / "songs", root / "work", None, None, corrections, True)
	expect("a correction wins over tags.json", listed(plan)[0][0] == "Yesterday - Paul McCartney (1977).mkv", plan)
	corrections.write_text(json.dumps({"title 01.mkv|1": {"performance_year": 1977}}), encoding="utf-8")
	try:
		C.make_plan(root / "songs", root / "work", None, None, corrections, True)
		expect("a correction of a chapter that isn't there is refused", False)
	except SystemExit as e:
		expect("a correction of a chapter that isn't there is refused", "title 01.mkv|1" in str(e), e)
	short = [chapter(1, work="Coriolan Overture, Op. 62"), chapter(2, work="Egmont, Op. 84", number="1")]
	plan = plan_of(root / "short", ("title 00.mkv", short), files=["T00-01 - x.mkv", "T00-02 - x.mkv"])
	expect("a work of one part has its own title as its chapter", [c for _, c in listed(plan)] == [["Coriolan Overture, Op. 62"], ["1. Egmont, Op. 84"]], listed(plan))
	for display, want in [("Johann Strauss II", "Strauss's"), ("Ludwig van Beethoven", "Beethoven's"), ("Sammy Davis, Jr.", "Davis's")]:
		expect(f"surname of {display}", N.possessive({"composer_display": display}) == want, N.possessive({"composer_display": display}))
	long = N.fit("Beethoven's Symphony No. 5, Op. 67 - " + "X" * 60 + " and " + "Y" * 60 + " (1970).mkv", [Path("/" + "d" * 90)], "Y" * 60)
	expect("a name that is too long loses the opus, then the orchestra", long[0] == "Beethoven's Symphony No. 5 - " + "X" * 60 + " (1970).mkv" and len(long[1]) == 2, long)


class Case:
	def __init__(self, root, name):
		self.root, self.folder = root / name, root / name / "raw" / "Disc"
		self.folder.mkdir(parents=True)
		self.plan, self.work, self.library, self.spoken = (self.root / n for n in ("plan.json", "staging", "library", "spoken"))
		for i, src in enumerate(("a", "b", "clip", "clip", "clip"), 1):
			shutil.copyfile(root / f"{src}.mkv", self.folder / f"T00-0{i} - part.mkv")
		shutil.copyfile(root / "clip.mkv", self.folder / "title 01.mkv")
		body = [chapter(1, movement="Allegro con brio", number="1"), chapter(2, movement="Andante", number="2"), chapter(3, "applause", work=""), chapter(4, "trailer", work=""), chapter(5, "interview", work="X interview", conductor=None, orchestra=None)]
		tags(self.folder, ("title 00.mkv", body))
		self.before = names(self.folder)
		self.made = run("curate.py", "plan", self.folder, "--out", self.plan, "--work-in", self.work, "--publish-to", self.library, "--spoken-to", self.spoken)

	def merge(self, *more):
		return run("curate.py", "merge", self.plan, "--approved-by", "test", *more)


def merges(root):
	c = Case(root, "merge")
	expect("the plan is clean and names key and nickname nowhere", c.made[0] == 0 and [o["name"] for o in json.loads(c.plan.read_text(encoding="utf-8"))["outputs"]] == [NAME, "X interview (1970).mkv"], c.made[1])
	code, out = c.merge()
	expect("a merge without --delete-sources deletes nothing", code == 0 and names(c.folder) == c.before and names(c.library) == [NAME, "tags.json"] and names(c.spoken) == ["X interview (1970).mkv"], out)
	marks = M.chapters(c.library / NAME)
	expect("chapters are named, applause included, and start at zero", [n for _, n in marks] == ["1. Allegro con brio", "2. Andante", "Applause"] and marks[0][0] == 0, marks)
	_, shift = M.align(M.Packets(c.folder / "T00-02 - part.mkv"), M.Packets(c.library / NAME), 500)
	expect("a mark lies where its file begins", abs(marks[1][0] + shift) < 0.1, (marks, shift))
	real, count = P.emit, 0

	def emit(log, row):
		real(log, row)
		if row["rowType"] == "deleted":
			raise KeyboardInterrupt

	P.emit = emit
	log = c.root / "plan-runlog.jsonl"
	try:
		while count < 20 and P.rows(log)[-1]["rowType"] != "finished":
			count += 1
			try:
				C.merge(type("Args", (), {"plan": str(c.plan), "approved_by": "test", "delete_sources": True, "accept_faults": None}))
			except KeyboardInterrupt:
				pass
	finally:
		P.emit = real
	expect("a run that stops after every deletion still ends", count == 8 and names(c.folder) == ["T00-04 - part.mkv", "title 01.mkv"] and not c.work.exists(), (count, names(c.folder), names(c.work)))
	expect("the published names and titles are clean", census([c.library, c.spoken]) == [], census([c.library, c.spoken]))


def in_one_folder(root):
	"""The works are made and published where the movement files lie, as when a folder in the library is put in order."""
	c = Case(root, "one folder")
	run("curate.py", "plan", c.folder, "--out", c.plan, "--work-in", c.work, "--publish-to", c.folder, "--spoken-to", c.spoken)
	code, out = c.merge("--delete-sources")
	expect("a merge into the movement files' own folder ends", code == 0 and names(c.folder) == sorted([NAME, "T00-04 - part.mkv", "title 01.mkv", "tags.json"]) and not c.work.exists(), out)
	c = Case(root, "staging")
	run("curate.py", "plan", c.folder, "--out", c.plan, "--work-in", c.work)
	real, P.STAGING = P.STAGING, c.root
	try:
		C.merge(type("Args", (), {"plan": str(c.plan), "approved_by": "test", "delete_sources": True, "accept_faults": None}))
		expect("works never stay in staging", False)
	except SystemExit as e:
		expect("works never stay in staging", "would stay in staging" in str(e) and names(c.folder) == c.before, e)
	finally:
		P.STAGING = real
	real = P.emit

	def emit(log, row):
		real(log, row)
		if row["rowType"] == "deleted":
			raise KeyboardInterrupt

	P.emit = emit
	try:
		C.merge(type("Args", (), {"plan": str(c.plan), "approved_by": "test", "delete_sources": True, "accept_faults": None}))
	except KeyboardInterrupt:
		pass
	finally:
		P.emit = real
	left = names(c.folder)
	(c.work / NAME).write_bytes(b"x")
	code, out = c.merge("--delete-sources")
	expect("a work that stays where it is and was damaged since stops the next run", code == 1 and "missing or changed since" in out and names(c.folder) == left != c.before, out)


def refusals(root):
	def wrong(label, want, change, accepted=""):
		c = Case(root, label)
		change(c)
		code, out = c.merge("--delete-sources")
		expect(f"{label} keeps every source", code == 1 and want in out and set(c.before) <= set(names(c.folder)) and names(c.library) is None, out)
		if accepted:
			code, out = c.merge("--delete-sources", "--accept-faults", "pending")
			expect(f"{label}: a yes says what it is for", code == 1 and "needs a text that says what it is" in out, out)
			code, out = c.merge("--delete-sources", "--accept-faults", accepted)
			expect(f"{label} goes through when the user accepts it", code == 0 and "ACCEPTED: " in out and names(c.library) == [NAME, "tags.json"], out)

	def there(c, *files):
		c.work.mkdir()
		subprocess.run(["mkvmerge", "-q", "-o", str(c.work / NAME), *[x for i, f in enumerate(files) for x in ([] if not i else ["+"]) + ["--no-chapters", str(c.folder / f)]]], check=True)
		M.write_chapters(c.work / NAME, [(0, "1. Allegro con brio"), (20, "2. Andante"), (40, "Applause")])
		M.write_title(c.work / NAME, NAME.removesuffix(".mkv"))

	one, two, three, four = (f"T00-0{i} - part.mkv" for i in (1, 2, 3, 4))

	def damaged(c, name=two, at=500000):
		with (c.folder / name).open("r+b") as f:
			f.seek(at)
			f.write(b"\0" * 40000)

	def two_damaged():
		"""A yes to the damage of the first work is none to that of the second."""
		c = Case(root, "two damaged")
		damaged(c)
		damaged(c, "T00-05 - part.mkv", 100000)
		outs = [c.merge("--delete-sources", "--accept-faults", "a scratch; the owner") for _ in range(3)]
		expect("each damage is shown before it is accepted", [code for code, _ in outs] == [1, 1, 0] and NAME in outs[0][1] and "X interview (1970).mkv" in outs[1][1].splitlines()[-1] and names(c.library) == [NAME, "tags.json"], outs)

	def cut_off(c):
		"""The header is at the front, as a rip that was stopped leaves it."""
		front = c.root / "front.mkv"
		subprocess.run(["mkvmerge", "-q", "-o", str(front), str(c.folder / two)], check=True)
		data = front.read_bytes()
		(c.folder / two).write_bytes(data[: len(data) * 6 // 10])

	def mixed(*settings):
		"""Movement files of one codec that need another setup of the decoder, or have another shape. The merged file keeps the first."""

		def change(c):
			for name, more in zip((one, two, three), (*settings, settings[-1])):
				subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(root / "clip.mkv"), *more.split(), "-c:a", "copy", str(c.folder / name)], check=True)

		return change

	def late(c):
		body = json.loads((c.folder / "tags.json").read_text(encoding="utf-8"))
		(c.folder / "tags.json").write_text(json.dumps(body | {"flags": []}), encoding="utf-8")

	with ThreadPoolExecutor() as pool:
		for job in [
			pool.submit(wrong, "a work that is there and lacks a movement", "is not in the work", lambda c: there(c, one, three)),
			pool.submit(wrong, "a work that is there in another order", "T00-02 - part.mkv is not in the work", lambda c: there(c, two, one, three)),
			pool.submit(wrong, "a work that is there with something more", "are in none of its files", lambda c: there(c, one, two, three, four)),
			pool.submit(wrong, "a movement file that is damaged", "decode errors", damaged, "a scratch; the owner"),
			pool.submit(two_damaged),
			pool.submit(wrong, "a movement file that stops early", "T00-02 - part.mkv: its header says", cut_off),
			pool.submit(wrong, "movement files whose pictures are decoded otherwise", "set up otherwise", mixed("-c:v libx264 -preset ultrafast", "-c:v libx264 -preset ultrafast -x264-params chroma-qp-offset=9")),
			pool.submit(wrong, "movement files of another shape", "set up otherwise", mixed("-c:v mpeg2video -aspect 4:3", "-c:v mpeg2video -aspect 16:9")),
			pool.submit(wrong, "a tags.json that changed since the plan", "plan again", late),
			pool.submit(wrong, "a movement file that is new since the plan", "plan again", lambda c: shutil.copyfile(c.folder / one, c.folder / "T00-06 - part.mkv")),
		]:
			job.result()


with tempfile.TemporaryDirectory() as tmp:
	base = Path(tmp).resolve()
	(base / "plans").mkdir()
	plans(base / "plans")
	encode(base / "clip.mkv", 5)
	encode(base / "a.mkv", 20, 300)
	encode(base / "b.mkv", 20, 600)
	with ThreadPoolExecutor() as pool:
		for job in [pool.submit(refusals, base), pool.submit(in_one_folder, base)]:
			job.result()
	merges(base)
finish()
