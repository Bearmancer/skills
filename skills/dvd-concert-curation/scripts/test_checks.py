"""Check the small scripts: preflight.py, closecheck.py and sync-disc.py.

Runs with: uv run test_checks.py
"""

import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

import preflight as P
from mkv import NOT_THE_FILE, clock
from testkit import expect, finish, run

for label, command, volume, want in [
	("a path on the volume", 'ffmpeg.exe -i "D:\\DVDs\\a.mkv" -f null -', "D:", True),
	("a path with forward slashes", "ffmpeg.exe -i d:/DVDs/a.mkv", "D:", True),
	("a source written as file:", "makemkvcon64.exe mkv file:D:\\DVDs all E:\\x", "D:", True),
	("another volume", "ffmpeg.exe -i E:\\a.mkv", "D:", False),
	("-c:v is no path on C:", "ffmpeg.exe -i E:\\a.mkv -c:v copy", "C:", False),
	("the program's own path", '"C:\\Program Files\\ffmpeg.exe" -i E:\\a.mkv', "C:", False),
	("no command line", None, "C:", False),
]:
	expect(f"on_volume: {label}", P.on_volume(command, volume) is want)

real = P.subprocess.run
for label, code, out, want in [("one job", 0, '{"ProcessId":1,"Name":"ffmpeg.exe","CommandLine":"ffmpeg.exe -i D:\\\\a.mkv"}', 1), ("no job", 0, "", 0), ("two jobs, one elsewhere", 0, '[{"ProcessId":1,"Name":"f","CommandLine":"f.exe D:\\\\a"},{"ProcessId":2,"Name":"f","CommandLine":"f.exe E:\\\\a"}]', 1)]:
	P.subprocess.run = lambda *a, code=code, out=out, **k: SimpleNamespace(returncode=code, stdout=out, stderr="")
	expect(f"heavy_jobs: {label}", len(P.heavy_jobs(["D:"])) == want)
P.subprocess.run = lambda *a, **k: SimpleNamespace(returncode=1, stdout="", stderr="access denied")
try:
	P.heavy_jobs(["D:"])
	expect("a job list that can't be read is no empty list", False)
except OSError as e:
	expect("a job list that can't be read is no empty list", "access denied" in str(e))
P.subprocess.run = real

expect("a time never has 60 seconds", [clock(t) for t in (119.96, 3599.99, 68.32)] == ["0:02:00.0", "1:00:00.0", "0:01:08.3"])
for line, own in [
	("[null @ 0x55d2] Application provided invalid, non monotonically increasing dts to muxer in stream 0: 3 >= 3", True),
	("[vost#0:0/wrapped_avframe @ 0x55d2] Error writing trailer", True),
	("[mpeg2video @ 0x55d2] ac-tex damaged at 3 7", False),
	("[vist#0:0/mpeg2video @ 0x55d2] Error submitting packet to decoder", False),
	("a.mkv: Input/output error", False),
]:
	expect(f"what ffmpeg says of its own output is no fault: {line}", bool(NOT_THE_FILE.match(line)) is own)

with tempfile.TemporaryDirectory() as tmp:
	root = Path(tmp)
	disc, P.STAGING = root / "Disc", root / "staging"
	(disc / "VIDEO_TS").mkdir(parents=True)
	(disc / "VIDEO_TS" / "VTS_01_1.VOB").write_bytes(b"v" * 100)
	seen = {}
	P.heavy_jobs = lambda volumes: seen.setdefault("volumes", volumes) and []
	P.shutil = SimpleNamespace(which=lambda t: t, disk_usage=lambda p: SimpleNamespace(free=seen.get("free", 300)))
	expect("an empty staging folder is ready", P.main([str(disc)]) == 0)
	expect("nothing is written", sorted(p.name for p in disc.rglob("*")) == ["VIDEO_TS", "VTS_01_1.VOB"] and not P.STAGING.exists())
	seen["free"] = 299
	expect("less than three times the disc is not ready", P.main([str(disc)]) == 1)
	(P.STAGING / "Disc").mkdir(parents=True)
	(P.STAGING / "Disc" / "A1_t00.mkv").write_bytes(b"m" * 60)
	expect("this disc's own staging folder resumes, and its bytes count", P.main([str(disc)]) == 0)
	(P.STAGING / "Other").mkdir()
	expect("another disc in staging is not ready", P.main([str(disc)]) == 1)
	(P.STAGING / "Other").rmdir()
	P.shutil.which = lambda t: t != "mkvextract" or None
	expect("a missing tool is not ready", P.main([str(disc)]) == 1)
	P.shutil.which = lambda t: t
	P.heavy_jobs = lambda volumes: [{"pid": 1, "name": "ffmpeg", "volume": volumes[0]}]
	expect("a heavy job on the volume is not ready", P.main([str(disc)]) == 1)
	expect("--allow-contended lets it pass", P.main([str(disc), "--allow-contended"]) == 0)

	def broken(volumes):
		raise OSError("no")

	P.heavy_jobs = broken
	expect("an unreadable job list exits 2", P.main([str(disc)]) == 2)
	expect("a missing folder exits 2", P.main([str(root / "nope")]) == 2)

	work = root / "a=1.mkv"
	work.write_bytes(b"12345")
	for label, args, want in [("the right size", [f"{work}=5"], 0), ("another size", [f"{work}=6"], 1), ("no size, a sign in the name", [work], 0), ("a missing file", [root / "gone.mkv"], 1), ("nothing to check", [], 2)]:
		code, out = run("closecheck.py", *args)
		expect(f"closecheck: {label}", code == want, out)

	library, journal = root / "Classical", root / "journal.jsonl"
	(library / "1970 - New").mkdir(parents=True)
	tags = library / "1970 - New" / "tags.json"
	tags.write_bytes(b'{"disc":"Old","titles":[]}')
	run("sync-disc.py", "report", library, journal)
	expect("sync-disc report changes nothing", tags.read_bytes() == b'{"disc":"Old","titles":[]}' and not journal.exists())
	run("sync-disc.py", "apply", library, journal)
	expect("sync-disc writes the new folder", json.loads(tags.read_text(encoding="utf-8")) == {"disc": "1970 - New", "titles": []})
	run("sync-disc.py", "undo", library, journal)
	expect("sync-disc undo restores the bytes", tags.read_bytes() == b'{"disc":"Old","titles":[]}')
finish()
