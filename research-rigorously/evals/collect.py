"""Benchmark collector for the ADR 0052 brakes.

A done run deletes its topic state (`cli.finish_run`), so the evidence is copied
out after every `rr start` or `rr resume`:

    uv run evals/collect.py snapshot --state-root <root> --topic <slug> --out <dir> --exit <code>

and the table is generated from the copies, never typed by hand:

    uv run evals/collect.py report <dir>... --md results.md --json results.json

Each <dir> is one run (eval x configuration). Its latest snapshot gives minutes,
spawns, claims by status and the brakes that fired; the last exit code and the
run's phase log give whether write, ship and live-check passed.
"""

import argparse
import json
import shutil
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import yaml

STATUSES = ("true", "untrue", "interpretive", "not-found", "unchecked", "open")
# asks.jsonl names the batch (one fresh subagent) of every checking ask.
KEPT = ("run/run.yaml", "run/claims.yaml", "run/REPORT.md", "run/asks.jsonl", "clock.json")


def snapshot(state_root, topic, out, exit_code):
    src = Path(state_root) / topic
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    n = len(list(out.glob("snap-*"))) + 1
    dest = out / f"snap-{n:03d}"
    dest.mkdir()
    for rel in KEPT:
        if (src / rel).exists():
            shutil.copy2(src / rel, dest / Path(rel).name)
    (dest / "exit").write_text(str(exit_code), encoding="utf-8")
    print(f"{dest}: {', '.join(p.name for p in dest.iterdir())}")


def _load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None


def _minutes(clock, log):
    """Wall clock from the topic's first start to the last phase the run logged.

    The phase log, not the snapshot time: a run left waiting (a usage limit, a
    host outage) must not count the idle hours.
    """
    start = clock.get("started_at")
    stamps = [row["at"] for row in log if row.get("at")]
    if not start or not stamps:
        return None
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    began = datetime.strptime(start, fmt).replace(tzinfo=UTC)
    ended = max(datetime.strptime(str(t), fmt).replace(tzinfo=UTC) for t in stamps)
    return round((ended - began).total_seconds() / 60)


def summarize(run_dir):
    run_dir = Path(run_dir)
    snaps = sorted(run_dir.glob("snap-*"))
    if not snaps:
        raise SystemExit(f"{run_dir}: no snapshot")
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8")) if (run_dir / "meta.json").exists() else {}
    # The last snapshot that still had a ledger: a done run's final one may not.
    with_claims = [s for s in snaps if (s / "claims.yaml").exists()]
    with_clock = [s for s in snaps if (s / "clock.json").exists()]
    with_run = [s for s in snaps if (s / "run.yaml").exists()]
    claims = (_load(with_claims[-1] / "claims.yaml") or {}).get("claims", []) if with_claims else []
    clock = json.loads((with_clock[-1] / "clock.json").read_text(encoding="utf-8")) if with_clock else {}
    run = _load(with_run[-1] / "run.yaml") if with_run else {}
    run = run or {}
    ctx = run.get("context") or {}
    log = run.get("log") or []
    phases_done = {row.get("phase") for row in log}
    exit_code = int((snaps[-1] / "exit").read_text(encoding="utf-8").strip())
    by_status = Counter(c.get("status") for c in claims)
    reasons = Counter(c.get("unchecked_reason") for c in claims if c.get("status") == "unchecked")
    total = len(claims)
    settled = total - by_status["unchecked"] - by_status["open"]
    return {
        "run": run_dir.name,
        "eval": meta.get("eval", run_dir.name),
        "config": meta.get("config", ""),
        "mode": run.get("mode"),
        "exit": exit_code,
        "minutes": _minutes(clock, log),
        "spawns": clock.get("spawns"),
        "claims": total,
        **{s: by_status[s] for s in STATUSES},
        "settled_share": round(settled / total, 2) if total else 0.0,
        "unchecked_reasons": dict(reasons),
        "brakes": ctx.get("brakes") or [],
        "written": "write" in phases_done,
        # Exit 0 is reached only after publish and the live check pass.
        "published": exit_code == 0,
        "phase": run.get("phase"),
    }


def report(dirs, md, js):
    rows = [summarize(d) for d in dirs]
    if js:
        Path(js).write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    head = ["eval", "config", "mode", "exit", "min", "spawns", "claims", *STATUSES, "settled", "brakes", "published"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        cells = [r["eval"], r["config"], r["mode"], r["exit"], r["minutes"], r["spawns"], r["claims"], *(r[s] for s in STATUSES), f"{r['settled_share']:.0%}", ", ".join(r["brakes"]) or "none", "yes" if r["published"] else "no"]
        lines.append("| " + " | ".join("" if c is None else str(c) for c in cells) + " |")
    text = "\n".join(lines) + "\n"
    if md:
        Path(md).write_text(text, encoding="utf-8")
    sys.stdout.write(text)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot", help="copy a run's state out before a done run deletes it")
    s.add_argument("--state-root", required=True)
    s.add_argument("--topic", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--exit", required=True, type=int)
    r = sub.add_parser("report", help="build the results table from snapshot dirs")
    r.add_argument("dirs", nargs="+")
    r.add_argument("--md")
    r.add_argument("--json")
    a = p.parse_args(argv)
    if a.cmd == "snapshot":
        snapshot(a.state_root, a.topic, a.out, a.exit)
    else:
        report(a.dirs, a.md, a.json)


if __name__ == "__main__":
    main()
