"""The key-rotation command (stdlib only). Commands: `rotate.py --help`; client entry line: SKILL.md."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rotation.core import main  # noqa: E402

if __name__ == "__main__":
	raise SystemExit(main())
