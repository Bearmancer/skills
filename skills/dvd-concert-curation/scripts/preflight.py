"""Check, before any heavy work on a disc, that the tools, the disk space and the volumes are ready.

uv run preflight.py <disc folder> [--allow-contended]

Staging is DVD_STAGING, else dvd-staging in the user's temp folder; this disc's work goes in a subfolder named like the
disc folder. Prints one JSON object, changes nothing. Exit 0 = ready, 1 = not now (each reason printed), 2 = a bad folder,
or the running jobs could not be listed.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

STAGING = Path(os.environ.get("DVD_STAGING") or Path(tempfile.gettempdir()) / "dvd-staging")
TOOLS = ("ffmpeg", "ffprobe", "mkvmerge", "mkvextract", "mkvpropedit")
JOBS = "$ErrorActionPreference = 'Stop'; @(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(ffmpeg|makemkvcon|mkvmerge)' } | Select-Object ProcessId, Name, CommandLine) | ConvertTo-Json -Compress"


def on_volume(command, volume):
	"""Whether a command line reads or writes a path on the volume. `-c:v` is no path on C:, and neither is the program's own."""
	args = (command or "").lower().split(".exe", 1)[-1]
	return bool(re.search(rf"(?<![\w-]){re.escape(volume.lower())}[\\/]", args))


def heavy_jobs(volumes):
	r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", JOBS], capture_output=True, text=True, timeout=60)
	if r.returncode:
		raise OSError(r.stderr.strip()[-300:])
	rows = json.loads(r.stdout.strip() or "[]")
	rows = rows if isinstance(rows, list) else [rows]
	return [{"pid": r["ProcessId"], "name": r["Name"], "volume": v} for r in rows for v in volumes if on_volume(r["CommandLine"], v)]


def free_bytes(path):
	return shutil.disk_usage(next(p for p in (path, *path.parents) if p.exists())).free


def reasons(snap, allow_contended=False):
	found = []
	if snap["heavyJobs"] and not allow_contended:
		found.append("a heavy job already runs on " + ", ".join(sorted({j["volume"] for j in snap["heavyJobs"]})) + "; queue this disc")
	if snap["stagingFreeBytes"] < snap["stagingRequiredBytes"]:
		found.append(f"staging needs {snap['stagingRequiredBytes']:,} B free, has {snap['stagingFreeBytes']:,} B; queue this disc, never stage on another drive")
	if snap["stagingOccupants"]:
		found.append("staging holds another disc: " + ", ".join(snap["stagingOccupants"]) + "; finish it first")
	missing = [t for t, there in snap["tools"].items() if not there]
	if missing:
		found.append("not on PATH: " + ", ".join(missing))
	return found


def main(argv):
	args = [a for a in argv if a != "--allow-contended"]
	if len(args) != 1 or not Path(args[0]).is_dir():
		print("folder missing: " + args[0] if len(args) == 1 else __doc__)
		return 2
	folder = Path(args[0]).resolve()
	volumes = sorted({p.drive or p.anchor for p in (folder, STAGING.resolve())})
	try:
		jobs = heavy_jobs(volumes)
	except (OSError, ValueError, subprocess.TimeoutExpired) as e:
		print(f"running jobs could not be listed: {e}")
		return 2
	files = [p for p in folder.rglob("*") if p.is_file()]
	staged = {p.name for p in STAGING.iterdir()} if STAGING.is_dir() else set()
	done = sum(p.stat().st_size for p in (STAGING / folder.name).rglob("*") if p.is_file()) if folder.name in staged else 0
	snap = {
		"folder": str(folder),
		"staging": str(STAGING / folder.name),
		"resumes": folder.name in staged,
		"stagingFreeBytes": free_bytes(STAGING),
		"stagingRequiredBytes": max(0, 3 * sum(p.stat().st_size for p in files) - done),
		"stagingOccupants": sorted(staged - {folder.name}),
		"tools": {t: bool(shutil.which(t)) for t in TOOLS},
		"heavyJobs": jobs,
		"videoTsFolders": sum(1 for _ in folder.rglob("VIDEO_TS")),
		"mkvFiles": sum(p.suffix.lower() == ".mkv" for p in files),
	}
	print(json.dumps(snap, ensure_ascii=False, indent=1))
	found = reasons(snap, "--allow-contended" in argv)
	for why in found:
		print("NOT READY: " + why)
	return int(bool(found))


if __name__ == "__main__":
	sys.stdout.reconfigure(encoding="utf-8")
	sys.exit(main(sys.argv[1:]))
