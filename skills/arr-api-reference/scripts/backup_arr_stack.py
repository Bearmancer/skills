"""Back up Sonarr, Radarr, Prowlarr, SABnzbd and qBittorrent to Google Drive: uv run backup_arr_stack.py

Each app makes its own backup, except qBittorrent, which has none: its config folder is zipped, which holds its
settings and not its list of torrents. The five zips land in
`My Drive\\Computer\\Configs`, on whichever drive letter holds that folder; it must exist already. One app that fails does
not stop the others. Prints each zip written, then each failure, and exits 1 if there was one.
Needs: uv pip install requests
"""

import os
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
from arr_scripts import APPDATA, PROGRAMDATA, arr_base_and_headers, sab_api, send

CONFIGS = Path("My Drive") / "Computer" / "Configs"
DRIVE_WAIT = 30
BACKUP_WAIT = 120


def find_configs_dir():
	"""Google Drive's Configs folder, or None. A streamed Drive has its letter only while Drive runs."""
	return next((folder for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ" if (folder := Path(f"{letter}:\\") / CONFIGS).is_dir()), None)


def drive_running():
	listing = subprocess.run(["tasklist", "/FI", "IMAGENAME eq GoogleDriveFS.exe", "/NH"], check=False, capture_output=True, text=True).stdout
	return "GoogleDriveFS.exe" in listing


def start_drive():
	"""Start the newest installed Drive: each update adds a version folder."""
	folder = Path(os.environ["ProgramFiles"]) / "Google" / "Drive File Stream"
	exes = sorted(folder.glob("*/GoogleDriveFS.exe"), key=lambda p: tuple(int(x) for x in p.parent.name.split(".") if x.isdigit()))
	if not exes:
		raise FileNotFoundError(f"no GoogleDriveFS.exe under {folder}")
	subprocess.Popen([str(exes[-1])])


def configs_dir():
	"""The Configs folder, with Drive running so that what lands there uploads."""
	if not drive_running():
		start_drive()
	for _ in range(DRIVE_WAIT):
		if folder := find_configs_dir():
			return folder
		time.sleep(1)
	raise FileNotFoundError(f"no drive letter has {CONFIGS}: sign in to Google Drive, or create the folder by hand")


def arr_backup(app):
	"""Have Sonarr, Radarr or Prowlarr make a backup, and return its zip."""
	base, headers = arr_base_and_headers(app)
	folder = PROGRAMDATA / app / (send("GET", f"{base}/config/host", headers=headers).json().get("backupFolder") or "Backups") / "manual"
	before = set(folder.glob("*.zip"))
	command = send("POST", f"{base}/command", headers=headers, json={"name": "Backup"}).json()["id"]
	for _ in range(BACKUP_WAIT):
		status = send("GET", f"{base}/command/{command}", headers=headers).json().get("status")
		if status not in ("queued", "started"):
			break
		time.sleep(1)
	if status != "completed":
		raise RuntimeError(f"its backup ended as {status!r}")
	made = set(folder.glob("*.zip")) - before
	if not made:
		raise FileNotFoundError(f"it says the backup is done, but there is no new zip in {folder}")
	return max(made, key=lambda p: p.stat().st_mtime)


def sab_backup():
	made = sab_api(mode="config", name="create_backup", timeout=60)["value"]
	if not made["result"]:
		raise RuntimeError("it could not write its backup; look in its log")
	return Path(made["message"])


def qbt_backup(target):
	folder = APPDATA / "qBittorrent"
	if not folder.is_dir():
		raise FileNotFoundError(f"no {folder}")
	with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
		for f in folder.rglob("*"):
			if f.is_file() and f.name != "lockfile":
				zf.write(f, f.relative_to(folder))


def backup_arr_stack():
	"""Returns ([zips written], {app: what went wrong})."""
	configs = configs_dir()
	now = datetime.now()

	def target(app):
		"""`<app> - <date>.zip`, with the time added on a later run that day: the earlier one may be the good one."""
		day = configs / f"{app} - {now:%Y-%m-%d}.zip"
		return configs / f"{app} - {now:%Y-%m-%d %H%M%S}.zip" if day.exists() else day

	written, failed = [], {}
	for app in ("Sonarr", "Radarr", "Prowlarr", "SABnzbd", "qBittorrent"):
		zip_ = target(app)
		try:
			if app == "qBittorrent":
				qbt_backup(zip_)
			else:
				shutil.copy2(sab_backup() if app == "SABnzbd" else arr_backup(app), zip_)
			with zipfile.ZipFile(zip_) as zf:
				if not zf.namelist() or zf.testzip():
					raise RuntimeError("the zip is empty or damaged")
			written.append(zip_)
		except Exception as error:  # one app's failure must not cost the others their backup
			failed[app] = f"{type(error).__name__}: {error}"
			zip_.unlink(missing_ok=True)
	return written, failed


def main():
	written, failed = backup_arr_stack()
	print(*written, sep="\n")
	for app, why in failed.items():
		print(f"FAILED {app}: {why}", file=sys.stderr)
	return 1 if failed else 0


if __name__ == "__main__":
	sys.exit(main())
