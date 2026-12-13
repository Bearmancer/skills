"""Summarize Emby server logs: emby_log.py [hours=96] [--grep REGEX].

Groups Error/Warn/Fatal lines and HTTP >= 400 responses; --grep prints matching lines with their exception lines.
Exits 1 if any timestamped line fails the header parse, so a format change cannot silently drop lines.
"""

import collections
import datetime
import pathlib
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
args = sys.argv[1:]
grep = re.compile(args.pop(args.index("--grep") + 1), re.I) if "--grep" in args else None
args = [a for a in args if a != "--grep"]
since = datetime.datetime.now() - datetime.timedelta(hours=int(args[0]) if args else 96)
exe = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-Process EmbyServer -ErrorAction SilentlyContinue | Select-Object -First 1).Path"], check=False, capture_output=True, text=True).stdout.strip()
root = pathlib.Path(exe).parent.parent if exe else pathlib.Path(r"E:\Programs\Emby-Server")
logs = root / "programdata" / "logs"
stamp = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d+ ")
head = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\.\d+ (\w+) (\S+?): (.*)$")
resp = re.compile(r"Response (\d{3}) to .*?Time: \d+ms\. (\w+) \S+?(/emby/[^?\s]*)")
groups, unparsed, hits = collections.OrderedDict(), [], 0


def norm(text):
    text = re.sub(r"[A-Z]:\\[^'\"]*", "<path>", text)
    return re.sub(r"\d+", "N", re.sub(r"\b[0-9a-f]{32}\b", "<id>", text))[:170]


files = sorted((p for p in logs.glob("embyserver*.txt") if datetime.datetime.fromtimestamp(p.stat().st_mtime) >= since), key=lambda p: p.stat().st_mtime)
for path in files:
    current, show = None, 0
    for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        m = head.match(line)
        if not m:
            if stamp.match(line):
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
                print(f"{path.name}:{n}: {re.sub(r'X-Emby-Token=[^&]+', 'X-Emby-Token=***', line)[:400]}")
            continue
        level, source, msg = m[2], re.sub(r"-[0-9A-Z]{13}:[0-9A-F]+$", "", m[3]), m[4]
        r = resp.search(msg)
        if r and int(r[1]) >= 400:
            key = f"HTTP {r[1]} {r[2]} {re.sub(r'/[0-9a-f]{32}|/\d+', '/N', r[3])}"
        elif level in ("Error", "Warn", "Fatal"):
            key = f"{level} {source}: {norm(msg)}"
        else:
            continue
        g = groups.setdefault(key, {"n": 0, "first": when, "last": when, "sample": msg[:300]})
        g["n"] += 1
        g["last"] = when
        current = key
if grep:
    print(f"hits={hits}")
else:
    print(f"files={len(files)} since={since:%Y-%m-%d %H:%M} groups={len(groups)}")
    for key, g in sorted(groups.items(), key=lambda kv: -kv[1]["n"]):
        print(f"\n[{g['n']}x] {g['first']:%m-%d %H:%M} .. {g['last']:%m-%d %H:%M}  {key}\n   e.g. {g['sample']}")
        if "exc" in g:
            print(f"   exc: {g['exc']}")
if unparsed:
    print(f"{len(unparsed)} timestamped lines failed the header parse; fix `head`:", *unparsed[:5], sep="\n", file=sys.stderr)
    sys.exit(1)
