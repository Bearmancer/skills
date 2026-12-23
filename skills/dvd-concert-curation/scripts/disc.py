"""What of a folder is an original disc, and which titles the disc itself says it has.

uv run disc.py <VIDEO_TS or BDMV, the folder that holds it, a folder with loose DVD files, or the .iso of a DVD>

Prints one `discTitles` row for each title, to complete with `files` or `loss`. A title that only plays parts of another one,
with no more tracks or angles (the disc twice, "play all"), needs no row, nor does one under a second. Title n of a Blu-ray is
its playlist n. Film that no title plays is named, apart from menus. Reads only.
Exit 0 = printed, 1 = the disc's own table can't be read, as for the .iso of a Blu-ray.
"""

import json
import re
import sys
from pathlib import Path

COMPANIONS = {"VIDEO_TS", "BDMV", "CERTIFICATE", "AACS", "ANY!", "MAKEMKV", "JACKET_P"}
DVD_FILE = re.compile(r"(VIDEO_TS\.(VOB|IFO|BUP)|VTS_\d\d_\d\.(VOB|IFO|BUP)|VIDEO_RM\.(DAT|IFO|BUP))", re.I)
WINDOWS_FILES = {"THUMBS.DB", "DESKTOP.INI"}
# On a disc a film is a .vob or .m2ts; any of these was put there by someone.
FILM = {".mkv", ".mp4", ".m4v", ".avi", ".mov", ".ts", ".mpg", ".mpeg", ".vob", ".wmv", ".webm", ".flv"}
FOREIGN = FILM | {".iso", ".flac", ".wav", ".mp3", ".ape", ".dsf", ".dff", ".m4a", ".aac", ".ogg", ".opus", ".ac3", ".dts", ".pdf"}
SECTOR = 2048


def parts(disc):
	"""The files and folders of `disc` that are the disc itself. Scans, covers and notes beside them are not, nor is an AUDIO_TS
	with files in it: its titles are in no list."""
	if disc.is_file() or disc.name.upper() in COMPANIONS:
		return [disc]
	inside = sorted(disc.iterdir())
	folders = [p for p in inside if p.is_dir() and (p.name.upper() in COMPANIONS or p.name.upper() == "AUDIO_TS" and not any(p.iterdir()))]
	return folders if any(p.name.upper() in ("VIDEO_TS", "BDMV") for p in folders) else [p for p in inside if p.is_file() and DVD_FILE.fullmatch(p.name)]


def refusal(disc, folders):
	"""Why `disc` may not be deleted as an original disc, or None. `folders` are the places of the works."""
	if not disc.exists():
		return "it isn't there"
	if disc.is_file() and not disc.is_symlink():
		return None if disc.suffix.lower() == ".iso" else "a file that is not an .iso"
	found = parts(disc)
	if any(p.is_symlink() or p.is_junction() for p in (disc, *found)):
		return "a link to another place"
	kinds = {p.name.upper() for p in found} & {"VIDEO_TS", "BDMV"}
	if not found:
		return "no VIDEO_TS, BDMV or loose DVD files in it"
	if len(kinds) > 1:
		return "a DVD and a Blu-ray in one folder: name the VIDEO_TS or the BDMV"
	for p in found:
		if any(p.resolve() in (f.resolve(), *f.resolve().parents) for f in folders):
			return f"{p.name} holds the folder of the works"
		dvd = p.name.upper() == "VIDEO_TS"
		strange = (x for x in p.rglob("*") if (not DVD_FILE.fullmatch(x.name) and x.name.upper() not in WINDOWS_FILES if dvd else x.suffix.lower() in FOREIGN))
		if p.is_dir() and (other := next(strange, None)):
			return f"{other.relative_to(disc.parent)} is no file of a disc: look at it and move it"
	return None


def number(data, at, size=4):
	return int.from_bytes(data[at : at + size])


def playing_time(bcd):
	h, m, s, f = (((b >> 4) * 10 + (b & 15)) for b in (*bcd[:3], bcd[3] & 0x3F))
	return h * 3600 + m * 60 + s + f / (30 if bcd[3] >> 6 == 3 else 25)


def image_files(path):
	"""A DVD image, by its ISO 9660 directory: ({name: a function that reads it} of VIDEO_TS, what else is in the image)."""
	with path.open("rb") as f:

		def extent(sector, size):
			f.seek(sector * SECTOR)
			return f.read(size)

		def directory(record):
			data, at, found = extent(int.from_bytes(record[2:6], "little"), int.from_bytes(record[10:14], "little")), 0, {}
			while at < len(data):
				if not data[at]:
					at = (at // SECTOR + 1) * SECTOR
					continue
				entry = data[at : at + data[at]]
				if entry[33:34] not in (b"\0", b"\1"):
					found[entry[33 : 33 + entry[32]].decode("latin-1").split(";")[0].upper()] = entry
				at += data[at]
			return found

		volume = extent(16, SECTOR)
		root = directory(volume[156:190]) if volume[1:6] == b"CD001" else {}
		if "VIDEO_TS" not in root:
			raise ValueError("no VIDEO_TS that can be read in this image")
		tables = {n: extent(int.from_bytes(e[2:6], "little"), int.from_bytes(e[10:14], "little")) if n.endswith(("IFO", "BUP")) else b"" for n, e in directory(root["VIDEO_TS"]).items()}
		more = sorted(n for n, e in root.items() if n not in COMPANIONS and not (n == "AUDIO_TS" and not directory(e)))
		return {n: (lambda d=d: d) for n, d in tables.items()}, more


def chains(data):
	"""The program chains of a title set, {number: chain}. A table that is cut off or empty raises LookupError or ValueError."""
	at, found = number(data, 0xCC) * SECTOR, {}
	for n in range(1, number(data, at, 2) + 1):
		c = at + number(data, at + 8 * n + 4)
		cells = [c + number(data, c + 0xE8, 2) + 24 * k for k in range(data[c + 3])]
		if len(data) < max(c + 0xEC, *(x + 24 for x in cells), 0):
			raise ValueError(f"program chain {n} is cut off")
		found[n] = {
			"title": data[at + 8 * n] & 0x7F,
			"seconds": playing_time(data[c + 4 : c + 8]),
			"sound": sum(data[c + 0x0C + 2 * k] >> 7 for k in range(8)),
			"subtitles": sum(data[c + 0x1C + 4 * k] >> 7 for k in range(32)),
			"still": data[c + 0xA2] or any(data[x + 2] for x in cells),
			"cells": [(number(data, x + 8), number(data, x + 20)) for x in cells],
		}
	if not found:
		raise ValueError("a title set without a program chain")
	return found


def trifle(seconds, pieces, still):
	"""Whether a piece of film is too short to miss. A second of a DVD has at most some 600 sectors; a still picture has no length."""
	return bool(pieces) and seconds < 1 and not still and sum(b - a + 1 for _, a, b in pieces) < 1000


def within(part, whole):
	return bool(part) and all(any(c == k and x <= a and b <= y for k, x, y in whole) for c, a, b in part)


def dvd_titles(files):
	"""The titles of a DVD from {name: a function that reads it}, and its film that no title plays. The pieces of a title are its
	cells: (title set, first sector, last sector)."""

	def table(name, mark, read):
		for kind in ("IFO", "BUP"):
			if f"{name}.{kind}" in files and (data := files[f"{name}.{kind}"]())[:12] == mark:
				try:
					return data, read(data)
				except (LookupError, ValueError):
					continue
		raise ValueError(f"no {name}.IFO or .BUP that can be read")

	def entries(data):
		at = number(data, 0xC4) * SECTOR
		found = [data[at + 8 + 12 * i :][:12] for i in range(number(data, at, 2))]
		if not found or len(found[-1]) < 12:
			raise ValueError("no titles")
		return found

	_, listed = table("VIDEO_TS", b"DVDVIDEO-VMG", entries)
	sets, found = {}, []
	for i, entry in enumerate(listed, 1):
		chapters, vts, own = number(entry, 2, 2), entry[6], entry[7]
		if vts not in sets:
			sets[vts] = table(f"VTS_{vts:02d}_0", b"DVDVIDEO-VTS", chains)
		data, every = sets[vts]
		marks = number(data, 0xC8) * SECTOR
		first = marks + number(data, marks + 8 + 4 * (own - 1))
		# A chain belongs to a title when a chapter names it, or when it carries the title's number.
		named = {number(data, first + 4 * c, 2) for c in range(chapters)}
		mine = [c for n, c in every.items() if n in named or c["title"] == own]
		title = {k: max((c[k] for c in mine), default=0) for k in ("sound", "subtitles", "still")}
		seconds, pieces = sum(c["seconds"] for c in mine), {(vts, *x) for c in mine for x in c["cells"]}
		found.append({"title": i, "seconds": seconds, "chapters": chapters, "angles": entry[1], **title, "pieces": pieces, "trifle": trifle(seconds, pieces, title["still"])})
	unused = sorted({n[:6] for n in files if n.startswith("VTS_") and int(n[4:6]) not in sets})
	played = {x for t in found for x in t["pieces"]}
	for vts, (_, every) in sorted(sets.items()):
		for n, c in every.items():
			pieces = {(vts, *x) for x in c["cells"]}
			if pieces and not within(pieces, played) and not trifle(c["seconds"], pieces, c["still"]):
				unused.append(f"program chain {n} of VTS_{vts:02d} ({c['seconds']:.0f} s)")
	return found, unused


def bluray_titles(bdmv):
	"""The playlists of a Blu-ray, and its clips that none of them plays. The pieces of a title are its clips, with where they
	start and end, in 45,000ths of a second."""
	folders = {p.name.upper(): p for p in bdmv.iterdir()}
	found, used = [], set()
	for path in sorted(folders["PLAYLIST"].glob("*.[mM][pP][lL][sS]")):
		data = path.read_bytes()
		if data[:4] != b"MPLS":
			raise ValueError(f"{path.name} is no playlist")
		at, items = number(data, 8), {}
		title = {"title": int(path.stem), "chapters": None, "angles": 1, "sound": 0, "subtitles": 0, "still": 0}
		item = at + 10
		for _ in range(number(data, at + 6, 2)):
			body, clips = item + 2, [data[item + 2 : item + 7].decode("latin-1")]
			start, end, streams = number(data, body + 12), number(data, body + 16), body + 32
			if data[body + 10] >> 4 & 1:
				title["angles"] = max(title["angles"], data[streams])
				clips += [data[streams + 2 + 10 * k :][:5].decode("latin-1") for k in range(data[streams] - 1)]
				streams += 2 + 10 * (data[streams] - 1)
			for k, v in (("sound", data[streams + 5]), ("subtitles", data[streams + 6]), ("still", data[body + 29])):
				title[k] = max(title[k], v)
			items[clips[0], start, end] = (end - start) / 45000
			used |= set(clips)
			item = body + number(data, item, 2)
		seconds = sum(items.values())
		found.append({**title, "seconds": seconds, "pieces": set(items), "trifle": seconds < 1 and not title["still"]})
	unused = sorted(p.name for p in folders["STREAM"].iterdir() if p.is_file() and p.stem not in used)
	return found, unused


def titles(disc):
	"""(the titles that need a row, {title: why it needs none}, what is on the disc and in no title). Raises ValueError or
	LookupError when the disc can't say."""
	inside = {p.name.upper(): p for p in disc.iterdir()} if disc.is_dir() else {}
	bdmv, more = disc if disc.name.upper() == "BDMV" and disc.is_dir() else inside.get("BDMV"), []
	if disc.is_file():
		files, more = image_files(disc)
		found, unused = dvd_titles(files)
	elif bdmv and "VIDEO_TS" not in inside:
		found, unused = bluray_titles(bdmv)
	else:
		folder = inside.get("VIDEO_TS", disc)
		found, unused = dvd_titles({p.name.upper(): p.read_bytes for p in (folder.iterdir() if folder.is_dir() else inside.values()) if DVD_FILE.fullmatch(p.name)})

	def holds(u, t):
		"""Whether title u has all that is in title t. Of two that are the same, the first holds the other."""
		if u is t or any(u[k] < t[k] for k in ("angles", "sound", "subtitles")) or not within(t["pieces"], u["pieces"]):
			return False
		same = within(u["pieces"], t["pieces"]) and all(u[k] == t[k] for k in ("angles", "sound", "subtitles"))
		return not same or u["title"] < t["title"]

	left = {}
	for t in found:
		whole = next((u for u in found if holds(u, t)), None)
		if whole:
			left[t["title"]] = f"only plays what is in title {whole['title']}"
		elif t["trifle"]:
			left[t["title"]] = "lasts under a second"
	rows = [{**t, "seconds": round(t["seconds"], 1)} for t in found if t["title"] not in left]
	if not rows:
		raise ValueError("its table has no title that lasts")
	return rows, left, unused + more


def main(argv):
	if len(argv) != 1 or not Path(argv[0]).exists():
		print(__doc__)
		return 1
	try:
		found, left, unused = titles(Path(argv[0]))
	except (OSError, ValueError, LookupError) as e:
		print(f"no title table: {e!r}")
		return 1
	for t in found:
		more = [f"{t['chapters']} chapters"] * bool(t["chapters"]) + [f"{t['sound']} sound tracks", f"{t['subtitles']} subtitles"] + [f"{t['angles']} ANGLES, each a rip of its own"] * (t["angles"] > 1)
		print(json.dumps({"title": t["title"], "seconds": t["seconds"], "files": []}) + "  " + ", ".join(more))
	for n, why in sorted(left.items()):
		print(f"title {n} {why}: no row")
	for name in unused:
		print(f"{name} is on the disc and in no title: look at it")
	return 0


if __name__ == "__main__":
	sys.stdout.reconfigure(encoding="utf-8")
	sys.exit(main(sys.argv[1:]))
