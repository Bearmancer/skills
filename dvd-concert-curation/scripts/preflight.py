"""Preflight one disc folder: tools, space, census, one-heavy-job-per-volume.

uv run scripts/preflight.py <folder> [--allow-contended]
Writes preflight.json in the folder. Exit 0 ok, 1 contended, 2 bad folder.
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

from curate import mkv_tool

LIBRARY = Path(os.environ.get("DVD_LIBRARY", "G:/My Drive/Music/Concerts"))
STAGING = Path(os.environ.get("DVD_STAGING", str(Path(os.environ.get("TEMP", ".")) / "dvd-staging")))

HEAVY = ("ffmpeg", "makemkvcon64")
TOOLS = ("ffmpeg", "ffprobe", "mkvmerge", "mkvextract", "mkvpropedit")

def heavy_jobs(volume):
    ps = ("Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'ffmpeg|makemkvcon64' } "
          "| Select-Object ProcessId,Name,CommandLine | ConvertTo-Json -Compress")
    out = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps],
                         capture_output=True, text=True, timeout=60).stdout.strip()
    if not out:
        return []
    rows = json.loads(out)
    rows = rows if isinstance(rows, list) else [rows]
    vol = volume.lower()
    def on_volume(cmd):
        cmd = (cmd or "").lower()
        cmd = cmd.split(".exe", 1)[-1]
        return vol in cmd
    return [{"pid": r["ProcessId"], "name": r["Name"]} for r in rows
            if on_volume(r.get("CommandLine"))]

def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1 or not Path(args[0]).is_dir():
        print("FAIL: folder missing"); return 2
    folder = Path(args[0]).resolve()
    volume = folder.drive or folder.anchor
    jobs = heavy_jobs(volume)
    source_bytes = sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())
    required = 3 * source_bytes
    staging_free = shutil.disk_usage(STAGING.anchor).free if STAGING.anchor else 0
    staged = [p.name for p in STAGING.iterdir()] if STAGING.is_dir() else []
    snap = {
        "library": str(LIBRARY), "raw": str(LIBRARY / "Raw"), "staging": str(STAGING),
        "stagingFreeBytes": staging_free, "stagingRequiredBytes": required,
        "stagingOccupants": staged,
        "folder": str(folder), "volume": volume,
        "tools": {t: bool(shutil.which(t) or Path(mkv_tool(t)).is_file()) for t in TOOLS},
        "freeBytes": shutil.disk_usage(folder).free,
        "videoTs": sum(1 for _ in folder.rglob("VIDEO_TS")),
        "mkv": sum(1 for _ in folder.rglob("*.mkv")),
        "heavyJobsOnVolume": jobs,
    }
    (folder / "preflight.json").write_text(json.dumps(snap, indent=1), encoding="utf-8")
    print(json.dumps(snap))
    if jobs and "--allow-contended" not in argv:
        print("FAIL: heavy job already on " + volume); return 1
    if staging_free < required:
        print(f"FAIL: staging needs {required} free, has {staging_free}; queue, never spill"); return 1
    if staged:
        print("FAIL: staging not empty: " + ", ".join(staged)); return 1
    if not all(snap["tools"].values()):
        print("FAIL: missing tool"); return 1
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
