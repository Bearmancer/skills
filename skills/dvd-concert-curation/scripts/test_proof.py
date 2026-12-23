"""Check what may be deleted, on small files: uv run test_proof.py"""

import json
import os
import stat
import tempfile
from pathlib import Path

import disc as D
import proof as P
from testkit import dvd, expect, finish, names, run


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

	disc = root / "Disc"
	lengths = [5400, 61, 3599]
	dvd(disc / "VIDEO_TS", lengths)
	for n in ("AUDIO_TS", "Scans"):
		(disc / n).mkdir()
	expect("the title table has every title and its length", D.dvd_titles(disc) == [{"title": i, "seconds": s, "chapters": 1} for i, s in enumerate(lengths, 1)] == D.dvd_titles(disc / "VIDEO_TS"), D.dvd_titles(disc))
	code, out = run("disc.py", disc)
	expect("disc.py prints the rows", code == 0 and json.loads(out.splitlines()[2].split("}")[0] + "}") == {"title": 3, "seconds": 3599, "files": []}, out)
	expect("disc.py says when there is no table", run("disc.py", disc / "Scans")[0] == 1)
	expect("the disc is its VIDEO_TS and an empty AUDIO_TS", [p.name for p in D.parts(disc)] == ["AUDIO_TS", "VIDEO_TS"])
	(disc / "AUDIO_TS" / "ATS_01_1.AOB").touch()
	expect("an AUDIO_TS with sound in it is not part of the film", [p.name for p in D.parts(disc)] == ["VIDEO_TS"])
	expect("a disc may go when the works are elsewhere", D.refusal(disc, [root / "library", disc / "Scans"]) is None)
	expect("a disc that holds the works may not", "holds the folder" in D.refusal(disc, [disc / "VIDEO_TS" / "works"]))
	(disc / "VIDEO_TS" / "bonus.mkv").touch()
	expect("a disc with an MKV in it may not", "holds MKV" in D.refusal(disc, []))
	flat = root / "flat"
	(disc / "VIDEO_TS").rename(flat)
	(flat / "bonus.mkv").unlink()
	(flat / "cover.jpg").touch()
	expect("of loose disc files only those are the disc", D.refusal(flat, []) is None and [p.name for p in D.parts(flat)] == ["VIDEO_TS.IFO", "VTS_01_0.IFO", "VTS_01_1.VOB"])
	expect("loose disc files have a title table too", len(D.dvd_titles(flat)) == 3)
	(root / "a.iso").touch()
	expect("an .iso is a disc, another file is not", D.refusal(root / "a.iso", []) is None and "not an .iso" in D.refusal(flat / "cover.jpg", []))
	expect("an .iso has no table here", D.dvd_titles(root / "a.iso") is None)
	(flat / "VIDEO_TS.IFO").write_bytes(b"x" * 99)
	try:
		D.dvd_titles(flat)
		expect("a damaged table is no empty one", False)
	except ValueError:
		pass
finish()
