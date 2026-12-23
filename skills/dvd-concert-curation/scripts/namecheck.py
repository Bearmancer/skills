"""List what is misnamed or left over under a folder. Reads only.

uv run namecheck.py [--library] <folder> [<folder> ...]

- An MKV with a MakeMKV default name, or with a key or nickname in its name.
- An MKV whose stored titles differ from its name, once key and nickname are taken out of the titles.
- An MKV whose chapters repeat two or more files beside it: a whole-disc file under any name. This needs chapters.
- A VIDEO_TS folder, or a disc file (.vob .ifo .bup .iso .m2ts).
- A path over 240 characters.
- A folder that holds only images, unless its name says art (Scans, Booklet, ...).
- A folder directly under a given one that has a tags.json and doesn't start with its recording years. With --library
  (for a genre folder of the library), every such folder with content.

Exit 0 = clean, 1 = findings, 2 = a folder does not exist.
"""

import json
import os
import re
import sys
from pathlib import Path

from curate import KEY_RX, NICKNAME_RX, QUOTED_RX, global_title, plain, probe_header, run, title_atoms

DEFAULT_RX = re.compile(r"(?i)^(?:title[ _]?t?\d+|.+_t\d{1,3})$")
DATE = r"\d{4}(?:-\d{2}(?:-\d{2})?)?"
YEARS_RX = re.compile(rf"^{DATE}(?: to {DATE})? - \S")
PATH_BUDGET = 240
DISC_EXT = {".vob", ".ifo", ".bup", ".iso", ".m2ts"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".pdf"}
ART_DIRS = {"scans", "booklet", "images", "posters", "covers", "artwork"}


def titles(path):
	_, text = run(["mkvmerge", "-J", path], check=True)
	return json.loads(text)["container"].get("properties", {}).get("title"), global_title(path)


def reason(path, read):
	if DEFAULT_RX.match(path.stem):
		return "default name"
	if KEY_RX.search(path.stem) or QUOTED_RX.search(path.stem) or NICKNAME_RX.search(path.stem):
		return "filename carries a key or nickname"
	try:
		return None if tuple(plain(t) for t in read(path)) == (path.stem, path.stem) else "title differs from filename"
	except Exception as e:
		return f"unreadable: {e}"


def chapter_lengths(path):
	starts = [a["start"] for a in title_atoms(path)]
	ends = [*starts[1:], probe_header(path)["seconds"]]
	return [e - s for s, e in zip(starts or [0.0], ends)]


def repeats(folder, slack=2.0):
	whole = set()
	for name, own in folder.items():
		used, held = set(), 0
		for other, part in folder.items():
			if other == name or not 0 < len(part) < len(own):
				continue
			for i in range(len(own) - len(part) + 1):
				run_ = set(range(i, i + len(part)))
				if not run_ & used and all(abs(own[i + k] - v) <= slack for k, v in enumerate(part)):
					used |= run_
					held += 1
					break
		if len(own) > 2 and held > 1 and sum(own[i] for i in used) >= 0.6 * sum(own):
			whole.add(name)
	return whole


def walk(root):
	"""Every folder and file under root. A folder that can't be read is a stop, never an empty one."""

	def stop(error):
		raise error

	dirs, files = [], []
	for here, subs, names in os.walk(root, onerror=stop):
		dirs += [Path(here, d) for d in subs]
		files += [Path(here, n) for n in names]
	return sorted(dirs), sorted(files)


def image_only(root, files):
	"""Folders under root whose files are all images, outside a named art folder; the outermost such folder only."""
	exts = {}
	for p in files:
		for d in p.parents:
			exts.setdefault(d, set()).add(p.suffix.lower())
			if d == root:
				break
	hits = sorted(d for d, e in exts.items() if e <= IMAGE_EXT and d.name.lower() not in ART_DIRS)
	return [d for d in hits if not any(o in d.parents for o in hits)]


def census(roots, read=titles, lengths=chapter_lengths, library=False):
	folders, below, every = {}, {}, {}
	for root in roots:
		below[root], every[root] = walk(root)
	for p in (p for files in every.values() for p in files if p.suffix.lower() == ".mkv"):
		folders.setdefault(p.parent, []).append(p)
	found = [(p, "disc structure left") for root in roots for p in (root, *below[root]) if p.name.upper() == "VIDEO_TS"]
	found += [(d, "folder name lacks recording years") for root in roots for d in sorted(root.iterdir()) if d.is_dir() and ((d / "tags.json").is_file() or (library and any(d in p.parents for p in every[root]))) and not YEARS_RX.match(d.name)]
	found += [(p, f"path over {PATH_BUDGET} characters") for files in every.values() for p in files if len(str(p)) > PATH_BUDGET]
	found += [(p, "disc image file left") for files in every.values() for p in files if p.suffix.lower() in DISC_EXT]
	found += [(d, "folder holds only images") for root, files in every.items() for d in image_only(root, files)]
	for files in folders.values():
		sizes = {}
		for p in files:
			if why := reason(p, read):
				found.append((p, why))
			try:
				sizes[p] = lengths(p)
			except Exception as e:
				found.append((p, f"unreadable chapters: {e}"))
		found += [(p, "repeats sibling files (whole disc)") for p in sorted(repeats(sizes))]
	return found


def main(argv):
	library = "--library" in argv
	roots = [Path(a).absolute() for a in argv if a != "--library"]
	missing = [str(r) for r in roots if not r.is_dir()]
	if missing or not roots:
		print("missing folder: " + ", ".join(missing) if missing else __doc__)
		return 2
	found = census(roots, library=library)
	folder = None
	for path, why in found:
		if path.parent != folder:
			folder = path.parent
			print(folder)
		print(f"  {why}: {path.name}")
	print(f"{len(found)} finding(s)")
	return int(bool(found))


if __name__ == "__main__":
	sys.stdout.reconfigure(encoding="utf-8")
	sys.exit(main(sys.argv[1:]))
