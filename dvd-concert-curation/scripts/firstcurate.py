"""First-curation whole-title split: cut whole-title rip MKVs into one verified,
chapter-named file per work. The base seam's missing shape — strategy B re-curates an
approved manifest and merge A merges per-movement rips; a disc folder holding only
whole-title rips (`A1_t00.mkv`, `title NN.mkv`, `<VolID>_tNN.mkv`) plus tags.json has
no other path. Uses the same mechanics as the base seam's strategy-B cuts (keyframe-
snapped stream-copy ranges, chapter/title metadata, the six checks adapted) and the
same contract: nothing deletes until a folder passes; sources never touched; stop
don't repair. Videos are stream-copied, so cuts land on keyframes just before the
chapter mark (at most one GOP, ~0.5 s).

Usage: uv run --quiet scripts/firstcurate.py <manifest.json>
Manifest shape:
{
  "folder": "<abs path>",
  "outputs": [
    {"name": "Out.mkv", "source": "A1_t00.mkv",
     "chapters": [2, 3, 4],                      // 1-based, contiguous, rising
     "chapterNames": ["1. ...", "2. ..."],        // one per chapter, in order
     "title": "TITLE without .mkv"}               // name == segment title == global TITLE
  ],
  "deleteAfterVerify": ["B1_t02.mkv"],            // clips, deleted only when folder passes
  "preVerifiedNote": "string",                    // required when outputs is empty: who verified the kept works
  "folderRename": "New Folder Name",              // optional, applied after pass
  "moves": [["old.mkv", "new.mkv"]]               // optional clean relocations
}
Runlog lands beside the manifest as firstcurate-runlog.jsonl (JSONL). Existing outputs
are re-verified, never overwritten. Exit 0 = folder passed; exit 1 = first failure
stopped the folder. Per-folder lock: one lane per folder.
"""
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).parent))
import curate as C

BASE = None


def log(row):
    row.setdefault("timestamp", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"  runlog: {json.dumps(row, ensure_ascii=False)[:240]}")


def stats(folder, o, atoms, pkts, header, allp):
    """Cut geometry + expected size, independent of whether the output exists.

    expectedBytes sums the packet sizes of ALL streams in the cut range (the cut is a
    faithful stream copy, so the output's byte count equals the source's bytes whose
    pts fall inside the range). Per-stream bit-rate math fails on mixed tracks (a
    DTS-HD MA stream reports bits_per_sample 24 but is compressed), so no audio-rate
    arithmetic is attempted here."""
    idx = o["chapters"]
    a0 = atoms[idx[0] - 1]
    last = atoms[idx[-1] - 1]
    nominal_start = a0["start"]
    nominal_end = last["end"] if last["end"] is not None else (
        atoms[idx[-1]]["start"] if len(atoms) > idx[-1] else header["seconds"])
    keys = [p for p, k, _ in pkts if k and p <= nominal_start + 1e-6]
    if not keys:
        raise RuntimeError(f"no keyframe at/before {nominal_start:.3f}s in {o['source']}")
    cut_start = max(keys)
    chapter_times = [0.0] + [round(atoms[n - 1]["start"] - cut_start, 6) for n in idx[1:]]
    range_sec = nominal_end - cut_start
    range_video = sum(sz for p, _, sz in pkts if cut_start <= p < nominal_end)
    expected = sum(sz for t, sz in allp if cut_start <= t < nominal_end)
    return {"cutStart": round(cut_start, 6), "nominalEnd": round(nominal_end, 6),
            "chapterTimes": chapter_times, "rangeSec": round(range_sec, 3),
            "rangeVideoBytes": range_video,
            "audioTruth": "range packets, all streams",
            "expectedBytes": int(expected)}


def _all_stream_packets(path):
    code, text = C.run_out(["ffprobe", "-v", "error", "-show_entries", "packet=pts_time,size",
                            "-of", "json", str(path)])
    if code != 0:
        raise RuntimeError(f"ffprobe packet scan failed on {path}")
    return [(float(x["pts_time"]), int(x["size"]))
            for x in json.loads(text).get("packets", [])
            if x.get("pts_time") not in (None, "N/A") and x.get("size") is not None]


def cut_one(folder, o, c):
    out_path = folder / o["name"]
    code, text = C.run(["ffmpeg", "-v", "error", "-ss", f"{c['cutStart']:.6f}", "-to", f"{c['nominalEnd']:.6f}",
                        "-i", folder / o["source"], "-map", "0", "-c", "copy",
                        "-avoid_negative_ts", "make_zero", out_path])
    if code >= 2:
        raise RuntimeError(f"ffmpeg cut exit {code}: {text[-400:]}")
    atoms_xml = "".join(
        f'    <ChapterAtom>\n      <ChapterTimeStart>{C.fmt_time(t)}</ChapterTimeStart>\n'
        f'      <ChapterDisplay>\n        <ChapterString>{escape(n)}</ChapterString>\n'
        "      </ChapterDisplay>\n    </ChapterAtom>\n"
        for t, n in zip(c["chapterTimes"], o["chapterNames"]))
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<Chapters>\n  <EditionEntry>\n'
           + atoms_xml + "  </EditionEntry>\n</Chapters>\n")
    tmp = WORK / "chapters-tmp.xml"
    tmp.write_text(xml, encoding="utf-8")
    try:
        chap_code, _ = C.run(["mkvpropedit", out_path, "--chapters", tmp], check=True)
    finally:
        tmp.unlink(missing_ok=True)
    title_code, _ = C.write_title(out_path, o["title"], WORK)
    return {"ffmpegExit": code, "ffmpegMessages": text.splitlines()[:5],
            "chaptersPropeditExit": chap_code, "titlePropeditExit": title_code}


def checks(folder, o, c):
    out_path = folder / o["name"]
    src = folder / o["source"]
    p = subprocess.run(["ffprobe", "-v", "error", "-show_chapters", "-of", "json", out_path],
                       capture_output=True)
    got = [x.get("tags", {}).get("title", "") for x in json.loads(p.stdout.decode("utf-8", "replace")).get("chapters", [])]
    want = o["chapterNames"]
    out_sec = C.video_seconds(out_path)
    tol = max(2.0, 0.05 * c["rangeSec"])
    out_bytes = out_path.stat().st_size
    size_pct = (out_bytes - c["expectedBytes"]) / c["expectedBytes"] * 100
    dec_code, dec_text = C.run(["ffmpeg", "-v", "error", "-xerror", "-i", out_path,
                                "-map", "0:v", "-map", "0:a", "-f", "null", "-"])
    _, jt = C.run_out(["mkvmerge", "-J", out_path])
    segment = json.loads(jt)["container"]["properties"].get("title")
    gtitle = C.global_title(out_path)
    cs = {
        "chapters": {"expected": want, "actual": got, "pass": got == want},
        "duration": {"rangeSec": c["rangeSec"], "outputSec": round(out_sec, 3),
                     "deltaSec": round(out_sec - c["rangeSec"], 3), "toleranceSec": round(tol, 3),
                     "pass": abs(out_sec - c["rangeSec"]) <= tol},
        "codecs": {"input": C.streams(src), "output": C.streams(out_path),
                   "pass": C.streams(out_path) == C.streams(src)},
        "size": {"truth": f"range video packets + {c['audioTruth']}", "expectedBytes": c["expectedBytes"],
                 "outputBytes": out_bytes, "deltaPct": round(size_pct, 4), "bandPct": 2.0,
                 "pass": abs(size_pct) <= 2.0},
        "decode": {"exit": dec_code, "messages": dec_text.splitlines()[:20], "pass": dec_code == 0},
        "title": {"expected": o["title"], "segment": segment, "global": gtitle, "stem": out_path.stem,
                  "pass": segment == gtitle == out_path.stem == o["title"]},
    }
    return cs, all(x["pass"] for x in cs.values())


def main():
    global BASE, WORK, LOG
    mp = Path(sys.argv[1])
    BASE = mp.resolve().parent
    WORK = BASE / "work"
    LOG = BASE / "firstcurate-runlog.jsonl"
    m = json.loads(mp.read_text(encoding="utf-8"))
    folder = Path(m["folder"])
    WORK.mkdir(exist_ok=True)
    if not m.get("outputs") and not m.get("preVerifiedNote"):
        raise SystemExit("manifest has no outputs and no preVerifiedNote; never delete clips without verified works")
    if m.get("preVerifiedNote"):
        log({"rowType": "pre-verified-note", "folder": str(folder), "note": m["preVerifiedNote"]})
    lock = folder / ".firstcurate.lock"
    try:
        lock.open("x").close()
    except FileExistsError:
        raise SystemExit(f"another lane holds {lock.name}; never run two writers on one folder")
    try:
        atoms_cache, pkts_cache, header_cache, allp_cache = {}, {}, {}, {}
        for o in m["outputs"]:
            src = folder / o["source"]
            if src not in atoms_cache:
                atoms_cache[src] = C.title_atoms(src)
                header_cache[src] = C.probe_header(src)
                pkts_cache[src] = C.video_packet_index(src)
                allp_cache[src] = _all_stream_packets(src)
            row = {"rowType": "output", "folder": str(folder), "output": o["name"], "pass": False, "error": None}
            print(f"--- {o['name']}")
            try:
                c = stats(folder, o, atoms_cache[src], pkts_cache[src], header_cache[src], allp_cache[src])
                row.update(c)
                if (folder / o["name"]).exists():
                    print("    existing output: re-verify, never overwritten")
                else:
                    row.update(cut_one(folder, o, c))
                row["checks"], row["pass"] = checks(folder, o, c)
                for k, v in row["checks"].items():
                    print(f"    {k}: {'PASS' if v['pass'] else 'FAIL'}  "
                          + json.dumps({x: y for x, y in v.items() if x not in ('pass', 'messages', 'expected', 'actual')},
                                       ensure_ascii=False)[:220])
            except Exception as e:
                row["error"] = str(e)
                print(f"    FAILED: {e}")
            log(row)
            if not row["pass"]:
                print("folder stopped at first failure; nothing repaired, sources kept")
                sys.exit(1)
        for clip in m.get("deleteAfterVerify", []):
            cp = folder / clip
            if not cp.exists():
                print(f"    clip already gone: {clip}")
                continue
            sz = cp.stat().st_size
            cp.unlink()
            log({"rowType": "clip-deleted", "folder": str(folder), "clip": clip, "bytes": sz})
            print(f"    clip deleted after verify: {clip} ({sz} B)")
        for mv in m.get("moves", []):
            a, b = folder / mv[0], folder / mv[1]
            C.write_title(a, Path(mv[1]).stem, WORK)
            shutil.move(str(a), str(b))
            log({"rowType": "moved", "folder": str(folder), "from": mv[0], "to": mv[1]})
            print(f"    moved: {mv[0]} -> {mv[1]}")
        if m.get("folderRename"):
            new = folder.parent / m["folderRename"]
            shutil.move(str(folder), str(new))
            log({"rowType": "folder-renamed", "folder": str(folder), "to": str(new)})
            print(f"    folder renamed: {folder.name} -> {new.name}")
        print("FOLDER PASS")
        log({"rowType": "folder-summary", "folder": str(folder), "pass": True})
    finally:
        lock.unlink(missing_ok=True)


if __name__ == "__main__":
    main()