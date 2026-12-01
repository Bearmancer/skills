import sys, json
from pathlib import Path
from mutagen.flac import FLAC

root, out = Path(sys.argv[1]), Path(sys.argv[2])
data = {}
for p in sorted(root.rglob("*.flac")):
    try:
        data[str(p)] = {k: list(v) for k, v in (FLAC(str(p)).tags or {}).items()}
    except Exception as e:
        data[str(p)] = {"ERROR": [f"{type(e).__name__}: {e}"]}
out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
print(f"{len(data)} flac -> {out}")
