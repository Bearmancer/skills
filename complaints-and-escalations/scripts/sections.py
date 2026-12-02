"""Local lookup of Indian Act sections from the official PDFs, offline and instant.
Needs for build only: uv pip install pypdf
Usage: uv run sections.py get <act> <section> | find <act> <text> | acts | build
Acts: bns bnss bsa cpa. Section numbers are strings: 175, 6A. `build` downloads the PDFs, parses them and rewrites data/acts.json."""
import hashlib
import json
import re
import sys
import tempfile
import urllib.request
from datetime import date
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "acts.json"
SOURCES = {
    "bns": ("The Bharatiya Nyaya Sanhita, 2023 (45 of 2023)", "https://egazette.gov.in/WriteReadData/2023/250883.pdf", 358),
    "bnss": ("The Bharatiya Nagarik Suraksha Sanhita, 2023 (46 of 2023)", "https://egazette.gov.in/WriteReadData/2023/250884.pdf", 531),
    "bsa": ("The Bharatiya Sakshya Adhiniyam, 2023 (47 of 2023)", "https://egazette.gov.in/WriteReadData/2023/250882.pdf", 170),
    "cpa": ("The Consumer Protection Act, 2019 (35 of 2019)", "https://consumeraffairs.gov.in/public/upload/files/CP%20Act%202019_1732700731.pdf", 107),
}
START = re.compile(r"^(\d+)([A-Z]{0,2})\.\s*(.*)$")
STOP = re.compile(r"^THE (FIRST |SECOND |THIRD |FOURTH |FIFTH |SIXTH |SEVENTH )?SCHEDULE|^SCHEDULE")


def parse(text):
    secs, heads, last = {}, {}, None
    for raw in text.splitlines():
        line = raw.strip()
        m = START.match(line)
        if last and len(secs) > 40 and STOP.match(line):
            break
        if m:
            n, suf = int(m[1]), m[2]
            if n == 1 and not suf:
                for k, v in secs.items():
                    h = re.match(r"(.*?\.)(\s|$)", " ".join(v))
                    heads[k] = h[1] if h else " ".join(v)
                secs, last = {}, (1, "")
                secs["1"] = [m[3]]
                continue
            nxt = last and ((n == last[0] + 1 and not suf) or (n == last[0] and suf and suf > last[1]))
            if nxt:
                last = (n, suf)
                secs[f"{n}{suf}"] = [m[3]]
                continue
        if last:
            secs[f"{last[0]}{last[1]}"].append(line)
    return {k: {"heading": heads.get(k, ""), "text": "\n".join(v).strip()} for k, v in secs.items()}


def build():
    from pypdf import PdfReader
    out = {}
    for act, (title, url, expected) in SOURCES.items():
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / f"{act}.pdf"
            f.write_bytes(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=180).read())
            text = "\n".join((p.extract_text() or "") for p in PdfReader(f).pages)
            sha = hashlib.sha256(f.read_bytes()).hexdigest()
        secs = parse(text)
        print(f"{act}: {len(secs)} sections, expected {expected}")
        out[act] = {"title": title, "source": url, "sha256": sha, "built": date.today().isoformat(), "expected": expected, "sections": secs}
    DATA.parent.mkdir(exist_ok=True)
    DATA.write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")


cmd, *a = sys.argv[1:] or ["help"]
if cmd == "build":
    build()
    sys.exit()
acts = json.loads(DATA.read_text(encoding="utf-8"))
if cmd == "acts":
    for k, v in acts.items():
        print(k, v["title"], f"{len(v['sections'])} sections", "built", v["built"], v["source"])
elif cmd == "get" and len(a) == 2 and a[0] in acts:
    s = acts[a[0]]["sections"].get(a[1].upper())
    sys.exit(f"{a[0]} has no section {a[1]}") if not s else print(f"{acts[a[0]]['title']}, section {a[1].upper()}. {s['heading']}\n{s['text']}\n(built {acts[a[0]]['built']} from {acts[a[0]]['source']})")
elif cmd == "find" and len(a) == 2 and a[0] in acts:
    for k, v in acts[a[0]]["sections"].items():
        if a[1].lower() in v["text"].lower() or a[1].lower() in v["heading"].lower():
            print(k, v["heading"] or v["text"][:80].replace("\n", " "))
else:
    sys.exit(__doc__)
