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


def whole(n, size=4):
	return int(n).to_bytes(size)


def dvd(folder, lengths, cells=None, angles=1, sound=1, subtitles=0, more=0, hidden=0, still=0):
	"""The title tables of a DVD whose titles last so many seconds, in the bytes that dvdauthor writes, and a file of film.
	`cells` gives the first and last sector of each title's pieces; titles with the same ones play the same film.
	`more` seconds of the first title are in a chain that no chapter names, `hidden` ones in a chain of no title. `sound` and
	`subtitles` can be a list, with a number for each title. Every piece stands `still` for so many seconds."""

	def bcd(n):
		return bytes([int(n) // 10 << 4 | int(n) % 10])

	folder.mkdir(parents=True)
	n, cells = len(lengths), cells or [[(100 * i, 100 * i + 99)] for i in range(len(lengths))]
	entries = b"".join(b"\x3c" + bytes([angles]) + whole(1, 2) + whole(0, 2) + bytes([1, i]) + whole(0) for i in range(1, n + 1))
	(folder / "VIDEO_TS.IFO").write_bytes((b"DVDVIDEO-VMG".ljust(0xC4, b"\0") + whole(1)).ljust(2048, b"\0") + whole(n, 2) + bytes(6) + entries)
	chapters = whole(n, 2) + bytes(6) + b"".join(whole(8 + 4 * n + 4 * i) for i in range(n)) + b"".join(whole(i, 2) + whole(1, 2) for i in range(1, n + 1))
	index, chains = b"", b""
	sound, subtitles = (x if isinstance(x, list) else [x] * n for x in (sound, subtitles))
	every = [*zip(range(1, n + 1), lengths, cells), *([(1, more, [(9000, 9099)])] if more else []), *([(99, hidden, [(9100, 9199)])] if hidden else [])]
	for i, length, pieces in every:
		index += bytes([0x80 | i]) + bytes(3) + whole(8 + 8 * len(every) + len(chains))
		head = bytes([0, 0, 1, len(pieces)]) + bcd(length // 3600) + bcd(length % 3600 // 60) + bcd(length % 60) + b"\x40" + bytes(4) + (b"\x80\0" * sound[min(i, n) - 1]).ljust(16, b"\0") + b"\x80\0\0\0" * subtitles[min(i, n) - 1]
		chains += head.ljust(0xE8, b"\0") + whole(0xEC, 2) + bytes(2) + b"".join(bytes([0, 0, still]) + bytes(5) + whole(a) + bytes(8) + whole(b) for a, b in pieces)
	(folder / "VTS_01_0.IFO").write_bytes((b"DVDVIDEO-VTS".ljust(0xC8, b"\0") + whole(1) + whole(2)).ljust(2048, b"\0") + chapters.ljust(2048, b"\0") + whole(len(every), 2) + bytes(6) + index + chains)
	(folder / "VTS_01_1.VOB").write_bytes(b"v" * 9)


def image(files, *others):
	"""A DVD image: an ISO 9660 volume with these files in VIDEO_TS, and empty files with the names of `others` beside it."""

	def record(name, sector, size, folder=False):
		name = name.encode() + b";1" * (not folder)
		body = b"\0" + sector.to_bytes(4, "little") + whole(sector) + size.to_bytes(4, "little") + whole(size) + bytes(7) + bytes([2 * folder]) + bytes(2) + bytes(4) + bytes([len(name)]) + name
		body += b"\0" * (len(body) % 2 == 0)
		return bytes([len(body) + 1]) + body

	def sectors(data):
		return data.ljust(-(-len(data) // 2048) * 2048, b"\0")

	at, entries, body = 20, b"", b""
	for name, data in files.items():
		entries += record(name, at, len(data))
		body += sectors(data)
		at += len(sectors(data)) // 2048
	volume = (b"\x01CD001\x01".ljust(156, b"\0") + record("\0", 18, 2048, True)).ljust(4096, b"\0")
	return bytes(16 * 2048) + volume + sectors(record("VIDEO_TS", 19, 2048, True) + b"".join(record(n, 0, 0) for n in others)) + sectors(entries) + body


def bluray(folder, playlists, sound=1, subtitles=0, angles=()):
	"""The playlists of a Blu-ray: {number: [(clip, start, end)]} in seconds, and an empty file for each clip."""
	for name in ("PLAYLIST", "STREAM", "CLIPINF"):
		(folder / name).mkdir(parents=True)
	for number, items in playlists.items():
		body = b""
		for clip, start, end in items:
			more = bytes([1 + len(angles), 0]) + b"".join(a.encode() + b"M2TS\0" for a in angles) if angles else b""
			streams = bytes([1, sound, subtitles]) + bytes(9) + b"\x09\x01\x10\x11".ljust(10, b"\0") + b"\x05\x1b\x61\0\0\0" + b"".join(b"\x09\x01\x11" + bytes([k]) + bytes(6) + b"\x05\x80\x61eng" for k in range(sound))
			item = clip.encode() + b"M2TS" + bytes([0, 0x10 * bool(angles) | 1, 0]) + whole(start * 45000) + whole(end * 45000) + bytes(12) + more + whole(len(streams) + 2, 2) + bytes(2) + streams
			body += whole(len(item), 2) + item
			for c in (clip, *angles):
				(folder / "STREAM" / f"{c}.m2ts").touch()
		play = bytes(2) + whole(len(items), 2) + bytes(2) + body
		marks = whole(2) + bytes(2)
		at = 40 + 18
		data = b"MPLS0200" + whole(at) + whole(at + 4 + len(play)) + bytes(24) + whole(14) + bytes(14) + whole(len(play)) + play + marks
		(folder / "PLAYLIST" / f"{number:05d}.mpls").write_bytes(data)


def names(folder):
	return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else None


def finish():
	print("FAIL: " + "; ".join(fails) if fails else "PASS")
	sys.exit(bool(fails))
