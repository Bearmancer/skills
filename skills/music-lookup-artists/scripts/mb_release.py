"""When and where the recordings of a MusicBrainz release were made: CSV, one row per session. No install, no key.

uv run mb_release.py RELEASE [RELEASE ...]     RELEASE is an id, a musicbrainz.org/release/ link or a Lucene release query
uv run mb_release.py --json FILE RELEASE       save one release (id or link) as MusicBrainz sends it, credits included

A query reads its first 10 releases, and stderr says how many match. A recording has a row for every span of dates that its
place, its area or its performers carry, and `date_from` names them; two that disagree are two rows. The date of the performed
work counts when nothing else has one. A row without dates: none of these has any; a producer's or engineer's is not read.
A place marked "(undated)" has no date of its own in MusicBrainz, so that it belongs to this session is a guess.

Exit 0: every argument was read. 1: one had no release, or MusicBrainz gave no answer; stderr says which. 2: wrong usage.
"""

import argparse
import csv
import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://musicbrainz.org/ws/2"
AGENT = "music-lookup-artists/1.0"
GAP = 1.1  # MusicBrainz allows one request a second
TRIES = 6
HITS = 10
PAGE = 100
RELATIONS = "artist-rels place-rels area-rels work-rels"
ID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
PLACES = {"recorded at": "place", "recorded in": "area"}
PERFORMERS = ("conductor", "performing orchestra", "instrument", "vocal", "performer", "chorus master", "concertmaster")
WORK = "performance"
COLUMNS = ("release", "mbid", "release_date", "label_catno", "disc", "track", "recording", "begin", "end", "place", "date_from")
last = 0.0


class Stop(Exception):
	pass


def get(path, **query):
	"""One request at a time, at least GAP apart. A busy reply is waited out, never read as an answer."""
	global last
	url = f"{BASE}/{path}?{urllib.parse.urlencode({**query, 'fmt': 'json'})}"
	for attempt in range(1, TRIES + 1):
		time.sleep(max(0.0, last + GAP - time.monotonic()))
		wait = 2**attempt
		try:
			with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=60) as reply:
				return json.load(reply)
		except urllib.error.HTTPError as error:
			if error.code == 404:
				raise Stop("no such release") from None
			if error.code != 429 and error.code < 500:
				raise Stop(f"MusicBrainz refused the request: HTTP {error.code} {error.read(300).decode('utf-8', 'replace').strip()}") from None
			why, after = f"HTTP {error.code}", error.headers.get("Retry-After") or ""
			wait = max(wait, int(after)) if after.isdigit() else wait
		except (OSError, http.client.HTTPException, ValueError) as error:  # no connection, a cut reply, a page that is no JSON
			why = str(error) or type(error).__name__
		finally:
			last = time.monotonic()
		if attempt < TRIES:
			time.sleep(min(wait, 60))
	raise Stop(f"no answer after {TRIES} tries ({why}): this is not a zero, try again later")


def release_id(text):
	if re.fullmatch(ID, text.strip(), re.IGNORECASE):
		return text.strip().lower()
	if link := re.search(rf"musicbrainz\.org/([a-z-]+)/({ID})", text, re.IGNORECASE):
		if link[1].lower() != "release":
			raise Stop(f"this is a {link[1]}, not a release")
		return link[2].lower()
	return None


def tracks(release):
	"""Every track with its disc, a hidden first track and data tracks included."""
	return [(medium.get("position"), track) for medium in release.get("media") or [] for track in [*filter(None, [medium.get("pregap")]), *(medium.get("tracks") or []), *(medium.get("data-tracks") or [])]]


def fetch(mbid):
	release = get(f"release/{mbid}", inc=f"recordings artist-credits labels recording-level-rels {RELATIONS}")
	recordings = [track["recording"] for _, track in tracks(release)]
	if any(recording.get("relations") for recording in recordings):
		return release
	# A large box comes without its recordings' relations: page through the recordings for them.
	found, offset, total = {}, 0, 1 if recordings else 0
	while offset < total:
		page = get("recording", release=mbid, inc=RELATIONS, limit=PAGE, offset=offset)
		total = page["recording-count"]
		if not page["recordings"]:
			break
		offset += len(page["recordings"])
		found |= {recording["id"]: recording.get("relations") or [] for recording in page["recordings"]}
	if missing := {recording["id"] for recording in recordings} - found.keys():
		raise Stop(f"MusicBrainz left out {len(missing)} of its recordings, so their dates are unknown")
	for recording in recordings:
		recording["relations"] = found[recording["id"]]
	return release


def sessions(recording):
	"""(begin, end, place, date_from) of each span of dates, in order. An undated place joins, marked, the spans that name none."""
	spans, undated = {}, []
	relations = recording.get("relations") or []
	for relation in sorted(relations, key=lambda r: r["type"] not in PLACES):
		kind = relation["type"]
		place = (relation.get(PLACES.get(kind)) or {}).get("name")
		if relation.get("begin") or relation.get("end"):
			if place or kind in PERFORMERS:
				places, sources = spans.setdefault((relation.get("begin") or "", relation.get("end") or ""), ([], []))
				places += [place] if place else []
				sources.append(kind)
		elif place:
			undated.append(place)
	if not spans:
		spans = {(r.get("begin") or "", r.get("end") or ""): ([], [WORK]) for r in relations if r["type"] == WORK and (r.get("begin") or r.get("end"))}
	bare = [places for places, _ in spans.values() if not places]
	for places in bare:
		places += [f"{place} (undated)" for place in undated]
	if undated and not bare:
		spans["", ""] = (undated, [])
	return [(*span, *("; ".join(dict.fromkeys(names)) for names in found)) for span, found in sorted(spans.items() or [(("", ""), ([], []))])]


def rows(release):
	labels = "; ".join(dict.fromkeys(f"{(info.get('label') or {}).get('name', '')}/{info.get('catalog-number') or ''}" for info in release.get("label-info") or []))
	seen = set()
	for disc, track in tracks(release):
		recording = track["recording"]
		if recording["id"] in seen:
			continue
		seen.add(recording["id"])
		for begin, end, place, source in sessions(recording):
			yield release["title"], release["id"], release.get("date") or "", labels, disc, track.get("position"), recording["title"], begin, end, place, source


def ids(text):
	if mbid := release_id(text):
		return [mbid]
	reply = get("release", query=text, limit=HITS)
	hits = [hit["id"] for hit in reply["releases"]]
	if not hits:
		raise Stop("no release matches this query")
	if reply["count"] > len(hits):
		print(f"{text}: read the first {len(hits)} of {reply['count']} matching releases; narrow the query for the rest", file=sys.stderr)
	return hits


def main(argv=None):
	parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	parser.add_argument("--json", metavar="FILE", type=Path)
	parser.add_argument("release", nargs="+")
	args = parser.parse_args(argv)
	try:
		if args.json and (len(args.release) != 1 or not release_id(args.release[0])):
			parser.error("--json takes one release id or link")
	except Stop as error:
		parser.error(f"--json: {error}")
	for text in args.release:
		if ":" not in text and not release_id(text):
			parser.error(f"{text!r} is no id, link or query. A query names a field, such as barcode: or release:. Did the shell take its quotes out?")
	if args.json and not args.json.parent.is_dir():
		parser.error(f"--json: no folder {args.json.parent}")

	sys.stdout.reconfigure(encoding="utf-8")
	out = csv.writer(sys.stdout, lineterminator="\n")
	if not args.json:
		out.writerow(COLUMNS)
	failed, done = False, set()
	for text in args.release:
		try:
			found = ids(text)
		except Stop as error:
			failed = True
			print(f"{text}: {error}", file=sys.stderr)
			continue
		for mbid in found:
			if mbid in done:
				continue
			done.add(mbid)
			try:
				release = fetch(mbid)
			except Stop as error:
				failed = True
				print(f"{mbid}: {error}", file=sys.stderr)
				continue
			if args.json:
				args.json.write_text(json.dumps(release, ensure_ascii=False, indent="\t"), encoding="utf-8")
				print(f"{args.json}: {release['title']}, {len(release.get('media') or [])} discs, {len(tracks(release))} tracks", file=sys.stderr)
			else:
				out.writerows(rows(release))
	return int(failed)


if __name__ == "__main__":
	raise SystemExit(main())
