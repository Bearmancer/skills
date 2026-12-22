"""Measure whether subtitle files fit a video: `uv run fit.py VIDEO SUB [SUB ...]`. Needs ffmpeg and ffprobe on PATH.

Each SUB is compared with a reference that is in sync with the picture: the video's own text track, or a transcript of
its own audio. Without a text track this writes the audio to a WAV file and stops: transcribe that, then run again
with `--reference TRANSCRIPT`. Several SUBs are printed best first. Nothing is written beside the video.

Exit 0 when every SUB is GOOD, 1 when one is not, 2 when nothing could be measured, 3 when a transcript is needed.
"""

import argparse
import bisect
import collections
import itertools
import json
import re
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

# A SUB is GOOD only when all four hold. The line can be blunt: files that fit measured about 0.92, 0.79 and 0.2 s, and
# a trailer's subtitles on a full episode 0.27, 0.08 and 10% coverage.
COVERAGE = 0.60  # share of the running time with a cue on screen
COSINE = 0.85  # overlap of the two files' cue times, with SUB as it is
ANCHORS = 0.50  # share of SUB's cues whose words the reference says near the same time
DRIFT = 1.5  # seconds, the median distance between the same words in both

NEAR = 5.0  # seconds that count as "near the same time"
RUN = 3  # words in a row that make a match: one or two match by chance
STEP = 0.05  # seconds, the grid that cue times are laid on
BUCKET = 240  # seconds, one drift figure for each
FEWEST = 10  # anchors below which a share or a median says nothing
NTSC = 24000 / 1001
SPEEDS = (1, 25 / NTSC, NTSC / 25, 25 / 24, 24 / 25, 24 / NTSC, NTSC / 24)
TEXT_CODECS = {"subrip", "srt", "ass", "ssa", "mov_text", "webvtt", "text"}
PARTIAL = re.compile(r"\b(?:forced|signs?|songs?|comment)", re.IGNORECASE)  # titles of tracks that hold only some of the speech

TIME = r"(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{1,3})"
TIMING = re.compile(rf"^\s*{TIME}\s*-->\s*{TIME}.*$", re.MULTILINE)
MARKUP = re.compile(r"<[^>]*>|\{[^}]*\}|\[[^\]]*\]|\([^)]*\)|[♪♫#]|^\s*[A-Z][A-Z .'\d]+:", re.MULTILINE)
KANA_HAN = "\u3040-\u30ff\u3400-\u9fff"  # written without spaces, so each sign counts as a word
WORD = re.compile(rf"[{KANA_HAN}]|(?:(?![{KANA_HAN}])[^\W_])+(?:'[^\W_]+)*")
SENTENCE_START = re.compile(r"(?:^|[.!?…:]|\n)[\s\"'“‘¿¡-]*$")

Cue = collections.namedtuple("Cue", "start end text")
Word = collections.namedtuple("Word", "time text name")
Fit = collections.namedtuple("Fit", "coverage spoken cosine best late speed anchors counted realigned drift matched buckets beyond reach")


class CannotMeasure(Exception):
	pass


def run(*command):
	"""The bytes that a command prints. Its own last words become the error."""
	try:
		done = subprocess.run([str(c) for c in command], stdin=subprocess.DEVNULL, capture_output=True, check=False)
	except FileNotFoundError:
		raise CannotMeasure(f"{command[0]} is not on PATH") from None
	if done.returncode:
		raise CannotMeasure(f"{command[0]}: {done.stderr.decode(errors='replace').strip()[-500:]}")
	return done.stdout


def probe(video):
	"""(running time in seconds, streams). The time is the picture's: a longer subtitle track stretches the file's."""
	found = json.loads(run("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", video))
	for stream in found["streams"]:
		if stream["codec_type"] == "video" and not stream["disposition"].get("attached_pic"):
			# Matroska keeps each track's own length in a tag, and ffprobe's `duration` is then only the file's.
			if tagged := re.match(r"(\d+):(\d+):([\d.]+)", stream.get("tags", {}).get("DURATION", "")):
				return int(tagged[1]) * 3600 + int(tagged[2]) * 60 + float(tagged[3]), found["streams"]
			if "duration" in stream:
				return float(stream["duration"]), found["streams"]
	if "duration" not in found["format"]:
		raise CannotMeasure(f"{video}: ffprobe gives no duration")
	return float(found["format"]["duration"]), found["streams"]


def language(stream):
	tag = stream.get("tags", {}).get("language", "").lower()
	return "" if tag == "und" else tag


def label(stream):
	title = stream.get("tags", {}).get("title")
	return f"stream {stream['index']} ({stream['codec_type']}, {language(stream) or 'no language tag'}{f', {title}' if title else ''})"


def whole(stream):
	"""Whether a track holds all of the speech, by its flags and its title."""
	flags = stream.get("disposition", {})
	return not (flags.get("forced") or flags.get("comment") or PARTIAL.search(stream.get("tags", {}).get("title", "")))


def text_tracks(streams, langs):
	"""The text tracks to choose the reference from: those in the wanted language, else untagged ones, else any."""
	texts = [s for s in streams if s["codec_type"] == "subtitle" and s.get("codec_name") in TEXT_CODECS and whole(s)]
	return [s for s in texts if language(s) in langs] or [s for s in texts if not language(s)] or texts


def audio_track(streams, langs):
	"""The audio to transcribe, by its language tag and never by default: a file can start with a dub."""
	audio = [s for s in streams if s["codec_type"] == "audio"]
	if not audio:
		raise CannotMeasure("the video has no text track and no audio: give a --reference")
	own = [s for s in audio if language(s) in langs]
	if own or len(audio) == 1:
		return next(filter(whole, own), (own or audio)[0])
	raise CannotMeasure(f"no audio is tagged {' or '.join(langs)}: name one with --stream. There are " + ", ".join(map(label, audio)))


def extract_text(video, tracks, out):
	"""(track, file, cues) of the first track that is not much shorter than the longest: a short one holds only signs."""
	files = [out / f"ref.{t['index']}.srt" for t in tracks]
	outputs = [part for t, f in zip(tracks, files, strict=True) for part in ("-map", f"0:{t['index']}", "-c:s", "srt", f)]
	run("ffmpeg", "-v", "error", "-y", "-i", video, *outputs)
	read = [(t, f, read_cues(f, may_be_empty=True)) for t, f in zip(tracks, files, strict=True)]
	longest = max(len(cues) for _, _, cues in read)
	if not longest:
		raise CannotMeasure("the text tracks are empty: name the audio with --stream")
	return next(r for r in read if len(r[2]) * 2 >= longest)


def extract_audio(video, track, out):
	"""The track as 16 kHz mono WAV, with silence in front when it starts after the picture: else every time shifts."""
	wav = out / f"ref.{track['index']}.wav"
	run("ffmpeg", "-v", "error", "-y", "-i", video, "-map", f"0:{track['index']}", "-af", "aresample=async=1:first_pts=0", "-ac", "1", "-ar", "16000", wav)
	return wav


def decode(data):
	if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
		return data.decode("utf-16", errors="replace")
	try:
		return data.decode("utf-8-sig")
	except UnicodeDecodeError:
		return data.decode("cp1252", errors="replace")


def read_cues(path, may_be_empty=False):
	"""The cues of a subtitle file in time order. ffmpeg turns any format but SRT into SRT first."""
	if not path.is_file():
		raise CannotMeasure(f"no such file: {path}")
	data = path.read_bytes() if path.suffix.lower() == ".srt" else run("ffmpeg", "-v", "error", "-i", path, "-f", "srt", "-")
	text = decode(data).replace("\r\n", "\n").replace("\r", "\n")
	found = list(TIMING.finditer(text))
	cues = []
	for timing, following in itertools.zip_longest(found, found[1:]):
		h1, m1, s1, f1, h2, m2, s2, f2 = timing.groups()
		start = int(h1 or 0) * 3600 + int(m1) * 60 + int(s1) + int(f1.ljust(3, "0")) / 1000
		end = int(h2 or 0) * 3600 + int(m2) * 60 + int(s2) + int(f2.ljust(3, "0")) / 1000
		body = text[timing.end() : following.start() if following else None]
		if following:
			body = re.sub(r"\n\s*\d+\s*\n?$", "\n", body)  # the next cue's number
		if end > start and body.strip():
			cues.append(Cue(start, end, body.strip()))
	if not cues and not may_be_empty:
		raise CannotMeasure(f"{path}: no cues in it")
	return sorted(cues)


def grid(cues, speed=1.0, limit=None):
	"""Cue times as the bits of one integer, a bit for each STEP: overlapping cues merge, and counting is fast."""
	bits = 0
	for cue in cues:
		first, last = round(max(cue.start, 0) * speed / STEP), round(max(cue.end, 0) * speed / STEP)
		bits |= ((1 << max(last - first, 1)) - 1) << first
	return bits if limit is None else bits & ((1 << round(limit / STEP)) - 1)


def coverage(cues, runtime):
	return grid(cues, limit=runtime).bit_count() * STEP / runtime


def alignment(cues, reference, reach):
	"""(cosine as it is, best cosine, seconds late, speed) over every offset within `reach` and every usual speed."""
	fixed = grid(reference)
	grids = {speed: grid(cues, speed) for speed in SPEEDS}
	sizes = {speed: (moving.bit_count() * fixed.bit_count()) ** 0.5 for speed, moving in grids.items()}

	def scored(speed, shift):
		moving = grids[speed]
		return (fixed & (moving << shift if shift >= 0 else moving >> -shift)).bit_count() / sizes[speed]

	steps = round(reach / STEP)
	nearest_first = sorted(range(-steps, steps + 1), key=abs)
	best = {speed: max(((scored(speed, shift), shift) for shift in nearest_first), key=lambda found: found[0]) for speed in SPEEDS}
	speed = max(SPEEDS, key=lambda s: best[s][0] + (s == 1) * 0.02)  # one of six other speeds wins a little by chance
	score, shift = best[speed]
	return scored(1, 0), score, -shift * STEP, speed


def words(cues):
	"""Every spoken word with its time, spread evenly over its cue. `name` marks what a translation keeps: names, numbers."""
	spoken = []
	for cue in cues:
		text = MARKUP.sub(" ", cue.text.replace("’", "'"))
		found = list(WORD.finditer(text))
		for i, word in enumerate(found):
			start_of_sentence = SENTENCE_START.search(text[: word.start()])
			name = word[0].isdigit() or (len(word[0]) > 1 and word[0][0].isupper() and not start_of_sentence)
			spoken.append(Word(cue.start + (cue.end - cue.start) * i / len(found), word[0].casefold(), name))
	return spoken


def runs(spoken):
	"""(time, RUN words in a row) all through a file."""
	return [(spoken[i].time, tuple(w.text for w in spoken[i : i + RUN])) for i in range(len(spoken) - RUN + 1)]


def said_once(found):
	"""{run: time} of the runs that a file holds exactly once, so that a match can only be the same moment."""
	count = collections.Counter(run for _, run in found)
	return {run: time for time, run in found if count[run] == 1}


def share_near(cues, marks_of, there):
	"""(share of the cues whose marks the reference has within NEAR of them, how many cues have a mark)."""
	times = [t for t, _ in there]
	hits = counted = 0
	for cue in cues:
		if marks := marks_of(cue):
			counted += 1
			window = there[bisect.bisect_left(times, cue.start - NEAR) : bisect.bisect_right(times, cue.end + NEAR)]
			hits += not marks.isdisjoint(m for _, m in window)
	return (hits / counted if counted >= FEWEST else None), counted


def content(cues, reference, late, speed, translated):
	"""What the words say: (share near, cues counted, share once realigned, [(time, seconds late)] of the same words)."""
	here, there = words(cues), words(reference)
	realigned = [Cue(c.start * speed - late, c.end * speed - late, c.text) for c in cues]
	if translated:
		shared = {w.text for w in here if w.name} & {w.text for w in there if w.name}
		marks = [(w.time, w.text) for w in there if w.text in shared]
		marks_of = lambda cue: {w.text for w in words([cue])} & shared
		places = collections.defaultdict(list)
		for time, name in marks:
			places[name].append(time)
		pairs = []
		for w in here:
			if w.text in shared:
				nearest = min(places[w.text], key=lambda t: abs(w.time * speed - late - t))
				if abs(w.time * speed - late - nearest) <= NEAR:
					pairs.append((w.time, w.time - nearest))
	else:
		marks = runs(there)
		marks_of = lambda cue: {run for _, run in runs(words([cue]))}
		places = said_once(marks)
		pairs = [(time, time - places[run]) for run, time in said_once(runs(here)).items() if run in places]
	share, counted = share_near(cues, marks_of, marks)
	return share, counted, share_near(realigned, marks_of, marks)[0], pairs


def measure(cues, reference, runtime, reach=120.0, translated=False):
	as_is, best, late, speed = alignment(cues, reference, reach)
	share, counted, realigned, pairs = content(cues, reference, late, speed, translated)
	groups = {int(place): statistics.median(d for _, d in group) for place, group in itertools.groupby(sorted(pairs), key=lambda p: p[0] // BUCKET)}
	buckets = [groups.get(place) for place in range(max(groups, default=-1) + 1)]
	drift = statistics.median(d for _, d in pairs) if len(pairs) >= FEWEST else None
	return Fit(coverage(cues, runtime), coverage(reference, runtime), as_is, best, late, speed, share, counted, realigned, drift, len(pairs), buckets, sum(c.start >= runtime for c in cues), reach)


def tests(fit):
	"""Which of the four hold. A figure that could not be measured does not."""
	return {
		"coverage": fit.coverage >= COVERAGE,
		"cosine": fit.cosine >= COSINE,
		"anchors": fit.anchors is not None and fit.anchors >= ANCHORS,
		"drift": fit.drift is not None and abs(fit.drift) <= DRIFT,
	}


def reading(fit):
	"""The likely story behind a SUB that is not GOOD, or "" when the figures don't tell one."""
	if [name for name, held in tests(fit).items() if not held] == ["coverage"] and fit.spoken - fit.coverage < 0.1:
		return f"a quiet video: the reference covers only {fit.spoken:.0%} itself, so check by hand"
	same_words = fit.realigned is not None and fit.realigned >= ANCHORS
	if fit.speed != 1 and same_words:
		return f"made for another frame rate: times need x{fit.speed:.4f}, then {-fit.late:+.1f} s"
	if abs(fit.late) > DRIFT / 3 and same_words:
		return f"the right words, {abs(fit.late):.1f} s {'late' if fit.late > 0 else 'early'} throughout"
	if fit.drift is not None and abs(fit.drift) > fit.reach:
		return f"the right words, about {abs(fit.drift):.0f} s {'late' if fit.drift > 0 else 'early'}: run again with a larger --max-offset"
	if fit.realigned is not None and fit.realigned < ANCHORS / 2:
		return "the words are not this video's: another video, another cut or another language"
	return ""


def report(name, fit):
	held = tests(fit)

	def line(key, value, detail):
		return f"  {'ok  ' if held[key] else 'FAIL'} {key:<9}{value:<8}{detail}"

	def shown(value, form):
		return "none" if value is None else format(value, form)

	lines = [
		f"{name}: {'GOOD' if all(held.values()) else 'NOT GOOD'}",
		line("coverage", f"{fit.coverage:.0%}", f"needs {COVERAGE:.0%}"),
		line("cosine", f"{fit.cosine:.3f}", f"needs {COSINE}; best {fit.best:.3f} at {fit.late:+.2f} s late, speed x{fit.speed:.4f}"),
		line("anchors", shown(fit.anchors, ".3f"), f"needs {ANCHORS}; {fit.counted} cues counted; {shown(fit.realigned, '.3f')} at the best offset"),
		line("drift", shown(fit.drift, "+.2f"), f"needs {DRIFT} s at most; {fit.matched} anchors; every {BUCKET // 60} min: {' '.join('-' if b is None else f'{b:+.1f}' for b in fit.buckets) or 'none'}"),
	]
	if fit.beyond:
		lines.append(f"  {fit.beyond} cues start after the video ends")
	if not all(held.values()) and (story := reading(fit)):
		lines.append(f"  looks like {story}")
	return "\n".join(lines)


def main():
	parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	parser.add_argument("video", type=Path)
	parser.add_argument("subs", type=Path, nargs="+", metavar="SUB")
	parser.add_argument("--reference", type=Path, help="a subtitle file in sync with the video, such as a transcript of its audio")
	parser.add_argument("--stream", type=int, help="the ffprobe index of the text or audio track to use as the reference")
	parser.add_argument("--lang", default="eng,en", help="SUB's language, as the video's tags may spell it (default: %(default)s)")
	parser.add_argument("--translated", action="store_true", help="the reference is in another language: compare names and numbers only")
	parser.add_argument("--max-offset", type=float, default=120.0, help="seconds to search each way (default: %(default)s)")
	parser.add_argument("--out", type=Path, help="folder for what is extracted (default: a new temporary one)")
	args = parser.parse_args()
	langs = args.lang.lower().split(",")
	translated = args.translated

	if not args.video.is_file():
		raise CannotMeasure(f"no such file: {args.video}")
	subs = {path: read_cues(path) for path in args.subs}
	runtime, streams = probe(args.video)
	if args.reference:
		source, reference = args.reference, read_cues(args.reference)
	else:
		chosen = [s for s in streams if s["index"] == args.stream]
		if args.stream is not None and not (chosen and (chosen[0]["codec_type"] == "audio" or chosen[0].get("codec_name") in TEXT_CODECS)):
			raise CannotMeasure(f"--stream {args.stream} is no text or audio track. There are " + ", ".join(map(label, streams)))
		tracks = chosen if args.stream is not None else text_tracks(streams, langs)
		out = args.out or Path(tempfile.mkdtemp(prefix="subtitle-triage-"))
		out.mkdir(parents=True, exist_ok=True)
		if not tracks or tracks[0]["codec_type"] == "audio":
			track = tracks[0] if tracks else audio_track(streams, langs)
			foreign = bool(language(track)) and language(track) not in langs
			print(f"No text track to compare with. {label(track)} is in {extract_audio(args.video, track, out)}\nTranscribe it, then run this again with --reference TRANSCRIPT{' --translated' if foreign else ''}")
			return 3
		track, source, reference = extract_text(args.video, tracks, out)
		translated = translated or bool(language(track) and language(track) not in langs)
		source = f"{label(track)}, in {source}"
	print(f"reference: {source}\n  {len(reference)} cues, on screen {coverage(reference, runtime):.0%} of {runtime // 60:.0f}:{runtime % 60:02.0f}{'; in another language, so only names and numbers are compared' if translated else ''}")
	fits = {path: measure(cues, reference, runtime, args.max_offset, translated) for path, cues in subs.items()}
	for path, fit in sorted(fits.items(), key=lambda item: (not all(tests(item[1]).values()), -item[1].best)):
		print(report(path, fit))
	return int(not all(all(tests(fit).values()) for fit in fits.values()))


if __name__ == "__main__":
	for stream in (sys.stdout, sys.stderr):
		stream.reconfigure(encoding="utf-8")
	try:
		raise SystemExit(main())
	except CannotMeasure as error:
		print(error, file=sys.stderr)
		raise SystemExit(2) from None
