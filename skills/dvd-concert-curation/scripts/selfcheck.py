"""Run every test_*.py beside this file: `uv run selfcheck.py`. Exit 0 only when all pass.

The tests make their own small video files, so they need the tools of the real work on PATH: ffmpeg, ffprobe, mkvmerge,
mkvextract and mkvpropedit. Run it after one of those was updated.
"""

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def run(test):
	return test, subprocess.run([sys.executable, str(test)], capture_output=True, text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONUTF8": "1"})


failed = []
with ThreadPoolExecutor() as pool:
	for test, r in pool.map(run, sorted(Path(__file__).parent.glob("test_*.py"))):
		print(f"{'FAIL' if r.returncode else 'pass'}  {test.name}", flush=True)
		if r.returncode:
			failed.append(test.name)
			print((r.stdout + r.stderr)[-6000:], flush=True)
print("FAIL: " + ", ".join(failed) if failed else "PASS")
sys.exit(bool(failed))
