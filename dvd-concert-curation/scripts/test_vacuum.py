"""Check curate.py vacuum and the firstcurate purge hook: plan lists every match per
folder and changes nothing, standalone apply deletes only after the drift check and each
folder's evidence gate, safety nets stay exempt, the in-run hook removes leftovers before
the originals, and any stop keeps every source.

Runs with: uv run scripts/test_vacuum.py
"""

import json
import shutil
import sys
import tempfile
from argparse import Namespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import curate as C
import firstcurate as F

NEVER = ["A1_t10.mkv", "A1_t001.mkv", "t0.mkv", "A1_t0.mkv", "title_t10.mkv", "Extras_t3.mkv"]
fails = []


def expect(name, cond):
    if not cond:
        fails.append(name)


def vac(mode, roots, **kw):
    ns = Namespace(mode=mode, roots=[str(r) for r in roots], manifest=None, out=None, plan=None, approved_by="owner 2026-12-02")
    for k, v in kw.items():
        setattr(ns, k, v)
    return C.cmd_vacuum(ns)


def curated(folder, mp, outputs):
    mp.write_text(json.dumps({"folder": str(folder), "dest": str(folder), "outputs": outputs}), encoding="utf-8")
    (folder / "runlog.json").write_text("".join(json.dumps({"rowType": "output", "output": o["outputName"], "pass": True, "checks": {"size": {"outputBytes": (folder / o["outputName"]).stat().st_size}}}) + "\n" for o in outputs), encoding="utf-8")
    return mp


def build(root):
    for d, names in {
        "Disc A": ["A1_t00.mkv", "B1_t01.MKV", "Tchaikovsky's Symphony No. 4 (1972).mkv", "notes_t00.txt"] + NEVER[:2] + NEVER[4:5],
        "Disc B": ["B1_t02.mkv", "T01-01 - Moderato.mkv"] + NEVER[2:4] + NEVER[5:6],
        "_rips/rozhdestvensky-london": ["A1_t00.mkv"],
        "Whole disc rip": ["E1_t00.mkv"],
        "Kept source": ["F1_t00.mkv", "Work.mkv", "title_t05.MKV"],
    }.items():
        (root / d).mkdir(parents=True)
        for n in names:
            (root / d / n).touch()
    return [curated(root / "Disc A", root / "m_A.json", [{"outputName": "Tchaikovsky's Symphony No. 4 (1972).mkv"}]), curated(root / "Disc B", root / "m_B.json", [{"outputName": "T01-01 - Moderato.mkv"}]), curated(root / "Kept source", root / "m_K.json", [{"outputName": "Work.mkv", "sources": [{"file": "F1_t00.mkv"}]}])]


def plan_of(root, rows):
    p = root / "vacuum.json"
    p.write_text(json.dumps({"rows": rows}), encoding="utf-8")
    return p


def tree(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*"))


for name in ("A1_t00.mkv", "B1_t01.MKV", "title_t05.mkv", "MAHLER5_t09.mkv"):
    expect(f"{name} is a match", C.VACUUM_RX.fullmatch(name))
for name in NEVER + ["A1_t00.txt", "G1_t100.mkv"]:
    expect(f"{name} is not a match", not C.VACUUM_RX.fullmatch(name))

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    ms = build(root)
    before = tree(root)
    expect("plan exits 0", vac("plan", [root], manifest=ms) == 0)
    expect("plan changes nothing", tree(root) == before)

    rows = C.vacuum_scan([root], C.vacuum_manifests([str(m) for m in ms]))
    got = {(Path(r["folder"]).name, r["file"]) for r in rows}
    expect("every match found, nothing else", got == {("Disc A", "A1_t00.mkv"), ("Disc A", "B1_t01.MKV"), ("Disc B", "B1_t02.mkv"), ("rozhdestvensky-london", "A1_t00.mkv"), ("Whole disc rip", "E1_t00.mkv"), ("Kept source", "F1_t00.mkv"), ("Kept source", "title_t05.MKV")})
    why = {(Path(r["folder"]).name, r["file"]): r["exempt"] for r in rows if r["exempt"]}
    expect("rips folder exempt", why[("rozhdestvensky-london", "A1_t00.mkv")] == "pre-curation rip folder")
    expect("whole-title rip exempt", why[("Whole disc rip", "E1_t00.mkv")] == "whole-title rip")
    expect("manifest file exempt", why[("Kept source", "F1_t00.mkv")] == "approved manifest")
    expect("residue records its manifest", all(r["manifest"] for r in rows if Path(r["folder"]).name in ("Disc A", "Disc B", "Kept source") and not r["exempt"]))

    plan = root / "work" / "vacuum.json"
    vac("plan", [root], manifest=ms, out=str(plan))
    expect("plan writes no runlog", not (plan.parent / "vacuum-runlog.jsonl").exists())
    expect("apply exits 0 on evidence", vac("apply", [root], plan=str(plan)) == 0)
    gone = ["Disc A/A1_t00.mkv", "Disc A/B1_t01.MKV", "Disc B/B1_t02.mkv", "Kept source/title_t05.MKV"]
    expect("residue deleted", not any((root / g).exists() for g in gone))
    expect("safety nets and sources kept", all((root / k).exists() for k in ["_rips/rozhdestvensky-london/A1_t00.mkv", "Whole disc rip/E1_t00.mkv", "Kept source/F1_t00.mkv", "Kept source/Work.mkv", "Disc A/Tchaikovsky's Symphony No. 4 (1972).mkv", "Disc A/notes_t00.txt", "Disc A/A1_t10.mkv", "Disc A/A1_t001.mkv", "Disc A/title_t10.mkv", "Disc B/T01-01 - Moderato.mkv", "Disc B/t0.mkv", "Disc B/A1_t0.mkv", "Disc B/Extras_t3.mkv"]))
    recs = [json.loads(l) for l in (plan.parent / "vacuum-runlog.jsonl").read_text(encoding="utf-8").splitlines()]
    expect("runlog records every match and deletion", sum(r.get("action") == "deleted" for r in recs) == 4 and sum(r.get("action") == "exempt" for r in recs) == 3)
    expect("census reports 0 residue", recs[-1]["rowType"] == "folder-summary" and recs[-1]["residue"] == 0 and recs[-1]["pass"])
    expect("re-run clean and idempotent", vac("apply", [root], plan=str(plan)) == 0)
    after = [json.loads(l) for l in (plan.parent / "vacuum-runlog.jsonl").read_text(encoding="utf-8").splitlines()]
    expect("re-run deletes nothing", after[-1]["deleted"] == 0 and after[-1]["residue"] == 0)
    try:
        vac("plan", [root / "nope"])
        expect("missing root is a stop", False)
    except SystemExit:
        expect("missing root is a stop", True)

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    ms = build(root)
    plan = root / "work" / "vacuum.json"
    vac("plan", [root], manifest=ms, out=str(plan))
    (root / "Disc B" / "C1_t05.mkv").touch()
    expect("new match is drift", vac("apply", [root], plan=str(plan)) == 1)
    expect("drift touches no sources", (root / "Disc A/A1_t00.mkv").exists() and (root / "Disc B/B1_t02.mkv").exists() and (root / "Kept source/title_t05.MKV").exists() and (root / "Disc B/C1_t05.mkv").exists())
    (root / "Disc B" / "C1_t05.mkv").unlink()
    expect("apply resumes after drift cleared", vac("apply", [root], plan=str(plan)) == 0)
    curated(root / "Kept source", root / "m_K.json", [{"outputName": "Work.mkv", "sources": [{"file": "gone.mkv"}]}])
    expect("exempt flip is drift", vac("apply", [root], plan=str(plan)) == 1)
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

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    d = root / "Disc"
    d.mkdir()
    (d / "A1_t01.mkv").touch()
    (d / "Work.mkv").touch()
    (d / "Second.mkv").touch()
    outs = [{"outputName": "Work.mkv"}, {"outputName": "Second.mkv"}]
    mp = curated(d, root / "m.json", outs)

    def apply_with(manifest_map):
        return vac("apply", [root], plan=str(plan_of(root, C.vacuum_scan([d], manifest_map))))

    expect("no manifest stops", apply_with({}) == 1 and (d / "A1_t01.mkv").exists())
    (d / "runlog.json").unlink()
    expect("runlog missing stops", apply_with({str(d): str(mp)}) == 1 and (d / "A1_t01.mkv").exists())
    (d / "runlog.json").write_text("".join(json.dumps({"rowType": "output", "output": n, "pass": n == "Work.mkv", "checks": {"size": {"outputBytes": 0}}}) + "\n" for n in ("Work.mkv", "Second.mkv")), encoding="utf-8")
    expect("failed verify row stops", apply_with({str(d): str(mp)}) == 1 and (d / "A1_t01.mkv").exists())
    curated(d, mp, outs)
    (d / "Second.mkv").write_bytes(b"xx")
    expect("bytes changed stops", apply_with({str(d): str(mp)}) == 1 and (d / "A1_t01.mkv").exists())
    (d / "Second.mkv").unlink()
    expect("output missing stops", apply_with({str(d): str(mp)}) == 1 and (d / "A1_t01.mkv").exists())
    mp2 = root / "m2.json"
    mp2.write_text(json.dumps({"folder": str(d), "dest": str(d), "outputs": []}), encoding="utf-8")
    expect("empty manifest without note stops", apply_with({str(d): str(mp2)}) == 1 and (d / "A1_t01.mkv").exists())
    (d / "Second.mkv").touch()
    curated(d, mp, outs)
    expect("evidence pass applies", apply_with({str(d): str(mp)}) == 0 and not (d / "A1_t01.mkv").exists())

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    f = root / "Disc"
    f.mkdir()
    (f / "A1_t01.mkv").touch()
    (f / "B1_t07.mkv").touch()
    (f / "Work.mkv").touch()
    fm = root / "fc.json"
    fm.write_text(json.dumps({"folder": str(f), "outputs": [{"name": "Work.mkv", "source": "A1_t01.mkv", "chapters": [1], "chapterNames": ["1. W"], "title": "Work"}]}), encoding="utf-8")
    vp = root / "vacuum.json"
    vp.write_text(json.dumps({"rows": C.vacuum_scan([f], C.vacuum_manifests([str(fm)]))}), encoding="utf-8")
    F.LOG = root / "fc-runlog.jsonl"
    real = C.vacuum_in_run
    seen = []
    C.vacuum_in_run = lambda folder, plan, manifest: (seen.append(((f / "B1_t07.mkv").exists(), (f / "A1_t01.mkv").exists())), real(folder, plan, manifest), seen.append(((f / "B1_t07.mkv").exists(), (f / "A1_t01.mkv").exists())))[0]
    F.purge(f, [f / "A1_t01.mkv"], str(vp), str(fm))
    C.vacuum_in_run = real
    expect("originals present when vacuum starts", seen[0] == (True, True))
    expect("leftovers removed before originals delete", seen[1] == (False, True))
    expect("original deleted after vacuum", not (f / "A1_t01.mkv").exists())
    expect("work kept", (f / "Work.mkv").exists())
    vrecs = [json.loads(l) for l in (root / "vacuum-runlog.jsonl").read_text(encoding="utf-8").splitlines()]
    expect("in-run log: leftover deleted, manifest-named original exempt", {r["file"]: r["action"] for r in vrecs} == {"A1_t01.mkv": "exempt", "B1_t07.mkv": "deleted"})
    frecs = [json.loads(l) for l in F.LOG.read_text(encoding="utf-8").splitlines()]
    expect("source-deleted row lands", [r["rowType"] for r in frecs] == ["source-deleted"])

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    f = root / "Disc"
    f.mkdir()
    (f / "A1_t01.mkv").touch()
    (f / "B1_t07.mkv").touch()
    fm = root / "fc.json"
    fm.write_text(json.dumps({"folder": str(f), "outputs": [{"name": "W.mkv", "source": "A1_t01.mkv"}]}), encoding="utf-8")
    rows = [r for r in C.vacuum_scan([f], C.vacuum_manifests([str(fm)])) if r["file"] != "B1_t07.mkv"]
    vp = root / "stale.json"
    vp.write_text(json.dumps({"rows": rows}), encoding="utf-8")
    (f / "C1_t00.mkv").touch()
    F.LOG = root / "fc-runlog.jsonl"
    try:
        F.purge(f, [f / "A1_t01.mkv"], str(vp), str(fm))
        expect("in-run drift stops purge", False)
    except SystemExit:
        expect("in-run drift stops purge", True)
    expect("drift keeps every source", (f / "A1_t01.mkv").exists() and (f / "B1_t07.mkv").exists() and not F.LOG.exists())

made = []


def disc_case(shape):
    """A passing folder plus an original disc of the given shape; returns (root, folder, disc)."""
    root = Path(tempfile.mkdtemp())
    made.append(root)
    f = root / "Library" / "1955 - Disc"
    f.mkdir(parents=True)
    (f / "A1_t01.mkv").write_bytes(b"x" * 10)
    (f / "Work.mkv").touch()
    if shape == "video_ts":
        disc = root / "Downloads" / "Disc" / "VIDEO_TS"
        disc.mkdir(parents=True)
        (disc / "VIDEO_TS.IFO").write_bytes(b"i" * 3)
        (disc / "VTS_01_1.VOB").write_bytes(b"v" * 7)
    elif shape == "bdmv":
        disc = root / "Downloads" / "Disc"
        (disc / "BDMV" / "STREAM").mkdir(parents=True)
        (disc / "BDMV" / "STREAM" / "00001.m2ts").write_bytes(b"b" * 5)
    elif shape == "iso":
        disc = root / "Downloads" / "Disc.iso"
        disc.parent.mkdir(parents=True)
        disc.write_bytes(b"s" * 4)
    elif shape == "not a disc":
        disc = root / "Downloads" / "Notes"
        disc.mkdir(parents=True)
        (disc / "Work.mkv").touch()
    else:
        disc = root / "Library"
    F.LOG = root / "fc-runlog.jsonl"
    return root, f, disc


for shape in ("video_ts", "bdmv", "iso"):
    root, f, disc = disc_case(shape)
    F.purge(f, [f / "A1_t01.mkv"], None, str(root / "fc.json"), disc=disc)
    rows = [json.loads(l) for l in F.LOG.read_text(encoding="utf-8").splitlines()]
    expect(f"{shape}: original disc deleted after the sources", not disc.exists() and [r["rowType"] for r in rows] == ["source-deleted", "disc-deleted"])
    expect(f"{shape}: disc-deleted row records bytes", rows[-1]["bytes"] == {"video_ts": 10, "bdmv": 5, "iso": 4}[shape])
    expect(f"{shape}: works kept", (f / "Work.mkv").exists())

for shape in ("not a disc", "holds the outputs"):
    root, f, disc = disc_case(shape)
    try:
        F.purge(f, [f / "A1_t01.mkv"], None, str(root / "fc.json"), disc=disc)
        expect(f"{shape}: refused", False)
    except SystemExit:
        expect(f"{shape}: refused", True)
    expect(f"{shape}: refusal keeps every source and the disc", (f / "A1_t01.mkv").exists() and disc.exists() and not F.LOG.exists())

root, f, disc = disc_case("iso")
disc.unlink()
F.purge(f, [f / "A1_t01.mkv"], None, str(root / "fc.json"), disc=disc)
expect("disc already gone: sources still purge, row says so", [json.loads(l)["rowType"] for l in F.LOG.read_text(encoding="utf-8").splitlines()] == ["source-deleted", "disc-already-gone"])
for r in made:
    shutil.rmtree(r, ignore_errors=True)

print("FAIL: " + "; ".join(fails) if fails else "PASS")
sys.exit(bool(fails))
