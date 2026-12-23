"""What of a folder is an original disc, and which titles the disc itself says it has.

uv run disc.py <VIDEO_TS or BDMV, the folder that holds it, a folder with loose DVD files, or the .iso of a DVD>

Prints one `discTitles` row for each title, to complete with `files` or `loss`. A title that only plays parts of another one
(the disc twice, "play all") needs no row, nor does one under a second. Title n of a Blu-ray is its playlist n. Reads only.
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
FOREIGN = {".mkv", ".mp4", ".m4v", ".avi", ".mov", ".ts", ".iso", ".flac", ".wav", ".mp3", ".ape", ".dsf", ".dff"}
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
		strange = (x for x in p.rglob("*") if x.suffix.lower() in FOREIGN or p.name.upper() == "VIDEO_TS" and not DVD_FILE.fullmatch(x.name) and x.name.upper() not in WINDOWS_FILES)
		if p.is_dir() and (other := next(strange, None)):
			return f"{other.relative_to(disc.parent)} is no file of a disc: look at it and move it"
	return None


def number(data, at, size=4):
	return int.from_bytes(data[at : at + size])


def playing_time(bcd):
	h, m, s, f = (((b >> 4) * 10 + (b & 15)) for b in (*bcd[:3], bcd[3] & 0x3F))
	return h * 3600 + m * 60 + s + f / (30 if bcd[3] >> 6 == 3 else 25)


def image_files(path):
	"""The files of VIDEO_TS in a DVD image, by its ISO 9660 directory: {name: a function that reads it}."""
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
				found[entry[33 : 33 + entry[32]].decode("latin-1").split(";")[0].upper()] = entry
				at += data[at]
			return found

		volume = extent(16, SECTOR)
		root = directory(volume[156:190]) if volume[1:6] == b"CD001" else {}
		if "VIDEO_TS" not in root:
			raise ValueError("no VIDEO_TS that can be read in this image")
		tables = {n: extent(int.from_bytes(e[2:6], "little"), int.from_bytes(e[10:14], "little")) if n.endswith(("IFO", "BUP")) else b"" for n, e in directory(root["VIDEO_TS"]).items()}
		return {n: (lambda d=d: d) for n, d in tables.items()}


def dvd_titles(files):
	"""The titles of a DVD from {name: a function that reads it}. The pieces of a title are its cells, by their sectors."""

	def table(name, mark):
		for kind in ("IFO", "BUP"):
			if f"{name}.{kind}" in files and (data := files[f"{name}.{kind}"]())[:12] == mark:
				return data
		raise ValueError(f"no {name}.IFO or .BUP that can be read")

	top, sets, found = table("VIDEO_TS", b"DVDVIDEO-VMG"), {}, []
	at = number(top, 0xC4) * SECTOR
	for i in range(number(top, at, 2)):
		entry = top[at + 8 + 12 * i :][:12]
		chapters, vts, own = number(entry, 2, 2), entry[6], entry[7]
		if vts not in sets:
			sets[vts] = table(f"VTS_{vts:02d}_0", b"DVDVIDEO-VTS")
		data = sets[vts]
		marks, programs = number(data, 0xC8) * SECTOR, number(data, 0xCC) * SECTOR
		first = marks + number(data, marks + 8 + 4 * (own - 1))
		chains = {n: (data[programs + 8 * n] & 0x7F, programs + number(data, programs + 8 * n + 4)) for n in range(1, number(data, programs, 2) + 1)}
		# A chain belongs to a title when a chapter names it, or when it carries the title's number.
		named = {number(data, first + 4 * c, 2) for c in range(chapters)}
		mine = [chain for n, (title, chain) in chains.items() if n in named or title == own]
		pieces = {(vts, number(data, cell + 8), number(data, cell + 20)) for c in mine for k in range(data[c + 3]) for cell in (c + number(data, c + 0xE8, 2) + 24 * k,)}
		sound = max((sum(data[c + 0x0C + 2 * k] >> 7 for k in range(8)) for c in mine), default=0)
		found.append({"title": i + 1, "seconds": sum(playing_time(data[c + 4 :][:4]) for c in mine), "chapters": chapters, "angles": entry[1], "sound": sound, "pieces": pieces})
	unused = sorted({n[:6] for n in files if n.startswith("VTS_") and int(n[4:6]) not in sets})
	return found, unused


def bluray_titles(bdmv):
	"""The playlists of a Blu-ray. The pieces of a title are its clips, with where they start and end."""
	folders = {p.name.upper(): p for p in bdmv.iterdir()}
	found, used = [], set()
	for path in sorted(folders["PLAYLIST"].glob("*.[mM][pP][lL][sS]")):
		data = path.read_bytes()
		if data[:4] != b"MPLS":
			raise ValueError(f"{path.name} is no playlist")
		at, items, sound, angles = number(data, 8), {}, 0, 1
		item = at + 10
		for _ in range(number(data, at + 6, 2)):
			body, clips = item + 2, [data[item + 2 : item + 7].decode("latin-1")]
			start, end, streams = number(data, body + 12), number(data, body + 16), body + 32
			if data[body + 10] >> 4 & 1:
				angles = max(angles, data[streams])
				clips += [data[streams + 2 + 10 * k :][:5].decode("latin-1") for k in range(data[streams] - 1)]
				streams += 2 + 10 * (data[streams] - 1)
			sound = max(sound, data[streams + 5])
			items[clips[0], start, end] = (end - start) / 45000
			used |= set(clips)
			item = body + number(data, item, 2)
		found.append({"title": int(path.stem), "seconds": sum(items.values()), "chapters": None, "angles": angles, "sound": sound, "pieces": set(items)})
	unused = sorted(p.name for p in folders["STREAM"].iterdir() if p.is_file() and p.stem not in used)
	return found, unused


def titles(disc):
	"""(the titles that need a row, {title: why it needs none}, the film files that no title plays). Raises ValueError when the disc can't say."""
	inside = {p.name.upper(): p for p in disc.iterdir()} if disc.is_dir() else {}
	bdmv = disc if disc.name.upper() == "BDMV" and disc.is_dir() else inside.get("BDMV")
	if disc.is_file():
		found, unused = dvd_titles(image_files(disc))
	elif bdmv and "VIDEO_TS" not in inside:
		found, unused = bluray_titles(bdmv)
	else:
		folder = inside.get("VIDEO_TS", disc)
		found, unused = dvd_titles({p.name.upper(): p.read_bytes for p in (folder.iterdir() if folder.is_dir() else inside.values()) if DVD_FILE.fullmatch(p.name)})
	left = {}
	for t in found:
		whole = next((u for u in found if u is not t and t["pieces"] and t["pieces"] <= u["pieces"] and (t["pieces"] != u["pieces"] or u["title"] < t["title"])), None)
		if whole:
			left[t["title"]] = f"only plays what is in title {whole['title']}"
		elif t["seconds"] < 1:
			left[t["title"]] = "lasts under a second"
	return [{**t, "seconds": round(t["seconds"], 1)} for t in found if t["title"] not in left], left, unused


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
		more = [f"{t['chapters']} chapters"] * bool(t["chapters"]) + [f"{t['sound']} sound tracks"] + [f"{t['angles']} ANGLES, each a rip of its own"] * (t["angles"] > 1)
		print(json.dumps({"title": t["title"], "seconds": t["seconds"], "files": []}) + "  " + ", ".join(more))
	for n, why in sorted(left.items()):
		print(f"title {n} {why}: no row")
	for name in unused:
		print(f"{name} is in no title: look at it")
	return 0


if __name__ == "__main__":
	sys.stdout.reconfigure(encoding="utf-8")
	sys.exit(main(sys.argv[1:]))
