"""Print each different line of one song once, in order: `uv run dedupe_lyrics.py <file>`, or the lyrics on stdin.

A repeat kept costs a glance; a lyric dropped is lost. So lines match only when they are the same words, and stderr names
every line dropped for more than its case and punctuation, and every line kept that may be a label.
"""

import re
import sys
import unicodedata
from pathlib import Path

COUNT = r"(?:[x×х]\s*\d+|\d+\s*[x×х])"  # the third x is Cyrillic
TIMES = r"\d+\s*(?:times|раза?|बार|بار|veces|回|번|次)"
# At the end of a line. Without brackets only x counts: "3 times" and "repeat" end real lyrics.
REPEAT = re.compile(rf"\s*(?:[(\[{{]\s*(?:repeat(?:\s+(?:{COUNT}|{TIMES}|\d+))?|{COUNT}|{TIMES}|\d{{1,2}}|twice|bis)\s*[)\]}}]|[।॥|]+\s*\d+\s*[।॥|]+|(?<!\w){COUNT})[\s.,;]*$", re.I)

PART = r"(?:intro|verse|(?:pre|post)?[- ]?chorus|bridge|hook|refrain|interlude|instrumental|outro|coro|estribillo|mukhda|antara|sthayi|pallavi|anupallavi|charanam|मुखड\u093c?ा|अंतरा|अन्तरा|स्थायी|مکھڑا|انترا|припев|куплет|бридж|サビ|후렴|副歌|主歌)"
NUMBER = r"(?:\d+|[ivx]+\b)"
NAME = rf"(?:repeat\s+(?:the\s+)?{PART}|repeat|{PART})"
SQUARE = re.compile(r"[\[【][^\[\]【】]*[\]】]")
ROUND = re.compile(rf"[({{]\s*(?:repeat\s+(?:the\s+)?{PART}\b.*|{NAME}\s*{NUMBER}?\s*{COUNT}?\s*(?::.*)?)[)}}]", re.I)
BARE = re.compile(rf"{NAME}\s*{NUMBER}?", re.I)
# A bare "Bridge" may be the lyric. A number, a colon, a repeat mark or "repeat" in front settles that it is not.
SETTLED = re.compile(rf"repeat\s+(?:the\s+)?{PART}\s*{NUMBER}?|{PART}\s*{NUMBER}|\d+\s*{PART}", re.I)
DOUBTFUL = re.compile(rf"\W*{PART}\b", re.I)

# Marks that ordinary spelling leaves out: Arabic-script vowels and hamza above or below a letter, and the Devanagari nukta.
# Madda (U+0653) is no such mark: it makes another letter.
OPTIONAL = re.compile("[\u0610-\u061a\u064b-\u0652\u0654-\u065f\u0670\u06d6-\u06ed\u093c]")
DIAERESIS = "\u0308"  # optional on the Cyrillic е alone
IGNORED = "\u0640\ufe0e\ufe0f"  # tatweel, and the two selectors that style an emoji
# One letter under several code points, by keyboard: yeh, kaf, heh and teh marbuta.
LETTERS = str.maketrans("\u064a\u0649\u0643\u0647\u0629\u06c3", "\u06cc\u06cc\u06a9\u06c1\u06c1\u06c1")


def split_marks(line):
	"""The letters of an NFKC line, and the optional marks on each."""
	letters, marks = [], []
	for c in unicodedata.normalize("NFD", line.casefold()):
		kind = unicodedata.category(c)
		if letters and (OPTIONAL.match(c) or (c == DIAERESIS and letters[-1] == "е")):
			marks[-1] |= {c}
		elif kind[0] in "PSZ" or c.isspace():
			if letters and letters[-1] != " ":
				letters.append(" ")
				marks.append(frozenset())
		elif kind not in ("Cf", "Cc") and c not in IGNORED:
			letters.append(c)
			marks.append(frozenset())
	if letters and letters[-1] == " ":
		letters.pop()
		marks.pop()
	return "".join(letters), tuple(marks)


def same_spelling(a, b):
	"""A mark one line leaves out is a looser spelling; two different marks on a letter are two words."""
	return all(x <= y or y <= x for x, y in zip(a, b, strict=True))


def without_repeat(line):
	while (shorter := REPEAT.sub("", line).rstrip()) != line:
		line = shorter
	return line


def is_label(line):
	core, before = line, None
	while core != before:
		before, core = core, without_repeat(core).rstrip(": ")
	marked = core != line
	return bool(SQUARE.fullmatch(core) or ROUND.fullmatch(core) or SETTLED.fullmatch(core) or (marked and (not core or BARE.fullmatch(core))))


def dedupe(text):
	"""The lines kept, the number of repeats dropped, and the notes for stderr."""
	groups, kept, repeats, notes = {}, [], 0, []
	for raw in text.splitlines():
		if not (line := raw.strip()):
			continue
		plain = unicodedata.normalize("NFKC", line).strip()
		if is_label(plain):
			notes.append(f"dropped as a label: {line}")
			continue
		letters, marks = split_marks(without_repeat(plain))
		if not letters:
			notes.append(f"dropped, no words: {line}")
			continue
		written = split_marks(plain)
		alike = groups.setdefault(letters.translate(LETTERS), [])
		for first, spellings, seen in alike:
			if all(same_spelling(marks, s) for s in spellings):
				repeats += 1
				spellings.add(marks)
				if written not in seen:
					seen.add(written)
					notes.append(f"dropped as a repeat: {line} = {first}")
				break
		else:
			alike.append((line, {marks}, {written}))
			kept.append(line)
			if DOUBTFUL.match(plain):
				notes.append(f"kept, maybe a label: {line}")
	return kept, repeats, notes


def main():
	for stream in (sys.stdout, sys.stderr):
		stream.reconfigure(encoding="utf-8")
	sys.stdin.reconfigure(encoding="utf-8-sig")
	text = Path(sys.argv[1]).read_text(encoding="utf-8-sig") if len(sys.argv) > 1 else sys.stdin.read()
	kept, repeats, notes = dedupe(text)
	print(*kept, sep="\n")
	print(f"kept {len(kept)}, dropped {repeats} repeats", *notes, sep="\n", file=sys.stderr)


if __name__ == "__main__":
	main()
