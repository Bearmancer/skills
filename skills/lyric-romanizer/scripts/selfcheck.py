"""The check bar of dedupe_lyrics.py: `uv run selfcheck.py [name part]`.

Each case runs the script as its skill does, on a UTF-8 file, with a Windows console's code page as the default output
encoding. Exit 0 only when every case passes.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("dedupe_lyrics.py")
ENV = os.environ | {"PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252"}
CASES = []


def case(fn):
	CASES.append((fn.__name__, fn))
	return fn


def call(*argv, data=None):
	done = subprocess.run([sys.executable, str(SCRIPT), *argv], input=data, capture_output=True, env=ENV, check=False)
	out, err = (b.decode("utf-8").splitlines() for b in (done.stdout, done.stderr))
	assert done.returncode == 0, err[-1:]
	return [line for line in out if line], err


def run(*lines, encoding="utf-8"):
	"""The lines printed, and those on stderr."""
	with tempfile.TemporaryDirectory() as folder:
		song = Path(folder, "गीत song.txt")
		song.write_bytes("\n".join(lines).encode(encoding))
		return call(str(song))


def same(got, want):
	assert got == want, f"got {got!r}, want {want!r}"


def all_kept(*songs):
	"""Each song is a tuple of different lyrics: every line is printed."""
	for song in songs:
		same(run(*song)[0], list(song))


def one_kept(*songs):
	"""Each song is one lyric written several ways: only the first is printed."""
	for song in songs:
		same(run(*song)[0], [song[0]])


def dropped(*lines):
	"""Each line is dropped, and named on stderr."""
	for line in lines:
		out, err = run("la", line)
		same(out, ["la"])
		assert any(line in note for note in err), f"{line!r} dropped without a note: {err!r}"


@case
def order_and_count():
	out, err = run("b", "", "a", "b", "  a  ", "c")
	same(out, ["b", "a", "c"])
	same(err, ["kept 3, dropped 2 repeats"])


@case
def punctuation_case_and_invisible_characters_do_not_count():
	one_kept(("No, no!", "no no"), ("می\u200cروم", "میروم"), ("ＡＢＣ　ｄ", "abc d"), ("हाय", "हाय।"), ("한", "한"), ("जान\u0964", "जान"), ("کـہاں", "کہاں"), ("love ❤️", "love"))


@case
def a_mark_left_out_is_the_same_lyric():
	one_kept(("دِل", "دل"), ("دل", "دِل"), ("أنا", "انا"), ("آئے", "آیے"), ("ज़रा", "जरा"), ("पढ", "पढ़"), ("Всё", "Все"), ("رحمٰن", "رحمن"), ("محمدؐ", "محمد"), ("قالۖ", "قال"))


@case
def two_different_marks_are_two_lyrics():
	all_kept(("اِس دل میں", "اُس دل میں"), ("أنتَ", "أنتِ"), ("أن", "إن"))


@case
def a_form_that_fits_two_kept_lines_does_not_merge_them():
	same(run("اس", "اِس", "اُس")[0], ["اس", "اُس"])


@case
def letters_that_only_look_marked_are_two_lyrics():
	all_kept(("یہ آم", "یہ ام"), ("й", "и"), ("мой", "мои"), ("か", "が"), ("Te amo", "Te amó"), ("ma", "má", "mà"), ("ano", "año"), ("naïve", "naive"), ("कि", "की"))


@case
def one_letter_under_several_code_points_is_one_letter():
	one_kept(("ساقی", "ساقي", "ساقى"), ("کہاں", "كهاں"), ("سنة", "سنه", "سنۃ"))


@case
def a_repeat_written_another_way_is_named():
	for first, other in (("राज़", "राज"), ("لك علي", "لك على"), ("وردة", "ورده"), ("dos x 1", "dos x 2"), ("Te quiero", "Te quiero x 1000")):
		same(run(first, other, other, first)[1], ["kept 1, dropped 3 repeats", f"dropped as a repeat: {other} = {first}"])


@case
def a_repeat_mark_does_not_count():
	marks = ("(x2)", "[2x]", "{ x3 }", "(×2)", "x2", "x 2", "2x", "×2", "х2", "(repeat)", "(Repeat x2)", "(3 times)", "(2 раза)", "(2 बार)", "(2)", "(२)", "॥2॥", "।।२।।", "（x2）", "x2 (repeat)", "(x2).", "(x2),", "x2.", "(repeat 2 times)", "(repeat 3)", "(twice)", "(bis)", "(2 veces)", "(2 раз)", "(۲ بار)", "(2回)", "(2번)", "(2次)")
	one_kept(*(("हाय", f"हाय {mark}") for mark in marks), ("la", "la(x2)"))


@case
def words_that_end_a_lyric_are_not_a_repeat_mark():
	all_kept(("I want to", "I want to repeat"), ("I called you", "I called you 3 times"), ("Open the box 2", "Open the box 3"), ("mi", "mix2"), ("I was born in", "I was born in (1999)"), ("Take", "Take 2"))


@case
def section_labels_are_dropped():
	dropped("[Chorus]", "[Chorus: Artist]", "[Verse 1 - A]", "[サビ]", "【サビ】", "[अंतरा]", "[Guitar Solo]", "[Chorus] x2", "[Verse II]", "(Verse II)", "(Chorus)", "{Chorus}", "(Chorus: All)", "(Repeat Chorus x2)")
	dropped("Chorus:", "Verse 2", "Verse 2:", "Chorus x2", "Chorus (2x)", "Chorus: x2", "Chorus 1 x2:", "Chorus x2 (Repeat)", "Pre-Chorus:", "Repeat chorus", "repeat the chorus", "припев:", "Припев х2", "मुखड़ा:", "मुखडा 1", "サビ：", "Verse II", "1 куплет:", "2 куплет")
	names = "Intro Verse Chorus Pre-Chorus Post-Chorus Bridge Hook Refrain Interlude Instrumental Outro Coro Estribillo Mukhda Antara Sthayi Pallavi Anupallavi Charanam मुखड़ा अंतरा अन्तरा स्थायी مکھڑا انترا Припев Куплет Бридж サビ 후렴 副歌 主歌"
	out, err = run("la", *(f"{name}:" for name in names.split()))
	same(out, ["la"])
	same(len(err), 1 + len(names.split()))


@case
def a_lyric_that_holds_a_label_word_is_kept():
	all_kept(("Bridge", "Hook", "Repeat after me", "repeat me", "Chorus: la la la", "(Hook me up)", "(Hook - me up tonight)", "(ooh)", "[Chorus] la la", "Bridge over water"))


@case
def a_kept_line_that_may_be_a_label_is_named():
	same(run("Bridge", "Verse 1: Atif", "la")[1][1:], ["kept, maybe a label: Bridge", "kept, maybe a label: Verse 1: Atif"])


@case
def a_line_without_words_is_dropped():
	dropped("♪", "❤️", "...", "(x2)", "x2", "(Repeat)")


@case
def numbers_alone_are_lyrics():
	all_kept(
		("1", "2", "3"),
	)


@case
def stdin_and_a_byte_order_mark():
	same(run("दिल", "दिल", encoding="utf-8-sig")[0], ["दिल"])
	same(call(data="\ufeffदिल\r\nदिल\r\n".encode())[0], ["दिल"])


def verdict(fn):
	try:
		fn()
		return ""
	except Exception as e:  # noqa: BLE001 - a case fails on any error
		return f"{type(e).__name__}: {str(e)[:900]}"


sys.stdout.reconfigure(encoding="utf-8")
chosen = [c for c in CASES if "".join(sys.argv[1:2]) in c[0]]
failed = [f"{name}: {reason}" for name, fn in chosen if (reason := verdict(fn))]
print(*(f"FAIL {line}" for line in failed), f"{len(chosen) - len(failed)} of {len(chosen)} passed", sep="\n")
raise SystemExit(bool(failed) or not chosen)
