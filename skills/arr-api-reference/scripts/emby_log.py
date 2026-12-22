"""Summarize this PC's Emby server log: uv run emby_log.py [hours=96] [--grep REGEX]

Groups the Error, Warn and Fatal lines and the HTTP answers of 400 and up. --grep prints the matching lines instead,
each with the stack lines under it. Keys and tokens print as ***. Exits 1 when a line with a time stamp does not parse,
so that a new log format cannot hide lines. Needs no package and no other file, so it can be copied to another PC.
"""

import argparse
import datetime
import os
import re
import subprocess
import sys
from pathlib import Path

STAMP = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d+ ")
HEAD = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\.\d+ (\w+) (\S+?): (.*)$")
RESPONSE = re.compile(r"Response (\d{3}) to .*?Time: \d+ms\. (\w+) \S+?(/emby/[^?\s]*)")
SECRET = re.compile(r"((?:X-Emby-Token|X-MediaBrowser-Token|api_key|AccessToken|Token|Pw|Password)\"?\s*[=:]\s*\"?)[^&\s\",]+", re.I)

# The running server, else what the autostart shortcut opens.
FIND = r"""
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$exe = Get-Process EmbyServer -ErrorAction Ignore | Select-Object -First 1 -ExpandProperty Path
if (-not $exe) {
    $exe = Get-ChildItem "$env:APPDATA\Microsoft\Windows\Start Menu\Programs", "$env:ProgramData\Microsoft\Windows\Start Menu\Programs" -Recurse -Filter '*Emby*.lnk' -ErrorAction Ignore |
        ForEach-Object { (New-Object -ComObject WScript.Shell).CreateShortcut($_.FullName).TargetPath } |
        Where-Object { $_ -match '\\system\\Emby\w*\.exe$' -and (Test-Path $_) } | Select-Object -First 1
}
$exe
"""


def emby_root():
	"""The folder that holds Emby's `system` and `programdata`, whether or not the server runs."""
	exe = subprocess.run(["powershell", "-NoProfile", "-Command", FIND], check=False, capture_output=True, encoding="utf-8").stdout.strip()
	candidates = [Path(exe).parent.parent] if exe else []
	candidates.append(Path(os.environ["APPDATA"]) / "Emby-Server")
	for root in candidates:
		if (root / "programdata" / "config" / "system.xml").is_file():
			return root
	raise FileNotFoundError("Emby not found: it is not running and no Start menu shortcut leads to it. Start it and run this again.")


def redact(text):
	return SECRET.sub(r"\1***", text)


def normalize(text):
	"""One wording for lines that differ only in a path, an id or a number."""
	text = re.sub(r"[A-Z]:\\[^'\"]*", "<path>", text)
	return re.sub(r"\d+", "N", re.sub(r"\b[0-9a-f]{32}\b", "<id>", text))[:170]


def scan(files, since, grep=None):
	"""(groups, unparsed lines, grep hits) of the log lines after `since`."""
	groups, unparsed, hits = {}, [], 0
	for path in files:
		current, show = None, 0
		for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
			line = redact(line)
			m = HEAD.match(line)
			if not m:
				if STAMP.match(line):
					unparsed.append(f"{path.name}:{n}: {line[:200]}")
				elif show:
					print("    " + line.strip()[:300])
					show -= 1
				if current and line.strip().startswith("System.") and "exc" not in groups[current]:
					groups[current]["exc"] = line.strip()[:260]
				continue
			current, show = None, 0
			when = datetime.datetime.strptime(m[1], "%Y-%m-%d %H:%M:%S")
			if when < since:
				continue
			if grep:
				if grep.search(line):
					hits += 1
					show = 5
					print(f"{path.name}:{n}: {line[:400]}")
				continue
			level, source, message = m[2], re.sub(r"-[0-9A-Z]{13}:[0-9A-F]+$", "", m[3]), m[4]
			response = RESPONSE.search(message)
			if response and int(response[1]) >= 400:
				route = re.sub(r"/[0-9a-f]{32}|/\d+", "/N", response[3])
				key = f"HTTP {response[1]} {response[2]} {route}"
			elif level in ("Error", "Warn", "Fatal"):
				key = f"{level} {source}: {normalize(message)}"
			else:
				continue
			group = groups.setdefault(key, {"n": 0, "first": when, "last": when, "sample": message[:300]})
			group["n"] += 1
			group["last"] = when
			current = key
	return groups, unparsed, hits


def main():
	sys.stdout.reconfigure(encoding="utf-8")
	parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	parser.add_argument("hours", nargs="?", type=int, default=96)
	parser.add_argument("--grep", type=lambda text: re.compile(text, re.I))
	args = parser.parse_args()
	since = datetime.datetime.now() - datetime.timedelta(hours=args.hours)
	logs = emby_root() / "programdata" / "logs"
	files = sorted((p for p in logs.glob("embyserver*.txt") if p.stat().st_mtime >= since.timestamp()), key=lambda p: p.stat().st_mtime)
	groups, unparsed, hits = scan(files, since, args.grep)
	if args.grep:
		print(f"hits={hits}")
	else:
		print(f"files={len(files)} since={since:%Y-%m-%d %H:%M} groups={len(groups)}")
		for key, g in sorted(groups.items(), key=lambda item: -item[1]["n"]):
			print(f"\n[{g['n']}x] {g['first']:%m-%d %H:%M} .. {g['last']:%m-%d %H:%M}  {key}\n   e.g. {g['sample']}")
			if "exc" in g:
				print(f"   exc: {g['exc']}")
	if unparsed:
		print(f"{len(unparsed)} lines with a time stamp did not parse; fix HEAD:", *unparsed[:5], sep="\n", file=sys.stderr)
		return 1
	return 0


if __name__ == "__main__":
	sys.exit(main())
