# /// script
# requires-python = ">=3.13"
# ///
import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".ruff_cache", ".codegraph", ".rigor", "dist", "build", ".omc", ".claude", "evals", "fixtures"}
DATED = re.compile(r"\b20\d\d[-/.]\d\d?([-/.]\d\d?)?\b|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2},? 20\d\d\b", re.IGNORECASE)
HISTORY = re.compile(r"\b(deprecated|superseded|addendum|amended|as of|previously|formerly|no longer)\b", re.IGNORECASE)
AGENT_DOCS = {"claude.md", "agents.md", "glossary.md", "gemini.md"}
ADR_PATH = re.compile(r"(^|/)(adr|adrs|decisions)(/|$)|(^|/)adr-?\d+", re.IGNORECASE)
M32 = 0xFFFFFFFF
PERMS = 32
DOC_COST = 8000
MAX_DOCS = 8


def fnv(s: str) -> int:
    h = 2166136261
    for ch in s:
        h ^= ord(ch)
        h = (h * 16777619) & M32
    return h


def imul(a: int, b: int) -> int:
    return (a * b) & M32


def mix(x: int, seed: int) -> int:
    x = (x ^ seed) & M32
    x = imul(x ^ (x >> 16), 0x85EBCA6B)
    x = imul(x ^ (x >> 13), 0xC2B2AE35)
    return (x ^ (x >> 16)) & M32


def shingles(text: str) -> set[int]:
    words = re.sub(r"[^a-z0-9 ]+", " ", text.lower()).split()
    return {fnv(" ".join(words[i : i + 5])) for i in range(0, len(words) - 4, 2)}


def signature(sh: set[int]) -> list[int]:
    sig = []
    for k in range(PERMS):
        seed = imul(k + 1, 0x9E3779B1)
        sig.append(min((mix(h, seed) for h in sh), default=M32))
    return sig


def similarity(a: list[int], b: list[int]) -> float:
    if a[0] == M32 or b[0] == M32:
        return 0.0
    return sum(x == y for x, y in zip(a, b)) / len(a)


def local_docs(repo: Path) -> list[dict]:
    docs = []
    for dirpath, dirnames, filenames in os.walk(repo):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not (Path(dirpath) / d / ".git").exists()]
        for f in filenames:
            if not f.lower().endswith(".md"):
                continue
            p = Path(dirpath) / f
            text = p.read_bytes().decode("utf-8", errors="replace")
            rel = p.relative_to(repo).as_posix()
            docs.append(
                {
                    "src": "local",
                    "key": f"local:{rel}",
                    "path": str(p),
                    "name": rel,
                    "chars": len(text),
                    "lines": text.count("\n") + (0 if text.endswith("\n") or not text else 1),
                    "tail": text.strip()[-60:],
                    "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                    "datedName": bool(DATED.search(rel)),
                    "history": len(HISTORY.findall(text)) if f.lower() in AGENT_DOCS or ADR_PATH.search(rel) else 0,
                    "sig": signature(shingles(text)),
                }
            )
    return docs


def tracker_docs(inventory: Path, repo_name: str, project: str | None) -> list[dict]:
    want = (project or repo_name).lower()
    docs = []
    for line in inventory.read_text(encoding="utf-8").splitlines():
        if not line.startswith("DOC "):
            continue
        d = json.loads(line[4:])
        linked = want in [x.lower() for x in d.get("projs", [])]
        mirrors = repo_name.lower() in (d.get("src") or "").lower().replace("\\", "/").split("/")
        if not (linked or mirrors or d.get("scope") == "Shared"):
            continue
        sig = d.get("sig", "")
        docs.append(
            {
                "src": "tracker",
                "key": f"{d['db']}#{d['pub']}",
                "name": d["name"],
                "secret": d.get("sec"),
                "type": d.get("type"),
                "scope": d.get("scope"),
                "mirror": d.get("src"),
                "chars": d["chars"],
                "tail": d.get("tail", ""),
                "datedName": d.get("datedName", False),
                "history": d.get("history", 0),
                "sig": [int(sig[i : i + 8], 16) for i in range(0, len(sig), 8)] if sig else [M32] * PERMS,
                "linked": linked,
                "mirror_state": mirror_state(d.get("src"), d["chars"]),
            }
        )
    return docs


def mirror_state(src: str | None, chars: int) -> str | None:
    if not src:
        return None
    p = Path(os.path.expanduser(src.split(" (")[0].strip()))
    if not p.exists():
        return "missing"
    if not p.is_file():
        return "not-a-file"
    size = len(p.read_bytes().decode("utf-8", errors="replace"))
    return "drift-suspect" if abs(size - chars) > size / 4 else "same-size"


def norm_tail(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", s.replace("\\n", " "))[-20:]


def check_digests(corpus: Path, digest_dir: Path) -> int:
    want = {d["key"]: norm_tail(d["tail"]) for d in json.loads(corpus.read_text(encoding="utf-8"))["docs"]}
    got = {}
    for f in sorted(digest_dir.glob("*.json")):
        for d in json.loads(f.read_text(encoding="utf-8")):
            got[d["key"]] = norm_tail(d.get("tail", ""))
    miss = [k for k in want if got.get(k) != want[k]]
    for k in miss:
        print(f"TAIL MISS {k}: want={want[k]!r} got={got.get(k)!r}", file=sys.stderr)
    print(f"coverage {len(want) - len(miss)}/{len(want)}")
    return 1 if miss else 0


def batches(docs: list[dict], budget: int) -> list[dict]:
    out, cur, size = [], [], 0
    for d in sorted(docs, key=lambda d: -d["chars"]):
        if d["chars"] > budget:
            parts = -(-d["chars"] // budget)
            out += [{"docs": [d["key"]], "part": p + 1, "of": parts, "chars": min(budget, d["chars"] - p * budget)} for p in range(parts)]
            continue
        if (size + d["chars"] + DOC_COST > budget or len(cur) >= MAX_DOCS) and cur:
            out.append({"docs": cur, "chars": size})
            cur, size = [], 0
        cur.append(d["key"])
        size += d["chars"] + DOC_COST
    if cur:
        out.append({"docs": cur, "chars": size})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", type=Path)
    ap.add_argument("--check-digests", type=Path)
    ap.add_argument("--corpus", type=Path)
    ap.add_argument("--tracker-inventory", type=Path)
    ap.add_argument("--project")
    ap.add_argument("--budget", type=int, default=120000)
    ap.add_argument("--threshold", type=float, default=0.3)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--gate", action="store_true")
    a = ap.parse_args()
    if a.check_digests:
        return check_digests(a.corpus, a.check_digests)
    if not a.repo or not a.out:
        print("--repo and --out are required", file=sys.stderr)
        return 2

    if not (a.repo / ".git").exists():
        print(f"not a git repo: {a.repo}", file=sys.stderr)
        return 2
    docs = local_docs(a.repo)
    if a.tracker_inventory:
        docs += tracker_docs(a.tracker_inventory, a.repo.name, a.project)

    pairs = []
    for i, x in enumerate(docs):
        for y in docs[i + 1 :]:
            sim = 1.0 if x.get("sha256") and x.get("sha256") == y.get("sha256") else similarity(x["sig"], y["sig"])
            if sim >= a.threshold:
                pairs.append({"a": x["key"], "b": y["key"], "sim": round(sim, 2), "cross": x["src"] != y["src"]})

    rows = [{k: v for k, v in d.items() if k != "sig"} for d in docs]
    corpus = {"repo": str(a.repo), "budget": a.budget, "docs": rows, "pairs": pairs, "batches": batches(docs, a.budget)}
    a.out.write_text(json.dumps(corpus, indent=1), encoding="utf-8")
    local = [d for d in docs if d["src"] == "local"]
    tracker = [d for d in docs if d["src"] == "tracker"]
    print(f"repo={a.repo.name} local={len(local)}/{sum(d['chars'] for d in local)}c tracker={len(tracker)}/{sum(d['chars'] for d in tracker)}c pairs={len(pairs)} cross_pairs={sum(p['cross'] for p in pairs)} batches={len(corpus['batches'])} dated={sum(d['datedName'] for d in docs)} history={sum(1 for d in docs if d['history'])} out={a.out}")
    if not a.gate:
        return 0
    fails = [f"duplicate {p['a']} ~ {p['b']} sim={p['sim']}" for p in pairs]
    fails += [f"mirror {d['key']} -> {d['mirror']} ({d['mirror_state']})" for d in tracker if d.get("mirror")]
    fails += [f"dated-name {d['key']}" for d in docs if d["datedName"]]
    fails += [f"history {d['key']} count={d['history']}" for d in docs if d["history"]]
    for f in fails:
        print(f"GATE FAIL {a.repo.name}: {f}", file=sys.stderr)
    print(f"gate {a.repo.name}: {len(fails)} failures")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
