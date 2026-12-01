"""Check curate.py vacuum: plan lists every match per folder and changes nothing,
apply deletes only approved residue after verify, exempts safety nets, is idempotent,
and stops at the first drift with sources untouched.

Runs with: uv run scripts/test_vacuum.py
"""
import json
import sys
import tempfile
from argparse import Namespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import curate as C

NEVER = ["A1_t10.mkv", "A1_t001.mkv", "t0.mkv", "A1_t0.mkv", "title_t10.mkv", "Extras_t3.mkv"]
fails = []


def expect(name, cond):
    if not cond:
        fails.append(name)


def vac(mode, roots, **kw):
    ns = Namespace(mode=mode, roots=[str(r) for r in roots], manifest=None, out=None, plan=None,
                   approved_by="owner 2026-12-02")
    for k, v in kw.items():
        setattr(ns, k, v)
    return C.cmd_vacuum(ns)


def keep(manifest, name="F1_t00.mkv"):
    manifest.write_text(json.dumps({"outputs": [{"sources": [{"file": name}]}]}), encoding="utf-8")


def build(root):
    for d, names in {
        "Disc A": ["A1_t00.mkv", "B1_t01.MKV", "Tchaikovsky's Symphony No. 4 (1972).mkv",
                   "notes_t00.txt"] + NEVER[:2] + NEVER[4:5],
        "Disc B": ["B1_t02.mkv", "T01-01 - Moderato.mkv"] + NEVER[2:4] + NEVER[5:6],
        "_rips/rozhdestvensky-london": ["A1_t00.mkv"],
        "Whole disc rip": ["E1_t00.mkv"],
        "Kept source": ["F1_t00.mkv", "Work.mkv", "title_t05.MKV"],
    }.items():
        (root / d).mkdir(parents=True)
        for n in names:
            (root / d / n).touch()
    manifest = root / "approved.json"
    keep(manifest)
    return manifest


def tree(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*"))


for name in ("A1_t00.mkv", "B1_t01.MKV", "title_t05.mkv", "MAHLER5_t09.mkv"):
    expect(f"{name} is a match", C.VACUUM_RX.fullmatch(name))
for name in NEVER + ["A1_t00.txt", "G1_t100.mkv"]:
    expect(f"{name} is not a match", not C.VACUUM_RX.fullmatch(name))

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    manifest = build(root)
    before = tree(root)
    expect("plan exits 0", vac("plan", [root], manifest=str(manifest)) == 0)
    expect("plan changes nothing", tree(root) == before)

    rows = C.vacuum_scan([root], C.vacuum_keep(str(manifest)))
    got = {(Path(r["folder"]).name, r["file"]) for r in rows}
    expect("every match found, nothing else", got == {
        ("Disc A", "A1_t00.mkv"), ("Disc A", "B1_t01.MKV"), ("Disc B", "B1_t02.mkv"),
        ("rozhdestvensky-london", "A1_t00.mkv"), ("Whole disc rip", "E1_t00.mkv"),
        ("Kept source", "F1_t00.mkv"), ("Kept source", "title_t05.MKV")})
    why = {(Path(r["folder"]).name, r["file"]): r["exempt"] for r in rows if r["exempt"]}
    expect("rips folder exempt", why[("rozhdestvensky-london", "A1_t00.mkv")] == "pre-curation rip folder")
    expect("whole-title rip exempt", why[("Whole disc rip", "E1_t00.mkv")] == "whole-title rip")
    expect("manifest file exempt", why[("Kept source", "F1_t00.mkv")] == "approved manifest")

    plan = root / "work" / "vacuum.json"
    vac("plan", [root], manifest=str(manifest), out=str(plan))
    expect("plan writes no runlog", not (plan.parent / "vacuum-runlog.jsonl").exists())
    expect("apply exits 0", vac("apply", [root], manifest=str(manifest), plan=str(plan)) == 0)
    gone = ["Disc A/A1_t00.mkv", "Disc A/B1_t01.MKV", "Disc B/B1_t02.mkv", "Kept source/title_t05.MKV"]
    expect("residue deleted", not any((root / g).exists() for g in gone))
    expect("safety nets and sources kept", all((root / k).exists() for k in [
        "_rips/rozhdestvensky-london/A1_t00.mkv", "Whole disc rip/E1_t00.mkv", "Kept source/F1_t00.mkv",
        "Kept source/Work.mkv", "Disc A/Tchaikovsky's Symphony No. 4 (1972).mkv", "Disc A/notes_t00.txt",
        "Disc A/A1_t10.mkv", "Disc A/A1_t001.mkv", "Disc A/title_t10.mkv",
        "Disc B/T01-01 - Moderato.mkv", "Disc B/t0.mkv", "Disc B/A1_t0.mkv", "Disc B/Extras_t3.mkv"]))
    recs = [json.loads(l) for l in (plan.parent / "vacuum-runlog.jsonl").read_text(encoding="utf-8").splitlines()]
    expect("runlog records every match and deletion",
           sum(r.get("action") == "deleted" for r in recs) == 4 and sum(r.get("action") == "exempt" for r in recs) == 3)
    expect("census reports 0 residue", recs[-1]["rowType"] == "folder-summary"
           and recs[-1]["residue"] == 0 and recs[-1]["pass"])
    expect("re-run clean and idempotent", vac("apply", [root], manifest=str(manifest), plan=str(plan)) == 0)
    after = [json.loads(l) for l in (plan.parent / "vacuum-runlog.jsonl").read_text(encoding="utf-8").splitlines()]
    expect("re-run deletes nothing", after[-1]["deleted"] == 0 and after[-1]["residue"] == 0)
    try:
        vac("plan", [root / "nope"])
        expect("missing root is a stop", False)
    except SystemExit:
        expect("missing root is a stop", True)

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    manifest = build(root)
    plan = root / "vacuum.json"
    vac("plan", [root], manifest=str(manifest), out=str(plan))
    (root / "Disc B" / "C1_t05.mkv").touch()
    expect("new match is drift", vac("apply", [root], manifest=str(manifest), plan=str(plan)) == 1)
    expect("drift touches no sources", (root / "Disc A/A1_t00.mkv").exists() and (root / "Disc B/B1_t02.mkv").exists()
           and (root / "Kept source/title_t05.MKV").exists() and (root / "Disc B/C1_t05.mkv").exists())
    (root / "Disc B" / "C1_t05.mkv").unlink()
    expect("apply resumes after drift cleared", vac("apply", [root], manifest=str(manifest), plan=str(plan)) == 0)
    keep(manifest, "gone.mkv")
    expect("exempt flip is drift", vac("apply", [root], manifest=str(manifest), plan=str(plan)) == 1)
    expect("flip deletes nothing", (root / "Kept source/F1_t00.mkv").exists())

    old = sys.argv
    sys.argv = ["curate.py", "vacuum", "apply", str(root), "--plan", str(plan)]
    try:
        C.main()
        expect("apply without owner approval is a stop", False)
    except SystemExit as e:
        expect("apply without owner approval is a stop", bool(str(e)))
    finally:
        sys.argv = old

print("FAIL: " + "; ".join(fails) if fails else "PASS")
sys.exit(bool(fails))
