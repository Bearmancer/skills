"""What the tests share: made-up rips and discs, a runner and the tally."""

import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

fails = []
# Both reorder their pictures and lean on the group before, as discs do.
CODECS = {"dvd": "-c:v mpeg2video -b:v 500k -g 15 -bf 2", "bluray": "-c:v libx264 -preset ultrafast -crf 35 -bf 3 -g 24 -x264-params open-gop=1:bframes=3"}


def expect(name, cond, seen=""):
	if not cond:
		fails.append(name)
		print(f"FAIL {name}\n{seen}")


def run(script, *args):
	r = subprocess.run([sys.executable, str(HERE / script), *map(str, args)], capture_output=True)
	return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def encode(path, seconds, tone=440, codec="dvd"):
	video = ["-f", "lavfi", "-i", f"testsrc2=size=176x144:rate=25,hue=h={tone},noise=alls=20:allf=t"]
	audio = ["-f", "lavfi", "-i", f"sine=frequency={tone}:sample_rate=48000"]
	subprocess.run(["ffmpeg", "-y", "-v", "error", *video, *audio, "-t", str(seconds), *CODECS[codec].split(), "-c:a", "ac3", "-b:a", "96k", str(path)], check=True)


def dvd(folder, lengths):
	"""The title table of a DVD whose titles last so many seconds, in the bytes that dvdauthor writes, and a file of film."""
	sector = 2048

	def number(n, size=4):
		return int(n).to_bytes(size)

	def bcd(n):
		return bytes([int(n) // 10 << 4 | int(n) % 10])

	folder.mkdir(parents=True)
	entries = b"".join(b"\x3c\x01" + number(1, 2) + number(0, 2) + bytes([1, i]) + number(0) for i in range(1, len(lengths) + 1))
	top = b"DVDVIDEO-VMG".ljust(0xC4, b"\0") + number(1)
	(folder / "VIDEO_TS.IFO").write_bytes(top.ljust(sector, b"\0") + number(len(lengths), 2) + number(0, 2) + number(0) + entries)
	n = len(lengths)
	own = b"DVDVIDEO-VTS".ljust(0xC8, b"\0") + number(1) + number(2)
	parts = number(n, 2) + number(0, 2) + number(0) + b"".join(number(8 + 4 * n + 4 * i) for i in range(n)) + b"".join(number(i, 2) + number(1, 2) for i in range(1, n + 1))
	chains = b"".join(b"\0\0\x01\x01" + bcd(s // 3600) + bcd(s % 3600 // 60) + bcd(s % 60) + b"\x40" for s in lengths)
	programs = number(n, 2) + number(0, 2) + number(0) + b"".join(number(0) + number(8 + 8 * n + 8 * i) for i in range(n)) + chains
	(folder / "VTS_01_0.IFO").write_bytes(own.ljust(sector, b"\0") + parts.ljust(sector, b"\0") + programs)
	(folder / "VTS_01_1.VOB").write_bytes(b"v" * 9)


def names(folder):
	return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else None


def finish():
	print("FAIL: " + "; ".join(fails) if fails else "PASS")
	sys.exit(bool(fails))
