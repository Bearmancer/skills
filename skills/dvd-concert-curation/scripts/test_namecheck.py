"""Check namecheck.py flags default MakeMKV names, titles differing from filenames,
unreadable files, leftover disc structure and correct exit codes.

Runs with: uv run test_namecheck.py
"""

import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
from namecheck import census, main, repeats
from names import plain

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


quiet = (lambda p: (p.stem, p.stem), lambda _: [])

with tempfile.TemporaryDirectory() as tmp:
	root = Path(tmp)
	prefix = len(str(root)) + 1
	for n in (239, 240, 241):
		(root / ("p" * (n - prefix - 4) + ".txt")).touch()
	over = [(p, why) for p, why in census([root], *quiet) if why == "path over 240 characters"]
	expect("path of 239 passes", not any(len(str(p)) == 239 for p, _ in over))
	expect("path of 240 passes", not any(len(str(p)) == 240 for p, _ in over))
	expect("path of 241 is a finding naming it", [len(str(p)) for p, _ in over] == [241])

with tempfile.TemporaryDirectory() as tmp:
	root = Path(tmp)
	(root / "Tchaikovsky Festival").mkdir()
	for f in ("VTS_01_1.VOB", "VIDEO_TS.IFO", "VIDEO_TS.BUP", "disc.iso", "00001.m2ts"):
		(root / "Tchaikovsky Festival" / f).touch()
	(root / "Mehta_Uchida").mkdir()
	(root / "Mehta_Uchida" / "Uchida_Cover.jpg").touch()
	(root / "L. Bernstein medici" / "Scans").mkdir(parents=True)
	(root / "L. Bernstein medici" / "Scans" / "front.png").touch()
	good = root / "1955 - Dvorak"
	(good / "Scans").mkdir(parents=True)
	(good / "Scans" / "back.jpg").touch()
	(good / "Booklet").mkdir()
	(good / "Booklet" / "booklet.pdf").touch()
	(good / "cover.jpg").touch()
	(good / "Dvorak's Slavonic Dances - X (1955).mkv").touch()
	(good / "tags.json").touch()
	nested = root / "1948 to 1952 - Toscanini" / "Volume-1"
	nested.mkdir(parents=True)
	(nested / "Verdi's Aida - Toscanini (1949).mkv").touch()
	(nested / "tags.json").touch()
	(root / "Karajan - Live in Berlin [SACD FLAC]" / "Disc 01").mkdir(parents=True)
	(root / "Karajan - Live in Berlin [SACD FLAC]" / "Disc 01" / "01-01. Sinfonia.flac").touch()
	(root / "Loose").mkdir()

	got = census([root], *quiet)
	left = sorted(p.name for p, why in got if why == "disc image file left")
	expect("disc image files are findings", left == sorted(["VTS_01_1.VOB", "VIDEO_TS.IFO", "VIDEO_TS.BUP", "disc.iso", "00001.m2ts"]))
	images = sorted(p.name for p, why in got if why == "folder holds only images")
	expect("image-only folders are findings, art folders inside a disc are not", images == ["L. Bernstein medici", "Mehta_Uchida"])
	expect("without --library, untagged folders keep their names", not any(why == "folder name lacks recording years" for _, why in got))

	lib = {p.name for p, why in census([root], *quiet, library=True) if why == "folder name lacks recording years"}
	expect("library mode: every top-level folder with content needs years", lib == {"Tchaikovsky Festival", "Mehta_Uchida", "L. Bernstein medici", "Karajan - Live in Berlin [SACD FLAC]"})
	expect("library mode: nested multi-DVD folder and empty folder are not checked", not {"Volume-1", "Loose", "Disc 01"} & lib)
	expect("library flag reaches main", main(["--library", str(root)]) == 1)


def verdict(stem, title):
	with tempfile.TemporaryDirectory() as tmp:
		(Path(tmp) / f"{stem}.mkv").touch()
		return [why for _, why in census([Path(tmp)], lambda p: (title, title), lambda _: [])]


DIFFERS, CARRIES = ["title differs from filename"], ["filename carries a key or nickname"]
MAHLER = "Mahler's Symphony No. 2 - X (2010)"
for label, title, stem in [
	("key removed from title", "Mahler's Symphony No. 2 in C minor - X (2010)", MAHLER),
	("hyphen flat key removed", "Mahler's Symphony No. 2 in E-flat major - X (2010)", MAHLER),
	("hyphen sharp key removed", "Mahler's Symphony No. 2 in C-sharp minor - X (2010)", MAHLER),
	("straight quoted nickname removed", "Beethoven's Symphony No. 9 'Choral' - X (2010)", "Beethoven's Symphony No. 9 - X (2010)"),
	("curly quoted nickname removed", "Dvorak's Symphony No. 9 “From the New World” - X (2010)", "Dvorak's Symphony No. 9 - X (2010)"),
	("listed nickname removed from title", "Beethoven's Symphony No. 6, Op. 68 (Pastoral) - X (1995)", "Beethoven's Symphony No. 6, Op. 68 - X (1995)"),
	("version note in both is kept", "Bruckner's Symphony No. 8 (Dresden version) - X (1945)", "Bruckner's Symphony No. 8 (Dresden version) - X (1945)"),
	("orchestration note in both is kept", "Mussorgsky's Pictures (orch. Ravel) - X (1945)", "Mussorgsky's Pictures (orch. Ravel) - X (1945)"),
	("alternate-language title in both is kept", "Stravinsky's The Rite of Spring (Le Sacre du printemps) - X (1966)", "Stravinsky's The Rite of Spring (Le Sacre du printemps) - X (1966)"),
]:
	expect(label, verdict(stem, title) == [])
for label, title, stem, want in [
	("stem carrying a key is flagged", MAHLER, "Mahler's Symphony No. 2 in C minor - X (2010)", CARRIES),
	("stem carrying a quoted nickname is flagged", MAHLER, "Mahler's Symphony No. 2 'Resurrection' - X (2010)", CARRIES),
	("stem carrying a listed nickname is flagged", "Beethoven's Symphony No. 6 - X (1995)", "Beethoven's Symphony No. 6 (Pastoral) - X (1995)", CARRIES),
	("other composer with a key still differs", "Brahms's Symphony No. 2 in D major - X (2010)", MAHLER, DIFFERS),
	("version note missing from title differs", "Bruckner's Symphony No. 8 - X (1945)", "Bruckner's Symphony No. 8 (Dresden version) - X (1945)", DIFFERS),
	("orchestration note missing from title differs", "Mussorgsky's Pictures - X (1945)", "Mussorgsky's Pictures (orch. Ravel) - X (1945)", DIFFERS),
	("alternate-language title missing from title differs", "Stravinsky's The Rite of Spring - X (1966)", "Stravinsky's The Rite of Spring (Le Sacre du printemps) - X (1966)", DIFFERS),
	("unlisted parenthetical in title only differs", "Rossini's Overtures (Overture) - X (1976)", "Rossini's Overtures - X (1976)", DIFFERS),
]:
	expect(label, verdict(stem, title) == want)

for label, text in [
	("apostrophe after a letter is not a quote", "Mahler's Symphony No. 2"),
	("trailing possessive apostrophe is not a quote", "Strauss' Don Juan"),
	("key without a mode word is kept", "Symphony in C"),
	("closing quote followed by a letter is not a span", "Beethoven's Symphony No. 9 “Choral”s"),
]:
	expect(f"plain: {label}", plain(text) == text)
expect("plain: None stays None", plain(None) is None)

whole = [75, 600, 840, 1200, 660, 1180]
folder = {"renamed whole rip": whole, "work one": [75.4, 600, 840], "work two": [1200.5, 660, 1180]}
expect("a renamed whole rip is found, its works are not", repeats(folder) == {"renamed whole rip"})
expect("a whole rip beside its only work is found", repeats({"rip": [600, 840, 700, 900, 40], "work": [600, 840, 700, 900]}) == {"rip"})
expect("one song that is as long as another is no repeat", repeats({"concert": [200, 240, 180], "song": [201]}) == set())
expect("a work that is half of a longer one is no whole disc", repeats({"long": [600, 840, 900, 900], "short": [600, 840]}) == set())
expect("works that share nothing are clean", repeats({"a": [600, 840], "b": [1200, 660], "c": [300]}) == set())
expect("a copy of the same length is no whole disc", repeats({"a": [600, 840], "b": [600, 840]}) == set())

print("FAIL: " + "; ".join(fails) if fails else "PASS")
sys.exit(bool(fails))
