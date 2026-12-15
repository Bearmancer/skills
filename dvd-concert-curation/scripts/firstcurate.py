"""First-curation whole-title split: cut whole-title rip MKVs into one verified,
chapter-named file per work. The base seam's missing shape — strategy B re-curates an
approved manifest and merge A merges per-movement rips; a disc folder holding only
whole-title rips (`A1_t00.mkv`, `title NN.mkv`, `<VolID>_tNN.mkv`) plus tags.json has
no other path. Uses the same mechanics as the base seam's strategy-B cuts (keyframe-
snapped stream-copy ranges, chapter/title metadata, the six checks adapted) and the
same contract: nothing deletes until a folder passes; stop, don't repair. A passing
folder deletes each whole-title source in the same run, once every source chapter and
every second of it (2 s slack) lies in a verified output; otherwise the source stays and
the run exits 1. Videos are stream-copied, so cuts land on keyframes just before the
chapter mark (at most one GOP, ~0.5 s).

Usage: uv run scripts/firstcurate.py <manifest.json>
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
  "vacuum": "vacuum.json",                        // optional: vacuum _t0N leftovers right before the sources go
  "discSource": "<abs path>",                     // optional: original VIDEO_TS/BDMV folder or .iso, deleted after the sources (owner 2026-12-13)
  "preVerifiedNote": "string",                    // required when outputs is empty: who verified the kept works
  "folderRename": "New Folder Name",              // optional, applied after pass
  "moves": [["old.mkv", "new.mkv"]]               // optional clean relocations
}
Runlog lands beside the manifest as firstcurate-runlog.jsonl (JSONL). Existing outputs
are re-verified, never overwritten. Exit 0 = folder passed; exit 1 = first failure
stopped the folder. Per-folder lock: one lane per folder.
"""

import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import curate as C


def log(row):
    row.setdefault("timestamp", C.now())
    C.emit(LOG, row)
    print(f"  runlog: {json.dumps(row, ensure_ascii=False)[:240]}")


def stats(o, atoms, pkts, header, allp):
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
    nominal_end = last["end"] if last["end"] is not None else (atoms[idx[-1]]["start"] if len(atoms) > idx[-1] else header["seconds"])
    keys = [p for p, k, _ in pkts if k and p <= nominal_start + 1e-6]
    if not keys:
        raise RuntimeError(f"no keyframe at/before {nominal_start:.3f}s in {o['source']}")
    cut_start = max(keys)
    chapter_times = [0.0] + [round(atoms[n - 1]["start"] - cut_start, 6) for n in idx[1:]]
    range_sec = nominal_end - cut_start
    range_video = sum(sz for p, _, sz in pkts if cut_start <= p < nominal_end)
    expected = sum(sz for t, sz in allp if cut_start <= t < nominal_end)
    return {"cutStart": round(cut_start, 6), "nominalEnd": round(nominal_end, 6), "chapterTimes": chapter_times, "rangeSec": round(range_sec, 3), "rangeVideoBytes": range_video, "audioTruth": "range packets, all streams", "expectedBytes": int(expected)}


def _all_stream_packets(path):
    code, text = C.run_out(["ffprobe", "-v", "error", "-show_entries", "packet=pts_time,size", "-of", "json", str(path)])
    if code != 0:
        raise RuntimeError(f"ffprobe packet scan failed on {path}")
    return [(float(x["pts_time"]), int(x["size"])) for x in json.loads(text).get("packets", []) if x.get("pts_time") not in (None, "N/A") and x.get("size") is not None]


def cut_one(folder, o, c):
    out_path = folder / o["name"]
    src = folder / o["source"]
    seek = ["-ss", f"{c['cutStart']:.6f}", "-to", f"{c['nominalEnd']:.6f}"]
    _, vcodec = C.run_out(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(src)])
    args = ["-i", src, *seek] if vcodec.strip() == "mpeg2video" else [*seek, "-i", src]
    code, text = C.run(["ffmpeg", "-v", "error", *args, "-map", "0", "-c", "copy", "-avoid_negative_ts", "make_zero", out_path])
    if code >= 2:
        raise RuntimeError(f"ffmpeg cut exit {code}: {text[-400:]}")
    chap_code = C.apply_chapters(out_path, C.chapters_xml(zip(c["chapterTimes"], o["chapterNames"])), WORK)
    title_code, _ = C.write_title(out_path, o["title"], WORK)
    return {"ffmpegExit": code, "ffmpegMessages": text.splitlines()[:5], "chaptersPropeditExit": chap_code, "titlePropeditExit": title_code}


def error_key(line):
    return re.sub(r"\d+", "#", re.sub(r"(?<=@ )[0-9a-fA-Fx]+", "", line)).strip()


def decode_errors(source_args):
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "repeat+error", *source_args, "-map", "0:v", "-map", "0:a", "-f", "null", "-"], capture_output=True)
    lines = r.stderr.decode("utf-8", "replace").splitlines()
    return r.returncode, Counter(error_key(x) for x in lines if x.strip())


def gaps(spans, seconds, chapter_count, mapped, slack=2.0):
    missing = sorted(set(range(1, chapter_count + 1)) - set(mapped))
    found = [f"chapters not in any output: {missing}"] if missing else []
    if not chapter_count:
        found.append("source has no chapters to match")
    reached = 0.0
    for start, end in [*sorted(spans), (seconds, seconds)]:
        if start - reached > slack:
            found.append(f"{reached:.1f}-{start:.1f} s not in any output")
        reached = max(reached, end)
    return found


def checks(folder, o, c):
    out_path = folder / o["name"]
    src = folder / o["source"]
    got = C.chapter_titles(out_path)
    want = o["chapterNames"]
    out_sec = C.video_seconds(out_path)
    tol = max(2.0, 0.05 * c["rangeSec"])
    out_bytes = out_path.stat().st_size
    size_pct = (out_bytes - c["expectedBytes"]) / c["expectedBytes"] * 100
    cut_exit, cut_errors = decode_errors(["-i", out_path])
    src_exit, src_errors = decode_errors(["-ss", f"{c['cutStart']:.6f}", "-to", f"{c['nominalEnd']:.6f}", "-i", src])
    added = dict(cut_errors - src_errors)
    segment = C.segment_title(out_path)
    gtitle = C.global_title(out_path)
    in_codecs, out_codecs = C.streams(src), C.streams(out_path)
    cs = {
        "chapters": {"expected": want, "actual": got, "pass": got == want},
        "duration": {"rangeSec": c["rangeSec"], "outputSec": round(out_sec, 3), "deltaSec": round(out_sec - c["rangeSec"], 3), "toleranceSec": round(tol, 3), "pass": abs(out_sec - c["rangeSec"]) <= tol},
        "codecs": {"input": in_codecs, "output": out_codecs, "pass": out_codecs == in_codecs},
        "size": {"truth": f"range video packets + {c['audioTruth']}", "expectedBytes": c["expectedBytes"], "outputBytes": out_bytes, "deltaPct": round(size_pct, 4), "bandPct": 2.0, "pass": abs(size_pct) <= 2.0},
        "decode": {"cutExit": cut_exit, "sourceExit": src_exit, "cutErrors": cut_errors.total(), "sourceErrors": src_errors.total(), "addedErrors": added, "pass": cut_exit in (0, src_exit) and not added},
        "title": {"expected": o["title"], "segment": segment, "global": gtitle, "stem": out_path.stem, "pass": segment == gtitle == out_path.stem == o["title"]},
    }
    return cs, all(x["pass"] for x in cs.values())


def disc_refusal(folder, disc):
    """Why `disc` may not be deleted as an original disc, or None: an .iso file, or a folder that is or
    holds VIDEO_TS/BDMV, has no MKV, and neither holds nor sits inside the outputs folder."""
    if not disc.exists():
        return None
    f, d = folder.resolve(), disc.resolve()
    if d == f or d in f.parents or f in d.parents:
        return "holds or sits inside the outputs folder"
    if d.is_file():
        return None if d.suffix.lower() == ".iso" else "a file that is not an .iso"
    if not (d.name.upper() in ("VIDEO_TS", "BDMV") or (d / "VIDEO_TS").is_dir() or (d / "BDMV").is_dir()):
        return "not a VIDEO_TS or BDMV disc"
    if any(d.rglob("*.mkv")):
        return "holds MKV files"
    return None


def purge(folder, sources, vacuum_plan, manifest_path, disc=None):
    if disc is not None and (why := disc_refusal(folder, Path(disc))):
        raise SystemExit(f"discSource {disc} refused: {why}; every source kept")
    if vacuum_plan:
        C.vacuum_in_run(folder, vacuum_plan, manifest_path)
    for src in sources:
        sz = src.stat().st_size
        src.unlink()
        log({"rowType": "source-deleted", "folder": str(folder), "source": src.name, "bytes": sz})
        print(f"    whole-title source deleted: {src.name} ({sz} B)")
    if disc is not None:
        d = Path(disc)
        if not d.exists():
            log({"rowType": "disc-already-gone", "folder": str(folder), "disc": str(d)})
            return
        sz = d.stat().st_size if d.is_file() else sum(p.stat().st_size for p in d.rglob("*") if p.is_file())
        d.unlink() if d.is_file() else shutil.rmtree(d)
        log({"rowType": "disc-deleted", "folder": str(folder), "disc": str(d), "bytes": sz})
        print(f"    original disc deleted: {d} ({sz} B)")


def main():
    global WORK, LOG
    mp = Path(sys.argv[1])
    base = mp.resolve().parent
    WORK = base / "work"
    LOG = base / "firstcurate-runlog.jsonl"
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
        spans, mapped = {}, {}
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
                c = stats(o, atoms_cache[src], pkts_cache[src], header_cache[src], allp_cache[src])
                row.update(c)
                if (folder / o["name"]).exists():
                    print("    existing output: re-verify, never overwritten")
                else:
                    row.update(cut_one(folder, o, c))
                row["checks"], row["pass"] = checks(folder, o, c)
                spans.setdefault(src, []).append((c["cutStart"], c["nominalEnd"]))
                mapped.setdefault(src, []).extend(o["chapters"])
                for k, v in row["checks"].items():
                    print(f"    {k}: {'PASS' if v['pass'] else 'FAIL'}  " + json.dumps({x: y for x, y in v.items() if x not in ("pass", "messages", "expected", "actual")}, ensure_ascii=False)[:220])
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
            if not a.exists() and b.exists():
                continue
            C.write_title(a, Path(mv[1]).stem, WORK)
            shutil.move(str(a), str(b))
            log({"rowType": "moved", "folder": str(folder), "from": mv[0], "to": mv[1]})
            print(f"    moved: {mv[0]} -> {mv[1]}")
        unproven = {s.name: g for s in spans if (g := gaps(spans[s], header_cache[s]["seconds"], len(atoms_cache[s]), mapped[s]))}
        if unproven:
            log({"rowType": "source-kept", "folder": str(folder), "unproven": unproven})
            sys.exit(1)
        purge(folder, spans, m.get("vacuum"), str(mp), disc=m.get("discSource"))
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
