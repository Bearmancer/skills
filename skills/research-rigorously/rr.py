"""The research-rigorously command: `uv run <skill dir>/rr.py <command> ...`.

It needs no package beyond the standard library.
The modules under `scripts/` are imported as the `scripts` package (Python puts this file's
folder on the import path).
"""

from scripts.cli import main

if __name__ == "__main__":
	raise SystemExit(main())
