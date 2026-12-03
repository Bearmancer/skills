"""Single gate before publish/purge: tests, then per-folder preflight+namecheck.

uv run scripts/check.py [<folder> ...]
"""

import subprocess, sys
from pathlib import Path

HERE = Path(__file__).parent


def run(argv):
    print("+", " ".join(argv), flush=True)
    return subprocess.run(argv).returncode


def main(argv):
    rc = 0
    for test in ("test_namecheck.py", "test_vacuum.py", "test_wholedisc.py"):
        rc |= run([sys.executable, str(HERE / test)])
    for folder in argv:
        rc |= run([sys.executable, str(HERE / "preflight.py"), folder])
        rc |= run([sys.executable, str(HERE / "namecheck.py"), folder])
    print("PASS" if rc == 0 else "FAIL")
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
