"""What a file name may be and how a work gets one. The rules in words: ../references/naming.md."""

import re
import unicodedata
from pathlib import Path

MAX_PATH = 240
ILLEGAL_RX = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}
SUFFIXES = {"i", "ii", "iii", "iv", "jr", "jr.", "sr", "sr."}
OPUS_RX = re.compile(r"\s*,?\s*\b(?:Op\.|K\.|KV|D\.|BWV|Hob\.|WoO|TrV|AV|Anh\.|WAB)\s*\d+(?:\s*(?:No\.|Nr\.)\s*\d+)?")
KEY_RX = re.compile(r" in [A-G](?:-flat|-sharp|♭|♯)? (?:major|minor)\b")
QUOTED_RX = re.compile(r" (?:'[^']+'|\"[^\"]+\"|“[^”]+”|‘[^’]+’)(?![^\W\d_])")
NICKNAMES = ("Pastoral",)
NICKNAME_RX = re.compile(r" \((?:" + "|".join(map(re.escape, NICKNAMES)) + r")\)")


def plain(title):
	"""The title without its key, its quoted nickname and the listed nicknames."""
	return None if title is None else NICKNAME_RX.sub("", QUOTED_RX.sub("", KEY_RX.sub("", title)))


def clean(value):
	return str(value or "").strip()


def norm(text):
	text = unicodedata.normalize("NFKD", text or "")
	text = "".join(c for c in text if not unicodedata.combining(c)).lower()
	return re.sub(r"[^a-z0-9]+", " ", text).strip()


def bare(name):
	"""Whether a name is a file name alone. Windows drops a dot or space at the end, so such a name can mean another file."""
	return isinstance(name, str) and bool(name) and not ILLEGAL_RX.search(name) and name == name.strip(" ").rstrip(".") and name not in (".", "..")


def possessive(chapter):
	display = clean(chapter.get("composer_display"))
	if not display:
		return clean(chapter.get("composer")).split(",")[0].strip() + "'s"
	words = display.replace(",", " ").split()
	while len(words) > 1 and words[-1].lower() in SUFFIXES:
		words.pop()
	return words[-1] + "'s"


def join_performers(names):
	return " and ".join(names) if len(names) == 2 else ", ".join(names)


def sanitize(name):
	out, open_quote = [], True
	for ch in name:
		if ch == '"':
			out.append("“" if open_quote else "”")
			open_quote = not open_quote
		else:
			out.append("꞉" if ch == ":" else ch)
	return "".join(out)


def fit(name, dirs, orchestra):
	"""Shorten the name until its path fits in every folder. Returns the name and the steps that it took."""

	def fits(n):
		return all(len(str(d / n)) <= MAX_PATH for d in dirs)

	if fits(name):
		return name, []
	steps = []
	m = re.match(r"^(.*)( \(\d{4}\)\.mkv)$", name)
	core, tail = (m.group(1), m.group(2)) if m else (name[:-4], ".mkv")
	head, _, credits = core.partition(" - ")
	pm = re.match(r"^(\S+'s)\s+(.*)$", head)
	prefix, work = (pm.group(1) + " ", pm.group(2)) if pm else ("", head)

	def build():
		return " - ".join(x for x in (prefix + work, credits) if x) + tail

	shorter = OPUS_RX.sub("", work)
	if shorter != work:
		steps.append(f"opus dropped: '{work}' -> '{shorter}'")
		work = shorter
	if fits(build()):
		return build(), steps
	fewer = credits
	if orchestra and orchestra in credits:
		for pat in (f" and {orchestra}", f"{orchestra} and ", f", {orchestra}", f"{orchestra}, ", orchestra):
			fewer = fewer.replace(pat, "")
	elif ", " in credits:
		fewer = credits.rsplit(", ", 1)[0]
	elif " and " in credits:
		fewer = credits.rsplit(" and ", 1)[0]
	if fewer != credits:
		steps.append(f"orchestra dropped: '{credits}' -> '{fewer.strip(' ,')}'")
		credits = fewer.strip(" ,")
	if fits(build()):
		return build(), steps
	budget = MAX_PATH - max(len(str(d / (prefix + " - " + credits + tail))) for d in dirs) - 3
	if budget < 1:
		raise SystemExit(f"cannot fit {MAX_PATH} characters: {name}")
	cut = work[:budget]
	cut = cut[: cut.rfind(" ")] if " " in cut else cut
	steps.append(f"work shortened: '{work}' -> '{cut}'")
	work = cut
	if not fits(build()):
		raise SystemExit(f"still over {MAX_PATH} characters: {build()}")
	return build(), steps


def violations(name, chapter_names, dirs):
	"""Why a file can't have this name, or its chapters theirs."""
	bad, stem = [], name.removesuffix(".mkv")
	if not name.endswith(".mkv") or not stem:
		bad.append("name doesn't end in .mkv")
	if ILLEGAL_RX.search(name):
		bad.append("illegal character")
	if stem.endswith((".", " ")) or stem.startswith(" "):
		bad.append("dot or space at an end")
	if stem.split(".")[0].upper() in RESERVED:
		bad.append("reserved device name")
	if plain(stem) != stem:
		bad.append(f"carries a key or nickname; expected '{plain(stem)}'")
	bad += [f"path over {MAX_PATH} characters in {d}" for d in dirs if len(str(Path(d) / name)) > MAX_PATH]
	if any(not clean(n) or re.search(r"[\x00-\x1f]", n) for n in chapter_names):
		bad.append("empty chapter name, or one with a control character")
	return bad
