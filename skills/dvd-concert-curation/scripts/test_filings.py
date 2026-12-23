"""Check filings.py flags non-music filed in the library, the same programme filed in both
libraries, folders holding media with no tags.json, tags.json titles filed under another name
and titles whose file is gone, while skipping source-shaped names; and its exit codes.

Runs with: uv run test_filings.py
"""

import json
import tempfile
from pathlib import Path

from filings import SOURCE_RX, audit, main, nonmusic, titles_of, toks
from testkit import expect, finish

SIGS = {"symphony.mkv": (2700.0, ("audio:pcm_s16le", "video:mpeg2video")), "talk.mkv": (1354.0, ("audio:pcm_s16le", "video:mpeg2video")), "plain.mkv": (900.0, ("audio:aac", "video:h264")), "mirror.mkv": (1354.0, ("audio:pcm_s16le", "video:mpeg2video"))}
probe = lambda p: SIGS.get(p.name.lower())
readable = lambda p: (float(sum(map(ord, p.name))), ("video:mpeg2video",))


def tags(root, folder, body):
	d = Path(root) / folder
	d.mkdir(parents=True)
	(d / "tags.json").write_text(json.dumps(body), encoding="utf-8")
	return d


with tempfile.TemporaryDirectory() as tmp:
	lib, spo = Path(tmp) / "Concerts", Path(tmp) / "Spoken Word"
	lib.mkdir(), spo.mkdir()

	f = tags(lib, "Classical/1955 Disc", {"disc": "1955 Disc", "titles": [{"title_file": "symphony.mkv", "chapters": [{"kind": "music", "seconds": 2700}]}, {"title_file": "talk.mkv", "chapters": [{"kind": "talk", "seconds": 1354}]}]})
	(f / "symphony.mkv").touch(), (f / "talk.mkv").touch()
	(spo / "Daniel Barenboim").mkdir()
	(spo / "Daniel Barenboim" / "mirror.mkv").touch()

	tags(lib, "Classical/Bare", {"disc": "Bare", "titles": [{"title_file": "gone.mkv", "chapters": [{"kind": "music", "seconds": 100}]}, {"title_file": "title 03.mkv", "chapters": [{"kind": "trailer", "seconds": 40}]}, {"title_file": "A1_t00.mkv", "chapters": [{"kind": "music", "seconds": 60}]}]})
	tags(lib, "Classical/Whole Disc", {"disc": "Work Disc (X, 1966)", "titles": [{"title_file": "Work Disc (X, 1966).mkv", "chapters": [{"kind": "music", "seconds": 3000}]}]})
	j = tags(
		lib, "Classical/Jarvi", {"disc": "Jarvi", "titles": [{"title_file": "Paavo interview 1 - Paavo Järvi (2010-2012).mkv", "chapters": [{"kind": "talk", "seconds": 750}]}, {"title_file": "Paavo's Mahler - Introduction to Symphony No. 5 - Paavo Järvi (2011).mkv", "chapters": [{"kind": "talk", "seconds": 700}]}]}
	)
	(j / "placeholder.mkv").touch()
	(spo / "Paavo Järvi").mkdir()
	(spo / "Paavo Järvi" / "Paavo interview 1 (2010-2012).mkv").touch()
	(spo / "Paavo Järvi" / "Mahler's Symphony No. 5 in D major - Paavo Järvi (2011).mkv").touch()
	(spo / "Paavo Järvi" / "Paavo's Mahler - Introduction to Symphony No. 5 (2011).mkv").touch()
	(lib / "Classical/Unrecorded").mkdir(parents=True)
	(lib / "Classical/Unrecorded" / "plain.mkv").touch()

	tags(
		lib,
		"Classical/Flagged",
		{"disc": "Flagged", "titles": [{"title_file": "Svetlanov commentary - Evgeny Svetlanov (1985).mkv", "chapters": [{"kind": "talk", "seconds": 2300}]}], "flags": ["stringFlag", {"key": "nonMusicRelocated", "chapters": [5], "detail": "moved to Extras/Evgeny Svetlanov/Svetlanov commentary (1985).mkv"}]},
	)
	(spo / "Extras" / "Evgeny Svetlanov").mkdir(parents=True)
	(spo / "Extras" / "Evgeny Svetlanov" / "Svetlanov commentary (1985).mkv").touch()
	tags(lib, "Classical/Substring", {"disc": "Substring", "titles": [{"title_file": "Pablo Talk - Cello (1990).mkv", "chapters": [{"kind": "talk", "seconds": 500}]}], "flags": [{"key": "nonMusicRelocated", "chapters": [1], "detail": "moved to Extras/Pablo/Big Pablo Talk (1990).mkv"}]})
	(spo / "Extras" / "Pablo").mkdir(parents=True)
	(spo / "Extras" / "Pablo" / "Pablo Talk (1990).mkv").touch()
	filed, dupes, unrecorded, renamed, missing, stale, unread = audit(lib, spo, probe=probe)
	expect("a file that can't be read is a finding", "placeholder.mkv" in {p.name for p in unread} and not {p.name.lower() for p in unread} & SIGS.keys())
	expect("talk filed", [p.name for p, _ in filed] == ["talk.mkv"])
	expect("music not filed", all(p.name != "symphony.mkv" for p, _ in filed))
	expect("cross-root dupe", [(a.name, b.name) for a, b in dupes] == [("talk.mkv", "mirror.mkv")])
	expect("unrecorded folder", [p.name for p in unrecorded] == ["plain.mkv"])
	expect(
		"renamed elsewhere",
		{(Path(n).name, Path(h.rsplit(" [", 1)[0]).name) for _, n, h in renamed}
		== {("Paavo interview 1 - Paavo Järvi (2010-2012).mkv", "Paavo interview 1 (2010-2012).mkv"), ("Paavo's Mahler - Introduction to Symphony No. 5 - Paavo Järvi (2011).mkv", "Paavo's Mahler - Introduction to Symphony No. 5 (2011).mkv"), ("Pablo Talk - Cello (1990).mkv", "Pablo Talk (1990).mkv")},
	)
	expect("short name not skipped by longer detail", any(n == "Pablo Talk - Cello (1990).mkv" for _, n, _ in renamed))
	expect("gone is missing", {n for _, n, _ in missing} == {"gone.mkv"})
	reported = {n for _, n, _ in missing} | {n for _, n, _ in renamed}
	expect("source names skipped", not {"title 03.mkv", "A1_t00.mkv"} & reported)
	expect("whole-disc source skipped", not any("Work Disc" in n for n in reported))
	expect("exit 1 on findings", main([str(lib), str(spo)]) != 0)

expect("source rx", all(SOURCE_RX.match(n) for n in ("title 03.mkv", "A1_t00.mkv", "VTS_01_2.mkv", "MAHLER5_t01.mkv")))
expect("source rx keeps works", not SOURCE_RX.match("Bernard Haitink, Een Dirigentenleven - Bernard Haitink (1992).mkv"))
expect("list shape", titles_of([{"title": "title 01.mkv", "kind": "music"}]) == [{"title_file": "title 01.mkv", "chapters": [{"title": "title 01.mkv", "kind": "music"}]}])
expect("majority talk", nonmusic({"chapters": [{"kind": "music", "seconds": 10}, {"kind": "talk", "seconds": 900}]}))
expect("folded intro stays music", not nonmusic({"chapters": [{"kind": "music", "seconds": 2000}, {"kind": "intro", "seconds": 90}, {"kind": "applause", "seconds": 180}]}))
expect("programme fallback", nonmusic({"chapters": [], "programme": "Documentary Confidence and Humility, 45:36"}))
expect("tokens ignore key and nickname", toks("Mahler's Symphony No. 1 in D major - X (1977)") == toks("Mahler's Symphony No. 1 - X (1977)"))
expect("tokens keep accents", toks("Järvi's No. 1 (2010)") == {"järvi", "no", "2010"})

with tempfile.TemporaryDirectory() as tmp:
	lib, spo = Path(tmp) / "Concerts", Path(tmp) / "Spoken Word"
	spo.mkdir(parents=True)
	k = tags(
		lib,
		"Classical/Keyed",
		{
			"disc": "Keyed",
			"titles": [
				{"title_file": "Mahler's Symphony No. 1 in D major - Tennstedt (1977).mkv", "chapters": [{"kind": "music", "seconds": 3000}]},
				{"title_file": "Dvorak's Symphony No. 9 in E minor “From the New World” - Kubelik (1972).mkv", "chapters": [{"kind": "music", "seconds": 2400}]},
				{"title_file": "Bruckner's Symphony No. 9 in D minor - Tennstedt (1977).mkv", "chapters": [{"kind": "music", "seconds": 3000}]},
			],
		},
	)
	(k / "Mahler's Symphony No. 1 - Tennstedt (1977).mkv").touch()
	(k / "Dvorak's Symphony No. 9 - Kubelik (1972).mkv").touch()
	*_, renamed, missing, _, _ = audit(lib, spo, probe=probe)
	reported = [n for _, n, _ in renamed + missing]
	expect("keyed title_file matches its key-less file", not any("Mahler's Symphony No. 1" in n for n in reported))
	expect("quoted nickname title_file matches its plain file", not any("Dvorak" in n for n in reported))
	expect("another work with a key is still reported", reported == ["Bruckner's Symphony No. 9 in D minor - Tennstedt (1977).mkv"])

with tempfile.TemporaryDirectory() as tmp:
	lib, spo = Path(tmp) / "Concerts", Path(tmp) / "Spoken Word"
	spo.mkdir(parents=True)
	body = {
		"disc": "Lost",
		"titles": [
			{"title_file": "Rossini's Title Card - Solti (1978).mkv", "chapters": [{"kind": "credits", "seconds": 20}]},
			{"title_file": "Orff's Carmina Burana - Ozawa (1989).mkv", "chapters": [{"kind": "music", "seconds": 3600}]},
			{"title_file": "Brahms's Symphony No. 2 - Ozawa (1989).mkv", "chapters": [{"kind": "music", "seconds": 2600}]},
			{"title_file": "Haydn's Symphony No. 94 - Ozawa (1989).mkv", "chapters": [{"kind": "music", "seconds": 1400}]},
		],
		"flags": [
			"stringFlag",
			{"key": "lossAccepted", "chapters": [1], "detail": "Rossini's Title Card - Solti (1978).mkv; owner"},
			{"key": "lossAccepted", "chapters": [], "detail": "Orff's Carmina Burana - Ozawa (1989).mkv; owner"},
			{"key": "lossAccepted", "chapters": [], "detail": "Brahms's Symphony No. 2 - Ozawa (1989).mkv; owner"},
		],
	}
	d = tags(lib, "Classical/Lost", body)
	(d / "Brahms's Symphony No. 2 - Ozawa (1989).mkv").touch()
	*_, renamed, missing, stale, _ = audit(lib, spo, probe=probe)
	gone = {n for _, n, _ in missing + renamed}
	expect("accepted loss not reported missing", not {"Rossini's Title Card - Solti (1978).mkv", "Orff's Carmina Burana - Ozawa (1989).mkv"} & gone)
	expect("unflagged missing title still reported", gone == {"Haydn's Symphony No. 94 - Ozawa (1989).mkv"})
	expect("flag on a file that exists is stale", [n for _, n in stale] == ["Brahms's Symphony No. 2 - Ozawa (1989).mkv"])
	expect("stale flag fails the run", main([str(lib), str(spo)]) == 1)
	(d / "Haydn's Symphony No. 100 - Ozawa (1989).mkv").touch()
	*_, renamed, missing, _, _ = audit(lib, spo, probe=probe)
	expect("a new name of the same words is a renamed title", [n for _, n, _ in renamed] == ["Haydn's Symphony No. 94 - Ozawa (1989).mkv"], renamed)
	tags(lib, "Classical/Other", {"disc": "O", "titles": [{"title_file": "Haydn's Symphony No. 100 - Ozawa (1989).mkv", "chapters": [{"kind": "music", "seconds": 1400}]}]})
	*_, renamed, missing, _, _ = audit(lib, spo, probe=probe)
	expect("a file that is another title by its own name isn't the lost one", not renamed and [n for _, n, _ in missing] == ["Haydn's Symphony No. 94 - Ozawa (1989).mkv"], (renamed, missing))
	(lib / "Classical" / "Other" / "tags.json").unlink()
	(d / "Haydn's Symphony No. 100 - Ozawa (1989).mkv").unlink()
	(d / "Haydn's Symphony No. 94 - Ozawa (1989).mkv").touch()
	(d / "Brahms's Symphony No. 2 - Ozawa (1989).mkv").unlink()
	expect("only accepted losses left exits 0", main([str(lib), str(spo)], readable) == 0)

with tempfile.TemporaryDirectory() as tmp:
	expect("exit 2 on missing root", main([str(Path(tmp) / "nope"), str(Path(tmp) / "also")]) == 2)
	clean_lib, clean_spo = Path(tmp) / "L", Path(tmp) / "S"
	d = tags(clean_lib, "Classical/Work", {"disc": "Work", "titles": [{"title_file": "symphony.mkv", "chapters": [{"kind": "music", "seconds": 2700}]}]})
	(d / "symphony.mkv").touch()
	(clean_spo / "x").mkdir(parents=True)
	expect("clean tree exits 0", main([str(clean_lib), str(clean_spo)], readable) == 0)
	expect("one root alone exits 2", main([str(clean_lib)]) == 2)

finish()
