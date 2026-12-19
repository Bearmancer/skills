"""The key-rotation command (stdlib only): `python -I <skill dir>/rotate.py <command>`.

    run <vendor> --follow           MCP proxy for one keyed server (the client entry line)
    run <vendor> -- <program> ...   run a program once with the live key; exit 75 rotated, 69 all spent
    next <vendor>                   mark the live key spent until the 1st of next month
    state [<vendor>]                one usage call per key, marks and clears, checks both apps
    selfcheck [--list] [-k SUBSTR]  offline cases under a temp HOME

Client entry line: `<python.exe> -I <skill dir>/rotate.py run <vendor> --follow`.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rotation.core import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
