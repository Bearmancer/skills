"""Check namecheck.py flags default MakeMKV names, titles differing from filenames,
unreadable files, leftover disc structure and correct exit codes.

Runs with: uv run scripts/test_namecheck.py
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from namecheck import census, main

DEFAULTS = ["A1_t00", "B2_t01", "A10_t05", "title_t05", "title 07", "title12", "MAHLER5_t01", "Extras_t3"]
KEPT = ["Verdi's Aida - Arturo Toscanini (1949)", "Applause", "Titles and Credits", "Mahler's Symphony No. 5 (2011)", "The McCartney Years - Volume One (film credits) (title rip)"]
fails = []


def expect(name, cond):
    if not cond:
        fails.append(name)


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "Extras (unidentified)").mkdir()
    for stem in DEFAULTS:
        (root / "Extras (unidentified)" / f"{stem}.mkv").touch()
    for stem in KEPT:
        (root / f"{stem}.MKV").touch()
    (root / "A1_t00.txt").touch()

    found = dict(census([root], lambda p: (p.stem, p.stem), lambda _: []))
    expect("every default name found, nothing else", sorted(p.stem for p in found) == sorted(DEFAULTS))
    expect("default reason", set(found.values()) == {"default name"})

    for label, titles in {"no segment": (None, "x"), "no global": ("x", None), "disc label": ("MAHLER5", None)}.items():
        got = census([root], lambda p, t=titles: tuple(p.stem if v == "x" else v for v in t), lambda _: [])
        expect(f"{label} flags every kept file", sum(why == "title differs from filename" for _, why in got) == len(KEPT))

    def broken(_):
        raise OSError("unreadable")

    expect("unreadable file is a finding", sum(why.startswith("unreadable") for _, why in census([root], broken, lambda _: [])) == len(KEPT))
    expect("offender folder exits 1", main([str(root)]) == 1)
    expect("missing root exits 2", main([str(root / "nope")]) == 2)
    empty = root / "empty"
    empty.mkdir()
    expect("clean folder exits 0", main([str(empty)]) == 0)

with tempfile.TemporaryDirectory() as tmp:
    disc = Path(tmp) / "Madrid" / "VIDEO_TS"
    disc.mkdir(parents=True)
    leftover = [(disc, "disc structure left")]
    expect("disc structure under a root is a finding", census([Path(tmp)]) == leftover)
    expect("disc structure given as the root is a finding", census([disc]) == leftover)
    expect("leftover disc structure exits 1", main([tmp]) == 1)

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    names = ["1967 to 1970 - Backhaus", "1983-09 to 1984 - Gilels", "1977-12-05 - Kubelik", "1955 - Dvorak", "Mahler's Symphony No. 5", "1955 Dvorak", "1955 -"]
    for n in names:
        (root / n).mkdir()
        (root / n / "tags.json").touch()
    (root / "Loose").mkdir()
    got = {p.name for p, why in census([root], lambda p: (p.stem, p.stem), lambda _: []) if why == "folder name lacks recording years"}
    expect("folders without years found, others and untagged folders kept", got == set(names[4:]))

print("FAIL: " + "; ".join(fails) if fails else "PASS")
sys.exit(bool(fails))
