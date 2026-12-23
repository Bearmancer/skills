"""What test_split.py and test_merge.py share: made-up rips, a runner and the tally."""

import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

fails = []


def expect(name, cond, seen=""):
	if not cond:
		fails.append(name)
		print(f"FAIL {name}\n{seen}")


def run(script, *args):
	r = subprocess.run([sys.executable, str(HERE / script), *map(str, args)], capture_output=True)
	return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def encode(path, seconds, tone=440):
	subprocess.run(
		[
			"ffmpeg",
			"-y",
			"-v",
			"error",
			"-f",
			"lavfi",
			"-i",
			"testsrc2=size=352x288:rate=25,noise=alls=30:allf=t",
			"-f",
			"lavfi",
			"-i",
			f"sine=frequency={tone}:sample_rate=48000",
			"-t",
			str(seconds),
			"-c:v",
			"mpeg2video",
			"-b:v",
			"3M",
			"-maxrate",
			"3M",
			"-bufsize",
			"2M",
			"-g",
			"12",
			"-c:a",
			"ac3",
			"-b:a",
			"192k",
			str(path),
		],
		check=True,
	)


def names(folder):
	return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else None


def finish():
	print("FAIL: " + "; ".join(fails) if fails else "PASS")
	sys.exit(bool(fails))
