"""Check what may be deleted, on small files: uv run test_proof.py"""

import json
import os
import stat
import tempfile
from pathlib import Path
from types import SimpleNamespace

import disc as D
import proof as P
from testkit import bluray, dvd, expect, finish, image, names, run


def refuses(label, want, act):
	try:
		act()
	except SystemExit as e:
		expect(label, want in str(e), e)
	else:
		expect(label, False, "it went through")


class Place:
	"""A library file that stays, and a folder and a file that go."""

	def __init__(self, root, name):
		self.root = root / name
		self.log, self.kept, self.goes, self.disc = (self.root / n for n in ("log.jsonl", "library.mkv", "source.mkv", "VIDEO_TS"))
		self.disc.mkdir(parents=True)
		for p in (self.kept, self.goes, self.disc / "a.VOB"):
			p.write_bytes(p.name.encode())
		self.listed = [("source", self.goes, P.listing(self.goes)), ("original disc", self.disc, P.listing(self.disc))]

	def prove(self, **more):
		kept = [{"path": str(self.kept), "size": self.kept.stat().st_size, "sha256": P.sha256(self.kept)}]
		return P.prove(self.log, "key", more.get("kept", kept), more.get("goes", self.listed), [self.root])

	def whole(self):
		return self.goes.exists() and (self.disc / "a.VOB").exists()


with tempfile.TemporaryDirectory() as tmp:
	root = Path(tmp).resolve()

	p = Place(root, "plain")
	os.chmod(p.disc / "a.VOB", stat.S_IREAD)
	os.chmod(p.goes, stat.S_IREAD)
	expect("nothing is proven at first", P.state(p.log, "key") == ("new", None))
	row = p.prove()
	expect("the proof is found by its key alone", P.state(p.log, "key") == ("proven", row | {"timestamp": P.rows(p.log)[0]["timestamp"]}) and P.state(p.log, "other") == ("new", None))
	P.finish(p.log, row)
	expect("write-protected files go too, and what the list doesn't name stays", names(p.root) == ["library.mkv", "log.jsonl"])
	expect("a finished proof is done", P.state(p.log, "key")[0] == "done")
	p.goes.write_bytes(b"a new rip")
	expect("a finished proof says nothing of a new file under the old name", P.state(p.log, "key") == ("new", None))

	p = Place(root, "changed source")
	p.goes.write_bytes(b"another.mkv")
	refuses("a source that changed since it was listed stays", "new or changed", lambda: P.finish(p.log, p.prove()))
	expect("and nothing else goes", p.whole())
	p = Place(root, "touched source")
	os.utime(p.goes, (1, 1))
	refuses("a source of the same size and another time stays", "new or changed", lambda: P.finish(p.log, p.prove()))
	p = Place(root, "new file")
	(p.disc / "b.VOB").touch()
	refuses("a disc with a new file stays", "new or changed", lambda: P.finish(p.log, p.prove()))
	expect("and nothing goes then", p.whole())

	p = Place(root, "lost work")
	row = p.prove()
	p.kept.write_bytes(b"LIBRARY.MKV")
	refuses("a published file with other bytes of the same number stops it", "missing or changed", lambda: P.finish(p.log, row))
	p.kept.unlink()
	refuses("a published file that is gone stops it", "missing or changed", lambda: P.finish(p.log, row, fresh=True))
	expect("nothing went", p.whole())

	p = Place(root, "own work")
	refuses("a file that stays is never deleted", "a file that stays", lambda: P.finish(p.log, p.prove(goes=[("source", p.kept, P.listing(p.kept))])))
	inside = p.disc / "a.VOB"
	refuses("a folder that holds a file that stays is never deleted", "a file that stays", lambda: P.finish(p.log, p.prove(kept=[P.in_place(inside)])))
	expect("both are still there", p.whole() and p.kept.exists())

	p = Place(root, "damaged log")
	p.prove()
	with p.log.open("ab") as f:
		f.write(b'{"rowType": "finis')
	P.emit(p.log, {"rowType": "note"})
	expect("a line that a power cut left is skipped, and the next one stands by itself", [r["rowType"] for r in P.rows(p.log)] == ["proven", "note"])

	p = Place(root, "publish")
	target = p.root / "new" / "work.mkv"
	kept = P.publish([(p.goes, target)], p.log)
	expect("a copy is compared and named", kept == [{"path": str(target), "size": 10, "sha256": P.sha256(p.goes)}] and names(target.parent) == ["work.mkv"])
	expect("an identical copy counts", P.publish([(p.goes, target)], p.log) == kept and P.rows(p.log)[-1]["state"] == "already there")
	refuses("a file with other content is never written over", "exists with other content", lambda: P.publish([(p.kept, target)], p.log))

	link = root / "link"
	try:
		link.symlink_to(p.disc, target_is_directory=True)
	except OSError:
		print("no right to make links here: that case is skipped")
	else:
		refuses("a link is no disc of its own", "is a link", lambda: P.listing(link))
		expect("a link is refused as a disc", "link" in D.refusal(link, []))

	p = Place(root, "read before")
	was = {p.goes: P.listing(p.goes)}
	expect("a file that is as it was read goes on", P.still_as_read(was) is None)
	p.goes.write_bytes(b"another.mkv")
	refuses("a file that changed since its check stops the run", "changed since it was checked", lambda: P.still_as_read(was))
	p.goes.unlink()
	refuses("a file that is gone since its check stops the run", "changed since it was checked", lambda: P.still_as_read(was))

	expect("one file under two spellings is one file", P.same_file(p.kept, p.disc / ".." / p.kept.name) and not P.same_file(p.kept, p.disc / "a.VOB"))
	expect("a file that isn't there yet has spellings too", P.same_file(p.root / "x.mkv", p.disc / ".." / "x.mkv"))
	cloud = [SimpleNamespace(resolve=lambda n=n: n, exists=lambda: True, stat=lambda: SimpleNamespace(st_ino=0), samefile=lambda other: True) for n in "ab"]
	expect("on a drive that gives every file the number 0 two files are two", not P.same_file(*cloud))
	refuses("a file is never published onto itself", "onto itself", lambda: P.publish([(p.kept, p.disc / ".." / p.kept.name)], p.log))
	refuses("a field that stands twice is refused", "clips stands twice", lambda: P.parse(b'{"clips": [], "clips": [1]}'))
	refuses("a number that is none is refused", "NaN is no number", lambda: P.parse(b'{"from": NaN}'))
	expect("a reason says something and asks nothing", [P.settled(x) for x in ("a logo; the owner", "an unknown sketch; the owner", "", " ", True, "logo?", "TBD", "pending his yes")] == [True] * 2 + [False] * 6)
	log = p.root / "yes.jsonl"
	first = P.settle(log, "a.mkv:", "2 decode errors", "scratched; the owner", ["2 decode errors"])
	expect("a reason that was there before the finding stops the run once", len(first) == 1 and "show it to the user" in first[0], first)
	expect("the same finding, once shown, can be accepted", P.settle(log, "a.mkv:", "2 decode errors", "scratched; the owner", ["2 decode errors"]) == [])
	expect("a finding without a reason stops every time", [len(P.settle(log, "b.mkv:", "a gap", None)) for _ in "12"] == [1, 1])
	expect("a yes to one finding is no yes to another", len(P.settle(log, "a.mkv:", "2 decode errors; a gap", "scratched; the owner")) == 1 == len(P.settle(log, "c.mkv:", "2 decode errors", "scratched; the owner", ["2 decode errors"])))

	def table(where):
		rows, left, unused = D.titles(where)
		return [(t["title"], t["seconds"], t["chapters"], t["angles"], t["sound"]) for t in rows], sorted(left), unused

	disc = root / "Disc"
	lengths = [5400, 61, 3599]
	dvd(disc / "VIDEO_TS", lengths)
	for n in ("AUDIO_TS", "Scans"):
		(disc / n).mkdir()
	want = ([(i, s, 1, 1, 1) for i, s in enumerate(lengths, 1)], [], [])
	expect("the title table has every title and its length", table(disc) == want == table(disc / "VIDEO_TS"), table(disc))
	code, out = run("disc.py", disc)
	expect("disc.py prints the rows", code == 0 and json.loads(out.splitlines()[2].split("}")[0] + "}") == {"title": 3, "seconds": 3599, "files": []}, out)
	expect("disc.py says when there is no table", run("disc.py", disc / "Scans")[0] == 1)
	expect("the disc is its VIDEO_TS and an empty AUDIO_TS", [p.name for p in D.parts(disc)] == ["AUDIO_TS", "VIDEO_TS"])
	(disc / "AUDIO_TS" / "ATS_01_1.AOB").touch()
	expect("an AUDIO_TS with sound in it is not part of the film", [p.name for p in D.parts(disc)] == ["VIDEO_TS"])
	expect("a disc may go when the works are elsewhere", D.refusal(disc, [root / "library", disc / "Scans"]) is None)
	expect("a disc that holds the works may not", "holds the folder" in D.refusal(disc, [disc / "VIDEO_TS" / "works"]))
	(disc / "BDMV").mkdir()
	expect("a DVD and a Blu-ray in one folder are two discs", "a DVD and a Blu-ray" in D.refusal(disc, []))
	(disc / "BDMV").rmdir()
	for n in ("bonus.mkv", "cover.jpg", "VTS_01_1.VOB.txt"):
		(disc / "VIDEO_TS" / n).touch()
		expect(f"a disc with {n} in it may not", "is no file of a disc" in D.refusal(disc, []))
		(disc / "VIDEO_TS" / n).unlink()
	(disc / "VIDEO_TS" / "VTS_02_1.VOB").touch()
	expect("film that no title plays is named", table(disc)[2] == ["VTS_02"], table(disc))
	(disc / "VIDEO_TS" / "VTS_02_1.VOB").unlink()
	flat = root / "flat"
	(disc / "VIDEO_TS").rename(flat)
	(flat / "cover.jpg").touch()
	expect("of loose disc files only those are the disc", D.refusal(flat, []) is None and [p.name for p in D.parts(flat)] == ["VIDEO_TS.IFO", "VTS_01_0.IFO", "VTS_01_1.VOB"])
	expect("loose disc files have a title table too", table(flat) == want)
	(root / "a.iso").touch()
	expect("an .iso is a disc, another file is not", D.refusal(root / "a.iso", []) is None and "not an .iso" in D.refusal(flat / "cover.jpg", []))

	def no_table(label, where):
		try:
			expect(label, False, D.titles(where))
		except ValueError:
			pass

	no_table("an .iso that holds no DVD has no table", root / "a.iso")
	(root / "dvd.iso").write_bytes(image({"VIDEO_TS.IFO": (flat / "VIDEO_TS.IFO").read_bytes(), "VTS_01_0.IFO": (flat / "VTS_01_0.IFO").read_bytes(), "VTS_01_1.VOB": b"film"}))
	expect("the .iso of a DVD has its titles too", table(root / "dvd.iso") == want)
	(root / "more.iso").write_bytes(image({n: (flat / n).read_bytes() for n in ("VIDEO_TS.IFO", "VTS_01_0.IFO")}, "LIBRETTO.PDF"))
	expect("what else is in an image is named", table(root / "more.iso") == (*want[:2], ["LIBRETTO.PDF"]), table(root / "more.iso"))
	(flat / "VTS_01_0.BUP").write_bytes((flat / "VTS_01_0.IFO").read_bytes())
	(flat / "VTS_01_0.IFO").write_bytes(b"x" * 99)
	expect("a damaged table has a copy on the disc", table(flat) == want)
	good = (flat / "VTS_01_0.BUP").read_bytes()
	for label, bad in {"cut off in its chains": good[:-60], "cut off after its first sector": good[:2048], "full of zeros after that": good[:2048].ljust(len(good), b"\0")}.items():
		(flat / "VTS_01_0.IFO").write_bytes(bad)
		expect(f"a table that is {label} has a copy on the disc", table(flat) == want, table(flat))
	(flat / "VTS_01_0.BUP").write_bytes(b"x" * 99)
	no_table("a table without its chains is no table", flat)
	no_table("a damaged table is no empty one", flat)

	dvd(root / "twice" / "VIDEO_TS", [900, 1200, 300, 900, 0, 100], [[(0, 9), (10, 19)], [(0, 9), (10, 19), (20, 29)], [(20, 29)], [(40, 49)], [(60, 69)], [(80, 89)]], angles=3, sound=2)
	expect("a title that plays pieces of another, or no second, needs no row", table(root / "twice") == ([(2, 1200, 1, 3, 2), (4, 900, 1, 3, 2), (6, 100, 1, 3, 2)], [1, 3, 5], []), table(root / "twice"))
	dvd(root / "chained" / "VIDEO_TS", [900, 60], more=300)
	expect("a part of a title that no chapter names counts", [t[1] for t in table(root / "chained")[0]] == [1200, 60], table(root / "chained"))
	dvd(root / "hidden" / "VIDEO_TS", [900, 60], hidden=600)
	expect("a chain that belongs to no title is named", table(root / "hidden")[2] == ["program chain 3 of VTS_01 (600 s)"], table(root / "hidden"))
	twice = [[(0, 9)], [(0, 9)]]
	for label, more in {"sound tracks": {"sound": [1, 2]}, "subtitles": {"subtitles": [0, 1]}}.items():
		dvd(root / label / "VIDEO_TS", [900, 900], twice, **more)
		expect(f"of two titles that are one film the one with more {label} is left", [t[0] for t in table(root / label)[0]] == [2], table(root / label))
	dvd(root / "half" / "VIDEO_TS", [900, 300], [[(0, 99)], [(30, 59)]])
	expect("a title inside a piece of another needs no row", [t[0] for t in table(root / "half")[0]] == [1], table(root / "half"))
	dvd(root / "stills" / "VIDEO_TS", [900, 0], still=9)
	expect("a title of still pictures needs a row", [t[0] for t in table(root / "stills")[0]] == [1, 2], table(root / "stills"))
	dvd(root / "wrong" / "VIDEO_TS", [900, 0], [[(0, 9)], [(100, 900000)]])
	expect("a title that says 0 s and has film needs a row", [t[0] for t in table(root / "wrong")[0]] == [1, 2], table(root / "wrong"))
	dvd(root / "none" / "VIDEO_TS", [0, 0])
	no_table("a table without a title that lasts is no table", root / "none")
	dvd(root / "same" / "VIDEO_TS", [900, 900], [[(0, 9)], [(0, 9)]])
	expect("of two titles that are one film the first is left", [t[0] for t in table(root / "same")[0]] == [1], table(root / "same"))

	songs = root / "Songs" / "BDMV"
	bluray(songs, {0: [("00001", 0, 5400)], 1: [("00001", 0, 300)], 2: [("00001", 300, 700)], 3: [("00001", 5300, 5500)]}, subtitles=2)
	expect("a song inside the concert needs no row, one that goes on longer does", [t[0] for t in table(songs)[0]] == [0, 3] and D.titles(songs)[0][0]["subtitles"] == 2, table(songs))
	blu = root / "Blu" / "BDMV"
	bluray(blu, {0: [("00001", 600, 4200), ("00002", 0, 900)], 1: [("00002", 0, 900)], 7: [("00003", 0, 60)]}, sound=3, angles=("00004",))
	expect("a Blu-ray has a title for each playlist that is no part of another", table(blu.parent) == ([(0, 4500, None, 2, 3), (7, 60, None, 2, 3)], [1], []) == table(blu), table(blu))
	for n in ("talk.mkv", "talk.mpg", "libretto.pdf"):
		(blu / "STREAM" / n).touch()
		expect(f"a Blu-ray with {n} in it may not go", "is no file of a disc" in (D.refusal(blu.parent, []) or ""))
		(blu / "STREAM" / n).unlink()
	expect("a Blu-ray may go", D.refusal(blu.parent, []) is None and [p.name for p in D.parts(blu.parent)] == ["BDMV"])
	(blu / "STREAM" / "00009.m2ts").touch()
	expect("a clip that no playlist plays is named", table(blu)[2] == ["00009.m2ts"])
	(blu / "PLAYLIST" / "00007.mpls").write_bytes(b"x" * 99)
	no_table("a damaged playlist is no empty one", blu)
finish()
