"""What of a folder is an original disc, and which titles a DVD has.

uv run disc.py <the disc's folder, its VIDEO_TS, or a folder with loose disc files>

Prints one `discTitles` row for each title in the DVD's own table, to complete with `files` or `loss`. Reads only.
A Blu-ray or an .iso has no table that this reads: list those with MakeMKV. Exit 0 = printed, 1 = no table.
"""

import json
import sys
from pathlib import Path

FOLDERS = {"VIDEO_TS", "BDMV", "CERTIFICATE", "AACS", "ANY!", "MAKEMKV", "JACKET_P"}
LOOSE = {".vob", ".ifo", ".bup"}


def parts(disc):
	"""The files and folders of `disc` that are the disc itself. Scans, covers and notes beside them are not, nor is an AUDIO_TS
	with files in it: its titles are in no list."""
	if disc.is_file() or disc.name.upper() in FOLDERS:
		return [disc]
	inside = sorted(disc.iterdir())
	folders = [p for p in inside if p.is_dir() and (p.name.upper() in FOLDERS or p.name.upper() == "AUDIO_TS" and not any(p.iterdir()))]
	return folders if any(p.name.upper() in ("VIDEO_TS", "BDMV") for p in folders) else [p for p in inside if p.is_file() and p.suffix.lower() in LOOSE]


def refusal(disc, folders):
	"""Why `disc` may not be deleted as an original disc, or None. `folders` are the places of the works."""
	if not disc.exists():
		return "it isn't there"
	if disc.is_file():
		return None if disc.suffix.lower() == ".iso" else "a file that is not an .iso"
	found = parts(disc)
	if not found:
		return "no VIDEO_TS, BDMV or loose disc files in it"
	if any(p.is_symlink() or p.is_junction() for p in (disc, *found)):
		return "a link to another place"
	for p in found:
		if any(p.resolve() in (f.resolve(), *f.resolve().parents) for f in folders):
			return f"{p.name} holds the folder of the works"
		if p.is_dir() and next(p.rglob("*.mkv"), None):
			return f"{p.name} holds MKV files"
	return None


def number(data, at, size=4):
	return int.from_bytes(data[at : at + size])


def playing_time(bcd):
	h, m, s, f = (((b >> 4) * 10 + (b & 15)) for b in (*bcd[:3], bcd[3] & 0x3F))
	return h * 3600 + m * 60 + s + f / (30 if bcd[3] >> 6 == 3 else 25)


def dvd_titles(disc):
	"""[{"title", "seconds", "chapters"}] from the DVD's title table, or None when `disc` is no DVD folder."""
	files = {p.name.upper(): p for d in (disc, *(p for p in (disc.iterdir() if disc.is_dir() else ()) if p.name.upper() == "VIDEO_TS")) if d.is_dir() for p in d.iterdir()}
	if "VIDEO_TS.IFO" not in files:
		return None
	top = files["VIDEO_TS.IFO"].read_bytes()
	if top[:12] != b"DVDVIDEO-VMG":
		raise ValueError("VIDEO_TS.IFO is no DVD title table")
	table, sets, found = number(top, 0xC4) * 2048, {}, []
	for i in range(number(top, table, 2)):
		entry = top[table + 8 + 12 * i :][:12]
		chapters, vts, own = number(entry, 2, 2), entry[6], entry[7]
		data = sets.setdefault(vts, None) or files[f"VTS_{vts:02d}_0.IFO"].read_bytes()
		sets[vts] = data
		parts_at, programs = number(data, 0xC8) * 2048, number(data, 0xCC) * 2048
		first = parts_at + number(data, parts_at + 8 + 4 * (own - 1))
		chains = dict.fromkeys(number(data, first + 4 * c, 2) for c in range(chapters))
		length = sum(playing_time(data[programs + number(data, programs + 12 + 8 * (n - 1)) + 4 :][:4]) for n in chains)
		found.append({"title": i + 1, "seconds": round(length, 1), "chapters": chapters})
	return found


def main(argv):
	table = dvd_titles(Path(argv[0])) if len(argv) == 1 and Path(argv[0]).exists() else None
	if table is None:
		print("no DVD title table there" if len(argv) == 1 else __doc__)
		return 1
	for t in table:
		print(json.dumps({"title": t["title"], "seconds": t["seconds"], "files": []}) + f"  {t['chapters']} chapters")
	return 0


if __name__ == "__main__":
	sys.stdout.reconfigure(encoding="utf-8")
	sys.exit(main(sys.argv[1:]))
