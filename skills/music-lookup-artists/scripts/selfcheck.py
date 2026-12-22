"""The check bar of mb_release.py: `uv run selfcheck.py [name part]`.

A made-up MusicBrainz on this machine answers the script, in the shape of the real one. No case touches the network.
Exit 0 only when every case passes.
"""

import contextlib
import csv
import http.server
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from pathlib import Path

sys.dont_write_bytecode = True
import mb_release as script

CASES = []
MBID, OTHER = "1a1a1a1a-1111-4111-8111-11111111111a", "2b2b2b2b-2222-4222-8222-22222222222b"
SEEN, ANSWERS, WAITS = [], [], []


def case(fn):
	CASES.append((fn.__name__, fn))
	return fn


def same(got, want):
	assert got == want, f"got {got!r}, want {want!r}"


def at(begin, end="", place="Kingsway Hall", kind="recorded at"):
	dates = {"begin": begin or None, "end": end or None}
	target = {"recorded at": "place", "recorded in": "area", "performance": "work"}.get(kind, "artist")
	return {"type": kind, "target-type": target, target: {"name": place}, **dates}


def release(*discs, mbid=MBID, title="Box", labels=(("Decca", "485 1717"),)):
	"""Each disc is a list of (recording name, relations)."""
	media = [{"position": d, "format": "CD", "tracks": [{"position": t, "title": name, "recording": {"id": name, "title": name, "relations": relations}} for t, (name, relations) in enumerate(disc, 1)]} for d, disc in enumerate(discs, 1)]
	return {"id": mbid, "title": title, "date": "2021-10-29", "label-info": [{"label": {"name": name} if name else None, "catalog-number": number} for name, number in labels], "media": media}


class MusicBrainz(http.server.BaseHTTPRequestHandler):
	def do_GET(self):
		url = urllib.parse.urlsplit(self.path)
		SEEN.append((url.path, dict(urllib.parse.parse_qsl(url.query)), self.headers["User-Agent"]))
		answer = ANSWERS.pop(0)
		status, headers = 200, {}
		if isinstance(answer, tuple):
			status, headers, answer = answer
		cut = headers.pop("cut", 0)
		body = answer.encode() if isinstance(answer, str) else json.dumps(answer).encode()
		self.send_response(status)
		for name, value in {"Content-Length": str(len(body) + cut), **headers}.items():
			self.send_header(name, value)
		self.end_headers()
		self.wfile.write(body)

	def log_message(self, *_):
		pass


def run(*args, answers=()):
	"""Exit code, rows and stderr of one run against these answers, in order."""
	SEEN.clear(), WAITS.clear()
	ANSWERS[:] = answers
	out, err = io.TextIOWrapper(io.BytesIO(), encoding="utf-8"), io.StringIO()
	with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
		try:
			code = script.main([str(a) for a in args])
		except SystemExit as stop:
			code = stop.code
	out.seek(0)
	run.printed = out.read()
	assert not ANSWERS, f"{len(ANSWERS)} answers were never asked for"
	return code, list(csv.DictReader(io.StringIO(run.printed))), err.getvalue()


def dates(row):
	return tuple(row[k] for k in ("recording", "begin", "end", "place", "date_from"))


@case
def one_row_for_each_recording():
	code, rows, said = run(MBID, answers=[release([("a", [at("1954-04-21", "1954-04-22")])], [("b", [at("1955")])])])
	same((code, said), (0, ""))
	same(rows[0], dict(zip(script.COLUMNS, ("Box", MBID, "2021-10-29", "Decca/485 1717", "1", "1", "a", "1954-04-21", "1954-04-22", "Kingsway Hall", "recorded at"), strict=True)))
	same((rows[1]["disc"], *dates(rows[1])), ("2", "b", "1955", "", "Kingsway Hall", "recorded at"))


@case
def every_session_has_its_row():
	_, rows, _ = run(MBID, answers=[release([("a", [at("1955-04-25", "1955-04-25", "Sofiensaal"), at("1955-04-22", "1955-04-23")])])])
	same([dates(r) for r in rows], [("a", "1955-04-22", "1955-04-23", "Kingsway Hall", "recorded at"), ("a", "1955-04-25", "1955-04-25", "Sofiensaal", "recorded at")])


@case
def two_sessions_never_mix():
	_, rows, _ = run(MBID, answers=[release([("a", [at("1955-04-22"), at("1960-01-01", "1960-01-03", "Sofiensaal")])])])
	same([dates(r)[1:4] for r in rows], [("1955-04-22", "", "Kingsway Hall"), ("1960-01-01", "1960-01-03", "Sofiensaal")])


@case
def a_performer_dates_what_the_place_does_not():
	conductor, orchestra = at("1946-10-30", "1946-10-30", kind="conductor"), at("1946-10", kind="performing orchestra")
	_, rows, _ = run(MBID, answers=[release([("a", [at("", place="Musikverein"), orchestra, conductor])])])
	same([dates(r) for r in rows], [("a", "1946-10", "", "Musikverein (undated)", "performing orchestra"), ("a", "1946-10-30", "1946-10-30", "Musikverein (undated)", "conductor")])


@case
def relations_that_agree_are_one_row():
	_, rows, _ = run(MBID, answers=[release([("a", [at("1954", "1954", kind=kind) for kind in ("vocal", "vocal", "conductor", "recorded at", "instrument", "performer", "chorus master", "concertmaster")])])])
	same([dates(r) for r in rows], [("a", "1954", "1954", "Kingsway Hall", "recorded at; vocal; conductor; instrument; performer; chorus master; concertmaster")])


@case
def relations_that_differ_are_rows_of_their_own():
	place, conductor = at("1955"), at("1955-04-22", "1955-04-23", kind="conductor")
	_, rows, _ = run(MBID, answers=[release([("a", [conductor, place])])])
	same([dates(r)[1:] for r in rows], [("1955", "", "Kingsway Hall", "recorded at"), ("1955-04-22", "1955-04-23", "", "conductor")])


@case
def an_undated_place_is_never_lost():
	_, rows, _ = run(MBID, answers=[release([("a", [at("1955"), at("", place="Sofiensaal")]), ("b", [at("", place="Musikverein")])])])
	same([dates(r) for r in rows], [("a", "", "", "Sofiensaal", ""), ("a", "1955", "", "Kingsway Hall", "recorded at"), ("b", "", "", "Musikverein", "")])


@case
def an_area_stands_for_an_unknown_place():
	_, rows, _ = run(MBID, answers=[release([("a", [at("1955", place="Vienna", kind="recorded in")])])])
	same([dates(r)[1:] for r in rows], [("1955", "", "Vienna", "recorded in")])


@case
def the_work_dates_a_recording_only_when_nothing_else_does():
	work = at("1955-04-22", "1955-04-25", kind="performance")
	_, rows, _ = run(MBID, answers=[release([("a", [work, at("", place="Musikverein")]), ("b", [work, at("1955-04-22", kind="conductor")])])])
	same([dates(r) for r in rows], [("a", "1955-04-22", "1955-04-25", "Musikverein (undated)", "performance"), ("b", "1955-04-22", "", "", "conductor")])


@case
def a_producer_dates_nothing():
	_, rows, _ = run(MBID, answers=[release([("a", [at("1984", kind="producer"), at("1984", kind="phonographic copyright")])])])
	same([dates(r) for r in rows], [("a", "", "", "", "")])


@case
def a_recording_used_twice_is_one_row():
	_, rows, _ = run(MBID, answers=[release([("a", [at("1954")]), ("a", [at("1954")])], [("a", [at("1954")])])])
	same([(r["disc"], r["track"]) for r in rows], [("1", "1")])


@case
def a_large_box_is_read_by_its_recordings():
	names = [f"r{n}" for n in range(150)]
	pages = [{"recording-count": 150, "recordings": [{"id": n, "relations": [at("1946-10-30", kind="conductor")]} for n in part]} for part in (names[:100], names[100:])]
	code, rows, _ = run(MBID, answers=[release([(n, []) for n in names]), *pages])
	same((code, len(rows), {r["begin"] for r in rows}), (0, 150, {"1946-10-30"}))
	same([(path, q.get("offset"), q.get("limit"), q.get("release")) for path, q, _ in SEEN[1:]], [("/ws/2/recording", "0", "100", MBID), ("/ws/2/recording", "100", "100", MBID)])


@case
def a_recording_that_is_left_out_is_no_empty_date():
	code, rows, said = run(MBID, answers=[release([("a", []), ("b", [])]), {"recording-count": 2, "recordings": [{"id": "a", "relations": []}]}, {"recording-count": 2, "recordings": []}])
	assert code == 1 and not rows and "left out 1" in said, (code, rows, said)


@case
def a_query_says_how_many_it_left():
	hits = {"count": 57, "releases": [{"id": MBID}, {"id": OTHER}]}
	one, two = release([("a", [at("1954")])]), release([("b", [at("1955")])], mbid=OTHER)
	code, rows, said = run('artist:"Solti" AND release:"Symphonie Nr. 5 für"', answers=[hits, one, two])
	same((code, [r["mbid"] for r in rows]), (0, [MBID, OTHER]))
	assert "first 2 of 57" in said, said
	same((SEEN[0][0], SEEN[0][1]["query"], SEEN[0][1]["limit"]), ("/ws/2/release", 'artist:"Solti" AND release:"Symphonie Nr. 5 für"', "10"))


@case
def a_link_is_an_id():
	for text in (f"https://musicbrainz.org/release/{MBID.upper()}/disc/3", f"http://beta.musicbrainz.org/release/{MBID}?tport=1", f" {MBID} "):
		same(run(text, answers=[release([("a", [at("1954")])])])[0], 0)
		same(SEEN[0][0], f"/ws/2/release/{MBID}")


@case
def the_same_release_is_read_once():
	code, rows, said = run(MBID, f"https://musicbrainz.org/release/{MBID}", answers=[release([("a", [at("1954")])])])
	same((code, len(rows), len(SEEN), said), (0, 1, 1, ""))


@case
def what_is_no_release_says_so_and_the_rest_goes_on():
	missing = (404, {}, {"error": "Not Found"})
	code, rows, said = run(f"https://musicbrainz.org/release-group/{OTHER}", "barcode:1", OTHER, MBID, answers=[{"count": 0, "releases": []}, missing, release([("a", [at("1954")])])])
	same((code, len(rows)), (1, 1))
	for part in ("release-group, not a release", "barcode:1: no release matches", f"{OTHER}: no such release"):
		assert part in said, (part, said)


@case
def a_busy_reply_is_waited_out():
	good = release([("a", [at("1954")])])
	code, rows, _ = run(MBID, OTHER, answers=[(200, {"cut": 50}, good), good, good | {"id": OTHER}])
	same((code, len(rows)), (0, 2))
	code, rows, _ = run(MBID, answers=[(503, {"Retry-After": "7"}, {"error": "busy"}), (429, {}, ""), "<html>not json", good])
	same((code, len(rows), len(SEEN)), (0, 1, 4))
	backoff = [w for w in WAITS if w > script.GAP]
	same(backoff, [7, 4, 8])


@case
def busy_to_the_end_is_no_zero():
	code, rows, said = run("barcode:1", answers=[(503, {}, "")] * script.TRIES)
	assert code == 1 and not rows and "not a zero" in said, (code, rows, said)


@case
def a_refused_request_is_not_repeated():
	code, _, said = run("release:(", answers=[(400, {}, {"error": "bad query"})])
	assert code == 1 and "HTTP 400" in said and "bad query" in said, (code, said)


@case
def requests_are_spaced_and_named():
	script.last = 0.0
	run(MBID, OTHER, answers=[release([("a", [at("1954")])]), release([("b", [at("1954")])], mbid=OTHER)])
	same({agent for *_, agent in SEEN}, {"music-lookup-artists/1.0"})
	assert WAITS[-1] > script.GAP - 0.5, WAITS
	same(set(SEEN[0][1]["inc"].split()), {"recordings", "artist-credits", "labels", "recording-level-rels", "artist-rels", "place-rels", "area-rels", "work-rels"})


@case
def a_query_arrives_as_written():
	run('+artist:"Végh & co" -release:x', answers=[{"count": 0, "releases": []}])
	same(SEEN[0][1]["query"], '+artist:"Végh & co" -release:x')


@case
def a_query_in_pieces_is_refused_before_any_request():
	code, rows, said = run("artist:Solti AND release:Symphony", "no.", "5")
	assert code == 2 and not SEEN and not rows and "'no.'" in said and "quotes" in said, (code, said)


@case
def hidden_and_data_tracks_count():
	box = release([("a", [at("1954")])])
	hidden, data = ({"position": n, "recording": {"id": name, "title": name, "relations": [at("1955")]}} for n, name in ((0, "hidden"), (2, "data")))
	box["media"][0] |= {"pregap": hidden, "data-tracks": [data]}
	_, rows, _ = run(MBID, answers=[box])
	same([(r["recording"], r["track"]) for r in rows], [("hidden", "0"), ("a", "1"), ("data", "2")])


@case
def json_saves_the_release_with_a_large_box_filled_in():
	with tempfile.TemporaryDirectory(prefix="mb é ") as folder:
		file = Path(folder, "release.json")
		code, _, said = run("--json", file, MBID, answers=[release([("ä", [])]), {"recording-count": 1, "recordings": [{"id": "ä", "relations": [at("1954", kind="conductor")]}]}])
		saved = json.loads(file.read_text(encoding="utf-8"))
	same((code, run.printed, saved["media"][0]["tracks"][0]["recording"]["relations"][0]["begin"]), (0, "", "1954"))
	assert "1 discs, 1 tracks" in said, said


@case
def json_takes_one_release():
	for file, args in (("x.json", (MBID, OTHER)), ("x.json", ("barcode:1",)), ("x.json", (f"https://musicbrainz.org/work/{MBID}",)), ("no such folder/x.json", (MBID,))):
		same((run("--json", file, *args)[0], SEEN), (2, []))


@case
def missing_labels_dates_and_tracks_are_empty():
	bare = release([("a", None)], labels=((None, None), ("BIS", None)))
	bare |= {"date": None, "media": [*bare["media"], {"position": 2, "format": "DVD-Video"}]}
	code, rows, _ = run(MBID, answers=[bare, {"recording-count": 1, "recordings": [{"id": "a"}]}])
	same((code, rows[0]["release_date"], rows[0]["label_catno"], dates(rows[0])), (0, "", "/; BIS/", ("a", "", "", "", "")))


@case
def the_help_needs_no_network():
	done = subprocess.run([sys.executable, script.__file__, "--help"], check=False, capture_output=True, encoding="utf-8")
	assert done.returncode == 0 and "--json FILE" in done.stdout, done


def verdict(fn):
	try:
		fn()
		return ""
	except Exception as error:  # noqa: BLE001 - a case fails on any error
		return f"{type(error).__name__}: {str(error)[:1500]}"


if __name__ == "__main__":
	sys.stdout.reconfigure(encoding="utf-8")
	os.environ["no_proxy"] = "127.0.0.1"
	server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), MusicBrainz)
	threading.Thread(target=server.serve_forever, daemon=True).start()
	script.BASE = f"http://127.0.0.1:{server.server_port}/ws/2"
	script.time.sleep = WAITS.append
	chosen = [c for c in CASES if "".join(sys.argv[1:2]) in c[0]]
	failed = [f"{name}: {why}" for name, fn in chosen if (why := verdict(fn))]
	print(*(f"FAIL {line}" for line in failed), f"{len(chosen) - len(failed)} of {len(chosen)} passed", sep="\n")
	raise SystemExit(bool(failed) or not chosen)
