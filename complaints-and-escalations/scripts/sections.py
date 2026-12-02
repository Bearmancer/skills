"""Local lookup of Indian Act sections from official PDFs, offline and instant. Works for any Act you register; nothing is limited to the Acts already stored.
Needs for add and build only: uv pip install pypdf
Usage:
  uv run sections.py acts
  uv run sections.py get <act> <section>      section numbers are strings: 175, 6A
  uv run sections.py find <act> <text>
  uv run sections.py add <act> <pdf-url-or-path> [title]    parse any Act PDF (indiacode.nic.in, egazette.gov.in, a ministry site) and store it
  uv run sections.py build [act]              re-download and re-parse registered Acts after an amendment
Store: data/acts.json (source, sha256, build date and section count per Act). After add, compare the printed last section with the Act's real last section: a short parse means the PDF layout broke the numbering."""
import hashlib
import json
import re
import sys
import tempfile
import urllib.request
from datetime import date
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "acts.json"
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
                secs, last = {"1": [m[3]]}, (1, "")
                continue
            if last and ((n == last[0] + 1 and not suf) or (n == last[0] and suf and suf > last[1])):
                last = (n, suf)
                secs[f"{n}{suf}"] = [m[3]]
                continue
        if last:
            secs[f"{last[0]}{last[1]}"].append(line)
    return {k: {"heading": heads.get(k, ""), "text": "\n".join(v).strip()} for k, v in secs.items()}


def fetch(source):
    from pypdf import PdfReader
    if re.match(r"https?://", source):
        raw = urllib.request.urlopen(urllib.request.Request(source, headers={"User-Agent": "Mozilla/5.0"}), timeout=180).read()
    else:
        raw = Path(source).read_bytes()
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "a.pdf"
        f.write_bytes(raw)
        text = "\n".join((p.extract_text() or "") for p in PdfReader(f).pages)
    return text, hashlib.sha256(raw).hexdigest()


def register(store, act, source, title=None):
    text, sha = fetch(source)
    secs = parse(text)
    if not secs:
        sys.exit("no sections found: the PDF may be a scan or use an unusual numbering")
    guess = next((l.strip() for l in text.splitlines()[:6] if l.strip().upper().startswith("THE ")), act)
    last = list(secs)[-1]
    store[act] = {"title": title or store.get(act, {}).get("title") or guess, "source": source, "sha256": sha, "built": date.today().isoformat(), "sections": secs}
    print(f"{act}: {len(secs)} sections, last is {last}: {secs[last]['text'][:70]!r}")


cmd, *a = sys.argv[1:] or ["help"]
store = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else {}
if cmd in ("add", "build"):
    if cmd == "add" and len(a) >= 2:
        register(store, a[0].lower(), a[1], a[2] if len(a) > 2 else None)
    elif cmd == "build":
        for k in [x.lower() for x in a] or list(store):
            register(store, k, store[k]["source"])
    else:
        sys.exit(__doc__)
    DATA.parent.mkdir(exist_ok=True)
    DATA.write_text(json.dumps(store, ensure_ascii=False, indent=0), encoding="utf-8")
elif cmd == "acts":
    for k, v in store.items():
        print(k, v["title"], f"{len(v['sections'])} sections", "built", v["built"], v["source"])
elif cmd == "get" and len(a) == 2 and a[0] in store:
    s = store[a[0]]["sections"].get(a[1].upper())
    sys.exit(f"{a[0]} has no section {a[1]}") if not s else print(f"{store[a[0]]['title']}, section {a[1].upper()}. {s['heading']}\n{s['text']}\n(built {store[a[0]]['built']} from {store[a[0]]['source']})")
elif cmd == "find" and len(a) == 2 and a[0] in store:
    for k, v in store[a[0]]["sections"].items():
        if a[1].lower() in v["text"].lower() or a[1].lower() in v["heading"].lower():
            print(k, v["heading"] or v["text"][:80].replace("\n", " "))
else:
    sys.exit(__doc__)
