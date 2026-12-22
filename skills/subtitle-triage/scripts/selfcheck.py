"""The check bar of fit.py: `uv run selfcheck.py [name part]`. Needs ffmpeg and ffprobe on PATH, and no library.

The videos and subtitles are made up in a temporary folder.
"""

import itertools
import random
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

sys.dont_write_bytecode = True
import fit

WORLD = tempfile.TemporaryDirectory(prefix="fit check é ", ignore_cleanup_errors=True)
ROOT = Path(WORLD.name).resolve()
RUNTIME = 1320
CASES = []


def case(fn):
	CASES.append((fn.__name__, fn))
	return fn


def new(name):
	return ROOT / f"{len(list(ROOT.iterdir()))} {name}"


def talk(seed, runtime=RUNTIME, on_screen=0.75):
	"""Made-up dialogue as cues: lines of made-up words, with one of a few names in every third line."""
	rng = random.Random(seed)
	vocabulary = ["".join(rng.choices("abdegiklmnoprstu", k=rng.randint(2, 7))) for _ in range(900)]
	cues, at = [], 2.0
	while at < runtime - 6:
		length = rng.uniform(1.2, 3.8)
		line = rng.choices(vocabulary, k=rng.randint(3, 9))
		if rng.random() < 0.35:
			line.insert(rng.randint(1, len(line)), rng.choice(["Bruce", "Selina", "Gotham", "1987"]))
		cues.append((at, at + length, " ".join(line).capitalize() if line[0].islower() and not any(w[0].isupper() for w in line) else " ".join(line)))
		at += length / on_screen * rng.uniform(0.8, 1.2)
	return cues


def moved(cues, by=0.0, speed=1.0, jitter=0.0):
	rng = random.Random(1)
	return [(s * speed + by + rng.uniform(-jitter, jitter), e * speed + by + rng.uniform(-jitter, jitter), t) for s, e, t in cues]


def clock(t):
	ms = round(max(t, 0) * 1000)
	return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def srt(cues, name="sub.srt", encoding="utf-8", newline="\n"):
	path = new(name)
	text = "\n".join(f"{i}\n{clock(s)} --> {clock(e)}\n{t}\n" for i, (s, e, t) in enumerate(cues, 1))
	path.write_bytes(text.replace("\n", newline).encode(encoding))
	return path


def ffmpeg(*args):
	subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True, stdin=subprocess.DEVNULL)


def video(*tracks, audio=(), runtime=RUNTIME):
	"""An MKV of `runtime` seconds. Tracks: (SRT, language, title or None). Audio: (Hz, language, seconds of delay)."""
	path = new("video.mkv")
	inputs = ["-f", "lavfi", "-i", f"color=s=16x16:r=1:d={runtime}"]
	outputs = ["-map", "0:v"]
	for i, (hz, lang, delay) in enumerate(audio):
		inputs += ["-itsoffset", delay, "-f", "lavfi", "-i", f"sine=f={hz}:r=8000:d={runtime - delay}"]
		outputs += ["-map", f"{i + 1}:a", *([f"-metadata:s:a:{i}", f"language={lang}"] if lang else [])]
	for i, (file, lang, title) in enumerate(tracks):
		inputs += ["-i", file]
		outputs += ["-map", f"{i + 1 + len(audio)}:s", *([f"-metadata:s:s:{i}", f"language={lang}"] if lang else []), *([f"-metadata:s:s:{i}", f"title={title}"] if title else [])]
	ffmpeg(*inputs, *outputs, "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "pcm_s16le", "-c:s", "srt", path)
	return path


def file_in(suffix, cues):
	path = new(f"sub.{suffix}")
	ffmpeg("-i", srt(cues), path)
	return path


def cli(*args):
	done = subprocess.run([sys.executable, fit.__file__, *map(str, args)], check=False, capture_output=True, encoding="utf-8")
	return done.returncode, done.stdout + done.stderr


def measured(cues, reference, runtime=RUNTIME, **options):
	found = fit.measure([fit.Cue(*c) for c in sorted(cues)], [fit.Cue(*c) for c in reference], runtime, **options)
	return found, [name for name, held in fit.tests(found).items() if not held], fit.reading(found)


SPOKEN = talk(1)
FOREIGN = [(s, e, " ".join(re.sub(r"^[a-z]+$", lambda m: m[0][::-1] + "x", w) for w in t.split())) for s, e, t in SPOKEN]


@case
def a_fitting_file_is_good():
	found, failed, _ = measured(moved(SPOKEN, 0.2, jitter=0.15), SPOKEN)
	assert not failed and abs(found.drift - 0.2) < 0.1 and found.speed == 1, found


@case
def a_late_file_is_caught_and_its_offset_named():
	for late in (15, 2.5, -8, 70):
		found, failed, story = measured(moved(SPOKEN, late), SPOKEN)
		assert set(failed) == {"cosine", "drift"} | ({"anchors"} if abs(late) > 5 else set()) and abs(found.late - late) < 0.11 and abs(found.drift - late) < 0.2, (late, found)
		assert found.realigned > 0.9 and ("late" if late > 0 else "early") in story, (story, found)
	_, _, story = measured(moved(SPOKEN, 200), SPOKEN)
	assert "200 s late" in story and "--max-offset" in story, story
	assert measured(moved(SPOKEN, 200), SPOKEN, reach=250.0)[0].realigned > 0.9


@case
def a_frame_rate_mismatch_is_named():
	for speed in (25 / fit.NTSC, fit.NTSC / 25, 25 / 24, 24 / 25):
		found, failed, story = measured(moved(SPOKEN, 1.0, speed), SPOKEN)
		assert failed and abs(found.speed * speed - 1) < 1e-6 and "frame rate" in story, (speed, story, found)
		steps = [b.drift - a.drift for a, b in itertools.pairwise(found.buckets[:5])]
		assert all(abs(abs(step) / 4 - 60 * abs(speed - 1)) < 0.3 for step in steps), found.buckets
	assert measured(moved(SPOKEN, 0.1, jitter=0.4), SPOKEN)[0].speed == 1


@case
def a_stretch_without_anchors_keeps_its_place():
	found, *_ = measured([c for c in moved(SPOKEN, 1.0, 25 / fit.NTSC) if not 230 < c[0] < 490], SPOKEN)
	assert found.buckets[1].drift is None and found.buckets[2].drift > 20 and " - " in fit.report("sub", found), found.buckets


@case
def a_jump_part_way_is_never_good():
	for share, jump, by in itertools.product((0.3, 0.6, 0.8), (6, 30, -10), (0, 0.3)):
		for spoken, translated in ((SPOKEN, False), (FOREIGN, True)):
			found, failed, story = measured([(s + by + (jump if s > share * RUNTIME else 0), e + by + (jump if s > share * RUNTIME else 0), t) for s, e, t in spoken], SPOKEN, translated=translated)
			assert "drift" in failed and "another cut" in story, (share, jump, story, found)


@case
def other_words_part_way_are_never_good():
	found, failed, story = measured([c for c in SPOKEN if c[0] < 960] + [c for c in talk(9) if c[0] >= 960], SPOKEN)
	assert found.anchors > 0.6 and failed == ["anchors"] and "not from 16 to 20 min, 20 to 24 min" in story, (failed, story, found)


@case
def another_video_is_not_a_late_one():
	trailer = [c for c in talk(2) if c[1] < 172]
	found, failed, story = measured(trailer, SPOKEN)
	assert failed == ["coverage", "cosine", "anchors", "drift"] and found.coverage < 0.15 and found.anchors < 0.1 and "another video" in story, (found, story)
	found, failed, story = measured(talk(3), SPOKEN)
	assert "coverage" not in failed and {"cosine", "anchors", "drift"} <= set(failed) and "another video" in story, (found, story)


@case
def cues_past_the_end_are_counted_and_cover_nothing():
	promo = [(RUNTIME + 5 + 3 * i, RUNTIME + 7 + 3 * i, "next week on this channel") for i in range(60)]
	found, failed, _ = measured(SPOKEN + promo, SPOKEN)
	assert not failed and found.beyond == 60 and found.coverage == measured(SPOKEN, SPOKEN)[0].coverage, found


@case
def a_translation_is_matched_on_names_and_numbers():
	other = talk(4)
	found, failed, _ = measured(moved(FOREIGN, 0.3), SPOKEN, translated=True)
	assert not failed and found.counted >= 100 and abs(found.drift - 0.3) < 0.1, found
	found, failed, story = measured(moved(FOREIGN, 20), SPOKEN, translated=True)
	assert failed and abs(found.late - 20) < 0.11 and abs(found.drift - 20) < 0.2 and "late" in story, (found, story)
	assert "anchors" in measured(FOREIGN, SPOKEN)[1], "without --translated the words cannot match"
	assert {"cosine", "drift"} & set(measured(other, SPOKEN, translated=True)[1])


@case
def too_few_anchors_pass_nothing():
	found, failed, story = measured([(s, e, "la la") for s, e, _ in SPOKEN], SPOKEN)
	assert found.anchors is None and found.drift is None and failed == ["anchors", "drift"] and not story, (found, story)


@case
def a_quiet_video_is_left_to_a_person():
	quiet = talk(6, on_screen=0.52)
	_, failed, story = measured(moved(quiet, 0.2), quiet)
	assert failed == ["coverage"] and "quiet" in story, (failed, story)
	_, failed, story = measured(SPOKEN[: len(SPOKEN) // 2], SPOKEN)
	assert "coverage" in failed and "quiet" not in story, (failed, story)


@case
def tags_and_sound_notes_are_not_words():
	noisy = [(s, e, f"<i>{{\\an8}}[DOOR SLAMS] BRUCE WAYNE: {t}</i> ♪") for s, e, t in SPOKEN]
	found, failed, _ = measured(noisy, SPOKEN)
	assert not failed and found.anchors > 0.95, found


@case
def every_encoding_and_format_reads_the_same():
	lines = [(s, e, f"{t}\ncafé") for s, e, t in SPOKEN[:40]]
	plain = fit.read_cues(srt(lines))
	assert len(plain) == 40 and plain[3].text == lines[3][2] and abs(plain[3].start - lines[3][0]) < 0.001
	for encoding, newline in (("utf-8-sig", "\r\n"), ("utf-16", "\r\n"), ("cp1252", "\n")):
		assert fit.read_cues(srt(lines, encoding=encoding, newline=newline)) == plain, encoding
	for suffix in ("ass", "vtt"):
		again = fit.read_cues(file_in(suffix, lines))
		assert len(again) == 40 and all(abs(a.start - b.start) < 0.011 for a, b in zip(again, plain, strict=True)), suffix
		assert [w.text for w in fit.words(again)] == [w.text for w in fit.words(plain)], suffix
	old = new("old.ass")
	old.write_bytes(file_in("ass", lines).read_bytes().decode("utf-8").encode("cp1252"))
	assert len(fit.read_cues(old)) == 40 and fit.read_cues(old)[3].text.endswith("café"), "ffmpeg drops lines that are not UTF-8"
	assert fit.read_cues(srt([(1, 2, "in\n1987"), (3, 4, "42")])) == [(1, 2, "in\n1987"), (3, 4, "42")], "a line that is only a number"


@case
def the_reference_is_the_whole_track_in_the_right_language():
	signs = srt(SPOKEN[::40])
	good, late, other = srt(moved(SPOKEN, 0.1), "good.srt"), srt(moved(SPOKEN, 15), "late.srt"), srt(talk(2), "other.srt")
	clip = video((srt(moved(SPOKEN, 9)), "por", None), (srt(SPOKEN), "eng", "Forced"), (signs, "eng", None), (srt(SPOKEN), "eng", "SDH"), audio=[(440, "eng", 0)])
	before = sorted(clip.parent.iterdir())
	code, said = cli(clip, other, late, good, "--out", ROOT / "refs")
	assert code == 1 and "SDH" in said and said.index("good.srt: GOOD") < said.index("late.srt: NOT GOOD") < said.index("other.srt: NOT GOOD") and "15.0 s late" in said, said
	assert sorted(set(clip.parent.iterdir()) - set(before)) == [ROOT / "refs"], "wrote beside the video"
	assert cli(clip, good)[0] == 0
	code, said = cli(clip, good, "--stream", 2)
	assert "stream 2 (subtitle, por" in said and "only names and numbers" in said and code == 1, said


@case
def without_a_text_track_the_right_audio_is_handed_over():
	sub = srt(SPOKEN)
	clip = video(audio=[(400, "por", 0), (1000, "eng", 3)])
	code, said = cli(clip, sub, "--out", ROOT / "audio")
	wav = ROOT / "audio" / "ref.2.wav"
	assert code == 3 and str(wav) in said and "--translated" not in said, said
	with wave.open(str(wav)) as sound:
		assert (sound.getnchannels(), sound.getframerate()) == (1, 16000)
		samples = memoryview(sound.readframes(16000 * 5)).cast("h")
	assert max(map(abs, samples[: int(16000 * 2.9)])) < 50, "the silence before a late track is lost, so every time shifts"
	heard = samples[int(16000 * 3.5) : int(16000 * 4.5)]
	crossings = sum(a < 0 <= b for a, b in itertools.pairwise(heard))
	assert abs(crossings - 1000) < 20, f"{crossings} Hz: the wrong track"
	assert cli(clip, sub, "--reference", srt(moved(SPOKEN, 0.2)))[0] == 0
	code, said = cli(clip, sub, "--stream", 1, "--out", ROOT / "audio")
	assert code == 3 and "--translated" in said, said
	code, said = cli(video(audio=[(400, "por", 0), (1000, "spa", 0)], runtime=30), sub)
	assert code == 2 and "--stream" in said and "spa" in said, said


@case
def picture_tracks_are_never_the_reference():
	streams = [
		{"index": 0, "codec_type": "subtitle", "codec_name": "hdmv_pgs_subtitle", "tags": {"language": "eng"}},
		{"index": 1, "codec_type": "subtitle", "codec_name": "subrip", "disposition": {"forced": 1}, "tags": {"language": "eng"}},
	]
	assert fit.text_tracks(streams, ["eng"]) == []
	streams += [{"index": 2, "codec_type": "subtitle", "codec_name": "ass", "tags": {"language": "ger"}}, {"index": 3, "codec_type": "subtitle", "codec_name": "ass"}]
	assert [s["index"] for s in fit.text_tracks(streams, ["eng"])] == [3], "an untagged track goes before one in another language"


@case
def the_running_time_is_the_picture_s():
	clip = video((srt([*SPOKEN[:10], (200, 260, "a cue long after the end")]), "eng", None), runtime=60)
	assert abs(fit.probe(clip)[0] - 60) < 1.1, fit.probe(clip)[0]
	real = fit.run
	fit.run = lambda *command: real(*command).replace(b'"DURATION"', b'"DURATION-eng"').replace(b'"streams": [', b'"streams": [{"index": 9},')
	try:
		runtime, streams = fit.probe(clip)
		assert abs(runtime - 60) < 1.1, "mkvmerge adds a language to the tag's name"
		assert [s["codec_type"] for s in streams] == ["video", "subtitle"], "a stream of no known kind"
	finally:
		fit.run = real


@case
def what_cannot_be_measured_says_so():
	sub, clip = srt(SPOKEN), video(runtime=20)
	empty = new("empty.srt")
	empty.write_text("not a subtitle")
	for args, word in (((clip, empty), "no cues"), ((clip, ROOT / "gone.srt"), "no such file"), ((ROOT / "gone.mkv", sub), "no such file"), ((clip, sub), "no audio"), ((empty, sub), "ffprobe"), ((clip, sub, "--stream", 7), "--stream 7")):
		code, said = cli(*args)
		assert code == 2 and word in said and "Traceback" not in said, (word, code, said)


@case
def a_crash_is_not_a_verdict():
	code = f"import sys, runpy; sys.argv = ['fit.py', {str(srt(SPOKEN))!r}, 'x.srt']; import pathlib; pathlib.Path.is_file = None; runpy.run_path({fit.__file__!r}, run_name='__main__')"
	assert subprocess.run([sys.executable, "-c", code], check=False, capture_output=True).returncode == 2


def verdict(fn):
	try:
		fn()
		return ""
	except Exception as error:  # noqa: BLE001 - a case fails on any error
		return f"{type(error).__name__}: {str(error)[:2500]}"


if __name__ == "__main__":
	sys.stdout.reconfigure(encoding="utf-8")
	chosen = [c for c in CASES if "".join(sys.argv[1:2]) in c[0]]
	failed = [f"{name}: {why}" for name, fn in chosen if (why := verdict(fn))]
	print(*(f"FAIL {line}" for line in failed), f"{len(chosen) - len(failed)} of {len(chosen)} passed", sep="\n")
	raise SystemExit(bool(failed) or not chosen)
