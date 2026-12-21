"""Prove the files a ticket names exist on disk, with the sizes it recorded.

uv run scripts/closecheck.py <path>[=<bytes>] [<path>[=<bytes>] ...]

Exit 0 = every path exists (and matches its size when given), 1 = any missing or
different. Reads only. Run before marking a ticket Done and before dispatching on one.
"""

import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
bad = 0
for arg in sys.argv[1:]:
	path, _, size = arg.rpartition("=") if arg.rpartition("=")[2].isdigit() else (arg, "", "")
	p = Path(path)
	state = "MISSING" if not p.exists() else "SIZE" if size and p.stat().st_size != int(size) else "ok"
	bad += state != "ok"
	print(f"{state}\t{p}")
sys.exit(bad > 0)
