"""List MKVs that keep a MakeMKV default name or whose titles differ from the filename.

uv run scripts/namecheck.py <folder> [<folder> ...]

Exit 0 = clean, 1 = findings, 2 = a folder does not exist. Reads only.
"""
import json
import re
import sys
from pathlib import Path

from curate import global_title, run

DEFAULT_RX = re.compile(r"(?i)^(?:title[ _]?t?\d+|.+_t\d{1,3})$")


def titles(path):
    _, text = run(["mkvmerge", "-J", path], check=True)
    return json.loads(text)["container"].get("properties", {}).get("title"), global_title(path)


def reason(path, read):
    if DEFAULT_RX.match(path.stem):
        return "default name"
    try:
        return None if read(path) == (path.stem, path.stem) else "title differs from filename"
    except Exception as e:
        return f"unreadable: {e}"


def census(roots, read=titles):
    files = (p for root in roots for p in sorted(root.rglob("*")) if p.suffix.lower() == ".mkv" and p.is_file())
    return [(p, why) for p in files if (why := reason(p, read))]


def main(argv):
    roots = [Path(a) for a in argv]
    missing = [str(r) for r in roots if not r.is_dir()]
    if missing or not roots:
        print("missing folder: " + ", ".join(missing) if missing else __doc__)
        return 2
    found = census(roots)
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
