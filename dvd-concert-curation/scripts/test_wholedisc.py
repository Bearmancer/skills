"""Check whole-disc handling: decode-comparison noise is masked, source deletion is
proven by coverage, renamed whole rips are detected as repeats.

Runs with: uv run scripts/test_wholedisc.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import curate
from firstcurate import error_key, gaps
from namecheck import repeats

fails = []


def expect(name, cond):
    if not cond:
        fails.append(name)


expect("decoder addresses ignored", error_key("[mpeg2video @ 000001b0fada0c40] skipped MB in I-frame at 3 7")
       == error_key("[mpeg2video @ 0000023b92417180] skipped MB in I-frame at 12 4"))
expect("different errors stay different",
       error_key("[mpeg2video @ 0000023b] slice mismatch") != error_key("[mpeg2video @ 0000023b] Warning MVs not available"))

expect("complete cover", gaps([(0, 100), (99.5, 250), (250, 399.4)], 400, 5, [1, 2, 3, 4, 5]) == [])
expect("unmapped chapter", gaps([(0, 400)], 400, 3, [1, 3]) == ["chapters not in any output: [2]"])
expect("hole in the middle", gaps([(0, 100), (160, 400)], 400, 2, [1, 2]) == ["100.0-160.0 s not in any output"])
expect("uncovered head and tail", len(gaps([(30, 350)], 400, 1, [1])) == 2)
expect("no chapters proves nothing", gaps([], 400, 0, []) != [])

whole = [75, 600, 840, 1200, 660, 1180]
folder = {"renamed whole rip": whole, "work one": [75.4, 600, 840], "work two": [1200.5, 660, 1180]}
expect("renamed whole rip flagged, its works not", repeats(folder) == {"renamed whole rip"})
expect("unrelated works clean", repeats({"a": [600, 840], "b": [1200, 660], "c": [300]}) == set())
expect("duplicate of one sibling only is not a whole disc", repeats({"a": [600, 840], "b": [600, 840]}) == set())

curate.run_out = lambda _: (0, "")
expect("chapterless file reads as no chapters", curate.title_atoms(Path("x.mkv")) == [])

print("FAIL: " + "; ".join(fails) if fails else "PASS")
sys.exit(bool(fails))
