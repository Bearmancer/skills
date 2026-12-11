# /// script
# requires-python = ">=3.13"
# ///
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HOME = Path.home()
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".ruff_cache", ".codegraph", ".rigor", "dist", "build", "evals", "fixtures"}
HANDOFF_NAME = re.compile(r"hand-?off|handover|next-steps", re.IGNORECASE)
ADR_PATH = re.compile(r"(^|/)(adr|adrs|decisions)(/|$)|(^|/)adr-?\d+", re.IGNORECASE)
AGENT_DOCS = {"claude.md", "agents.md", "glossary.md", "gemini.md"}
READ_KINDS = {"handoff", "agent-doc", "adr"}
DATED = re.compile(r"\b20\d\d[-/.]\d\d?([-/.]\d\d?)?\b|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2},? 20\d\d\b|\b(deprecated|superseded|addendum|amended|as of|previously|formerly|no longer)\b", re.IGNORECASE)


def git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8")
    if out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} in {repo}: {out.stderr.strip()}")
    return out.stdout.strip()


def kind_of(rel: str) -> str:
    name = rel.rsplit("/", 1)[-1].lower()
    if HANDOFF_NAME.search(name) or "/.omc/handoffs/" in f"/{rel}":
        return "handoff"
    if name in AGENT_DOCS:
        return "agent-doc"
    if ADR_PATH.search(rel):
        return "adr"
    return "doc"


def doc_entry(path: Path, base: Path, prev: dict) -> dict:
    data = path.read_bytes()
    text = data.decode("utf-8", errors="replace")
    sha = hashlib.sha256(data).hexdigest()
    rel = path.relative_to(base).as_posix()
    return {
        "path": str(path),
        "rel": rel,
        "kind": kind_of(rel),
        "chars": len(text),
        "lines": text.count("\n") + (0 if text.endswith("\n") or not text else 1),
        "sha256": sha,
        "mtime": int(path.stat().st_mtime),
        "unchanged": prev.get(str(path)) == sha,
        "dated": bool(DATED.search(text)) or bool(DATED.search(rel)),
    }


def walk_docs(root: Path, prev: dict, max_depth: int | None = None) -> list[dict]:
    docs = []
    for dirpath, dirnames, filenames in os.walk(root):
        depth = len(Path(dirpath).relative_to(root).parts)
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not (Path(dirpath) / d / ".git").exists() and not (max_depth is not None and depth >= max_depth)]
        for f in filenames:
            if f.lower().endswith(".md"):
                docs.append(doc_entry(Path(dirpath) / f, root, prev))
    return docs


def find_repos(root: Path) -> list[Path]:
    repos = []
    for dirpath, dirnames, _ in os.walk(root):
        p = Path(dirpath)
        if (p / ".git").exists():
            repos.append(p)
            dirnames[:] = []
            continue
        if len(p.relative_to(root).parts) >= 2:
            dirnames[:] = []
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
    return sorted(repos)


def repo_state(repo: Path) -> dict:
    try:
        default = git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD").removeprefix("origin/")
    except RuntimeError:
        default = git(repo, "symbolic-ref", "--short", "HEAD")
    has_commits = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "-q", default], capture_output=True).returncode == 0
    local = [b for b in git(repo, "branch", "--format=%(refname:short)").splitlines() if b]
    remote = [b for b in git(repo, "branch", "-r", "--format=%(refname:short)").splitlines() if b and b not in ("origin", "origin/HEAD")]
    merged = set(git(repo, "branch", "--format=%(refname:short)", "--merged", default).splitlines()) if has_commits else set()
    worktrees = [l.removeprefix("worktree ") for l in git(repo, "worktree", "list", "--porcelain").splitlines() if l.startswith("worktree ")]
    try:
        behind, ahead = git(repo, "rev-list", "--left-right", "--count", f"origin/{default}...{default}").split()
    except RuntimeError:
        behind, ahead = "?", "?"
    dirty = [l for l in git(repo, "status", "--porcelain").splitlines() if l]
    return {
        "path": str(repo),
        "common_dir": str((repo / git(repo, "rev-parse", "--git-common-dir")).resolve()),
        "has_commits": has_commits,
        "is_worktree": (repo / ".git").is_file(),
        "head": git(repo, "rev-parse", "--abbrev-ref", "HEAD"),
        "default": default,
        "ahead": ahead,
        "behind": behind,
        "dirty": dirty,
        "local_extra": [{"name": b, "merged": b in merged} for b in local if b != default],
        "remote_extra": [b for b in remote if b != f"origin/{default}"],
        "worktrees": worktrees,
    }


def state_files(roots: list[Path], session: str | None) -> list[dict]:
    out = []
    now = time.time()
    for root in roots:
        if not root.is_dir():
            continue
        for p in root.rglob("*-state.json"):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as e:
                print(f"state unreadable {p}: {e}", file=sys.stderr)
                continue
            if not isinstance(data, dict) or not data.get("active") or data.get("session_id") == session:
                continue
            out.append(
                {
                    "path": str(p),
                    "mode": p.name.removesuffix("-state.json"),
                    "session_id": data.get("session_id"),
                    "awaiting_confirmation": bool(data.get("awaiting_confirmation")),
                    "idle_hours": round((now - p.stat().st_mtime) / 3600, 1),
                    "prompt": (data.get("original_prompt") or "")[:200],
                }
            )
    return out


def batches(docs: list[dict], budget: int) -> list[dict]:
    out, cur, size = [], [], 0
    for d in sorted(docs, key=lambda d: -d["chars"]):
        if d["chars"] > budget:
            out.append({"docs": [d["path"]], "chars": d["chars"], "oversize": True})
            continue
        if size + d["chars"] > budget and cur:
            out.append({"docs": cur, "chars": size, "oversize": False})
            cur, size = [], 0
        cur.append(d["path"])
        size += d["chars"]
    if cur:
        out.append({"docs": cur, "chars": size, "oversize": False})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev", type=Path, required=True)
    ap.add_argument("--extra", type=Path, action="append")
    ap.add_argument("--omc-home", type=Path, default=HOME / ".omc")
    ap.add_argument("--budget", type=int, default=60000)
    ap.add_argument("--prev", type=Path)
    ap.add_argument("--session")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--gate", action="store_true")
    a = ap.parse_args()
    a.extra = a.extra or [HOME / "Desktop", Path(os.environ.get("TEMP", HOME))]

    prev = {}
    if a.prev:
        old = json.loads(a.prev.read_text(encoding="utf-8"))
        prev = {d["path"]: d["sha256"] for r in old["repos"] for d in r["read"]} | {d["path"]: d["sha256"] for d in old["loose_handoffs"]}

    repos = []
    for repo in find_repos(a.dev):
        try:
            st = repo_state(repo)
        except RuntimeError as e:
            print(str(e), file=sys.stderr)
            st = {"path": str(repo), "error": str(e), "is_worktree": False, "common_dir": str(repo)}
        st["docs"] = walk_docs(repo, prev)
        repos.append(st)
    primary = {r["common_dir"]: {(d["rel"], d["sha256"]) for d in r["docs"]} for r in repos if not r["is_worktree"]}
    for r in repos:
        seen = primary.get(r["common_dir"], set()) if r["is_worktree"] else set()
        r["read"] = [d for d in r["docs"] if d["kind"] in READ_KINDS and (d["rel"], d["sha256"]) not in seen]
        r["batches"] = batches([d for d in r["read"] if not d["unchanged"]], a.budget)
        r["read_chars"] = sum(d["chars"] for d in r["read"])

    loose = [d for d in walk_docs(a.dev, prev, max_depth=0)]
    for extra in a.extra:
        if extra.is_dir():
            loose += [d for d in walk_docs(extra, prev, max_depth=1) if HANDOFF_NAME.search(d["rel"])]
    for d in loose:
        d["kind"] = "handoff" if HANDOFF_NAME.search(d["rel"]) else "loose"

    inv = {
        "generated": int(time.time()),
        "budget": a.budget,
        "repos": repos,
        "loose_handoffs": loose,
        "loose_batches": batches([d for d in loose if not d["unchanged"]], a.budget),
        "active_state": state_files([a.omc_home / "state"] + [Path(r["path"]) / ".omc" / "state" for r in repos], a.session),
    }
    a.out.write_text(json.dumps(inv, indent=1), encoding="utf-8")
    n_docs = sum(len(r["read"]) for r in repos)
    n_chars = sum(r["read_chars"] for r in repos) + sum(d["chars"] for d in loose)
    n_batches = sum(len(r.get("batches", [])) for r in repos) + len(inv["loose_batches"])
    n_extra = sum(len(r.get("local_extra", [])) + len(r.get("remote_extra", [])) for r in repos)
    n_wt = sum(max(len(r.get("worktrees", [])) - 1, 0) for r in repos)
    for r in repos:
        if r.get("error"):
            print(f"{Path(r['path']).name}: error {r['error']}")
            continue
        if r["is_worktree"]:
            print(f"{Path(r['path']).name}: worktree on {r['head']}, dirty={len(r['dirty'])}, own docs read={len(r['read'])}")
            continue
        print(f"{Path(r['path']).name}: head={r['head']} default={r['default']} ahead={r['ahead']} behind={r['behind']} dirty={len(r['dirty'])} read={len(r['read'])}/{r['read_chars']}c local_extra={[b['name'] + ('' if b['merged'] else '*') for b in r['local_extra']]} remote_extra={r['remote_extra']} worktrees={len(r['worktrees'])}")
    for d in loose:
        print(f"loose {d['kind']}: {d['path']} lines={d['lines']}")
    for s in inv["active_state"]:
        print(f"active {s['mode']} {s['session_id']} idle={s['idle_hours']}h awaiting={s['awaiting_confirmation']}: {s['prompt'][:80]}")
    print(f"repos={len(repos)} read_docs={n_docs} read_chars={n_chars} loose={len(loose)} batches={n_batches} extra_branches={n_extra} extra_worktrees={n_wt} active_state={len(inv['active_state'])} out={a.out}")
    return gate(inv) if a.gate else 0


def gate(inv: dict) -> int:
    fails = []
    for r in inv["repos"]:
        if r.get("is_worktree"):
            fails.append(f"worktree remains: {r['path']}")
            continue
        name = Path(r["path"]).name
        if r.get("error"):
            fails.append(f"{name}: {r['error']}")
            continue
        if r["default"] != "master":
            fails.append(f"{name}: default branch is {r['default']}, not master")
        if r["ahead"] == "?":
            fails.append(f"{name}: no origin/{r['default']} to compare against")
        if r["head"] != r["default"]:
            fails.append(f"{name}: HEAD on {r['head']}, not {r['default']}")
        if r["local_extra"] or r["remote_extra"]:
            fails.append(f"{name}: extra branches local={[b['name'] for b in r['local_extra']]} remote={r['remote_extra']}")
        if len(r["worktrees"]) > 1:
            fails.append(f"{name}: worktrees={r['worktrees'][1:]}")
        if r["ahead"] not in ("0", "?") or r["behind"] not in ("0", "?"):
            fails.append(f"{name}: {r['default']} ahead={r['ahead']} behind={r['behind']} of origin")
        if r["dirty"]:
            fails.append(f"{name}: {len(r['dirty'])} uncommitted paths")
        others = [d["rel"] for d in r["docs"] if d["rel"].rsplit("/", 1)[-1].lower() in ("agents.md", "gemini.md")]
        if others:
            fails.append(f"{name}: agent docs other than CLAUDE.md {others}")
        dated = [d["rel"] for d in r["docs"] if d["kind"] in ("agent-doc", "adr") and d["dated"]]
        if dated:
            fails.append(f"{name}: dates or history in {dated}")
        stray = [d["rel"] for d in r["docs"] if d["kind"] == "handoff"]
        if stray:
            fails.append(f"{name}: handoff docs inside repo {stray}")
    names = [Path(d["path"]).name.lower() for d in inv["loose_handoffs"] if d["kind"] == "handoff"]
    repos = {Path(r["path"]).name.lower() for r in inv["repos"]}
    for n in names:
        if n.removesuffix("-handoff.md") not in repos:
            fails.append(f"handoff not named <repo>-handoff.md: {n}")
    for d in inv["loose_handoffs"]:
        if d["kind"] == "handoff" and d["dated"]:
            fails.append(f"handoff carries dates or history: {d['path']}")
    for s in inv["active_state"]:
        fails.append(f"active {s['mode']} state idle {s['idle_hours']}h: {s['path']}")
    for f in fails:
        print(f"GATE FAIL {f}", file=sys.stderr)
    print(f"gate={'pass' if not fails else 'fail'} failures={len(fails)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
