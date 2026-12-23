"""Check that the files a ticket names are on disk, with the sizes it recorded. Reads only.

uv run closecheck.py <path>[=<bytes>] [<path>[=<bytes>] ...]

This proves that the files are there, not that they hold the whole disc: that proof is the run log's.
Exit 0 = every path is there and matches its size, 1 = one is missing or different, 2 = no path given.
"""

import sys
from pathlib import Path


def main(argv):
	if not argv:
		print(__doc__)
		return 2
	bad = 0
	for arg in argv:
		head, _, tail = arg.rpartition("=")
		path, size = (Path(head), int(tail)) if head and tail.isdigit() else (Path(arg), None)
		state = "MISSING" if not path.exists() else "SIZE" if size is not None and path.stat().st_size != size else "ok"
		bad += state != "ok"
		print(f"{state}\t{path}")
	return int(bool(bad))


if __name__ == "__main__":
	sys.stdout.reconfigure(encoding="utf-8")
	sys.exit(main(sys.argv[1:]))
