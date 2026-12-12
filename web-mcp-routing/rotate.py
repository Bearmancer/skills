"""The key-rotation command: `uv run <skill dir>/rotate.py ...` (stdlib only).

`rotate.py --service <pool> --client claude|opencode|cli --run <program> [args...]` launches a program with
the pool's active key read afresh. The other flags and subcommands are listed by `rotate.py --help`.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rotation.core import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
