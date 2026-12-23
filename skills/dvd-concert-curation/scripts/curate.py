"""Merge the movement files of a disc into one checked MKV per work, publish the works, then delete the movement files.

uv run curate.py plan  <folder> --out plan.json --work-in <staging folder> [--publish-to <library folder>] [--spoken-to <folder>] [--research overrides.json] [--songs]
uv run curate.py merge plan.json --approved-by "<who said yes>" [--delete-sources] [--accept-faults "<what is wrong with the movement files; who accepted it>"]

plan joins each file to its chapter in the folder's tags.json and writes the plan; it changes nothing else. merge makes the
works in --work-in and compares each with its movement files packet by packet. A work that is already there is checked
again, never overwritten. When the plan names a library folder, the works and tags.json are published there, and talks go
to --spoken-to. Only with --delete-sources, and only after all that, merge deletes the movement files of the plan and what
it published from here. It never deletes a whole-title rip or a trailer. A run that was stopped goes on where it stopped.
The run log is <plan>-runlog.jsonl beside the plan, one JSON object a line. Exit 0 = clean, 1 = a check failed or a stop.
"""

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import mkv as M
import names as N
import proof as P

PART = "~unfinished.mkv"
MOVEMENT_RX = re.compile(r"^(?:T(\d{2})-(\d{2})|(\d{2})) - ")
TITLE_RX = re.compile(r"^title (\d+)\.mkv$", re.I)
AFTER_THE_MUSIC = {"applause", "encore"}
ON_ITS_OWN = {"talk", "interview", "documentary", "rehearsal"}
DROPPED = {"trailer"}


def load_titles(folder, research):
	"""The titles of tags.json, each chapter with a kind, and with the corrections of the research file on top."""
	overrides = P.parse(Path(research).read_bytes()) if research else {}
	titles = json.loads((folder / "tags.json").read_text(encoding="utf-8-sig")).get("titles", [])
	if strange := set(overrides) - {f"{t['title_file']}|{c['chapter']}" for t in titles for c in t.get("chapters", [])}:
		raise SystemExit(f"{research} corrects chapters that tags.json doesn't have: {', '.join(sorted(strange))}")
	for t in titles:
		number = TITLE_RX.match(t["title_file"])
		t["number"] = int(number[1]) if number else None
		t["chapters"] = [{**c, **overrides.get(f"{t['title_file']}|{c['chapter']}", {})} for c in t.get("chapters", [])]
		for c in t["chapters"]:
			c["chapter"], c["kind"] = int(c["chapter"]), N.clean(c.get("kind")).lower() or "music"
	return titles


def join(name, titles):
	"""The (title, chapter) that a file holds, or why it can't be told. None and no reason: it is no movement file."""
	if m := MOVEMENT_RX.match(name):
		number, chapter = (int(m[1]), int(m[2])) if m[1] else (None, int(m[3]))
		hits = [(t, c) for t in titles if number is None or t["number"] == number for c in t["chapters"] if c["chapter"] == chapter]
		return (hits[0], None) if len(hits) == 1 else (None, f"{len(hits)} chapters of tags.json fit its name")
	hits = [(t, t["chapters"][0]) for t in titles if t["title_file"].casefold() == name.casefold() and len(t["chapters"]) == 1]
	return (hits[0], None) if len(hits) == 1 else (None, None)


def sequences(titles):
	"""The film in stretches. A title with several chapters is one; titles of one chapter each that follow each other are one together."""
	run = []
	for t in titles:
		if len(t["chapters"]) == 1:
			run.append((t, t["chapters"][0]))
			continue
		if run:
			yield run
		run = []
		yield [(t, c) for c in t["chapters"]]
	if run:
		yield run


def group(items):
	"""Give each chapter of a stretch its work: the index of the work's first chapter, or None for a file of its own."""
	works, owner = {}, [None] * len(items)
	across = len({id(t) for t, _ in items}) > 1
	for i, (_, c) in enumerate(items):
		if c["kind"] != "music":
			continue
		key = (N.norm(c.get("composer_display") or c.get("composer")), N.norm(c.get("work")))
		number = N.clean(c.get("movement_number"))
		if across:
			key += tuple(N.clean(c.get(k)) for k in ("conductor", "orchestra", "performance_year"))
		if key not in works or (across and (not number or number in works[key][1])):
			works[key] = (i, set())
		works[key][1].add(number)
		owner[i] = works[key][0]
	music = [i for i, (_, c) in enumerate(items) if c["kind"] == "music"]
	for i, (_, c) in enumerate(items):
		if c["kind"] == "music" or c["kind"] in ON_ITS_OWN | DROPPED or not music:
			continue
		before, after = max((j for j in music if j < i), default=None), min((j for j in music if j > i), default=None)
		first, second = (before, after) if c["kind"] in AFTER_THE_MUSIC else (after, before)
		owner[i] = owner[second if first is None else first]
	return owner


def label(c, work):
	number, movement = N.clean(c.get("movement_number")), N.clean(c.get("movement"))
	if c["kind"] != "music":
		return movement or c["kind"].capitalize()
	if number and movement:
		return f"{number.removesuffix('.')}. {movement}"
	return movement or (f"{number.removesuffix('.')}. {work}" if number else work)


def describe(members, folders, songs):
	"""One output of the plan: its name, its flags and its files in film order. `members` are (title, chapter, file or None)."""
	music = [c for _, c, _ in members if c["kind"] == "music"] or [members[0][1]]
	flags = set()

	def one(field):
		found = list(dict.fromkeys(v for c in music if (v := N.clean(c.get(field)))))
		if len(found) > 1:
			flags.add(f"inconsistent:{field}")
		return found[:1]

	soloists = [N.clean(s) for c in music for s in c.get("soloists") or [] if N.clean(s)]
	orchestra, year = one("orchestra"), one("performance_year")
	people = list(dict.fromkeys([*soloists, *one("conductor"), *orchestra]))
	own = music[0]["kind"] != "music"
	work = (N.clean(music[0].get("movement")) if own else "") or N.clean(music[0].get("work")) or music[0]["kind"]
	name = work if own or songs or not (music[0].get("composer_display") or music[0].get("composer")) else f"{N.possessive(music[0])} {N.plain(work)}"
	name += f" - {N.join_performers(people)}" if people else ""
	name, steps = N.fit(N.sanitize(name + (f" ({year[0]})" if year else "")) + ".mkv", folders, orchestra[0] if orchestra else "")
	numbers = [N.clean(c.get("movement_number")).removesuffix(".") for _, c, f in members if f and c["kind"] == "music"]
	gone = [{"chapter": label(c, work), "why": "not ripped"} for _, c, f in members if not f and c["kind"] == "music"]
	gone += [{"chapter": f"{m.get('number')}. {m.get('name')}", "why": "part of the chapter beside it"} for c in music for m in c.get("mergedSections") or []]
	for flag, on in {
		"noPerformers": not people,
		"noYear": not year,
		"noComposer": not own and not songs and not (music[0].get("composer_display") or music[0].get("composer")),
		"nameShortened": steps,
		"incomplete": gone or (all(n.isdigit() for n in numbers) and sorted(map(int, numbers)) != list(range(1, len(numbers) + 1))),
		"lowConfidence": any(c.get("confidence") == "low" for c in music),
	}.items():
		if on:
			flags.add(flag)
	return {
		"name": name,
		"ownFile": own,
		"flags": sorted(flags),
		"nameSteps": steps,
		"missing": gone,
		"sources": [{"file": f, "titleFile": t["title_file"], "chapter": c["chapter"], "kind": c["kind"], "chapterName": label(c, work)} for t, c, f in members if f],
	}


def make_plan(folder, work_in, publish_to, spoken_to, research, songs):
	titles, files = load_titles(folder, research), sorted(p.name for p in folder.glob("*.mkv") if p.name != PART)
	held, unclassified, others = {}, [], []
	for name in files:
		hit, why = join(name, titles)
		if hit and (id(hit[0]), hit[1]["chapter"]) in held:
			hit, why = None, "a second file for the same chapter"
		if hit:
			held[id(hit[0]), hit[1]["chapter"]] = name
		elif why:
			unclassified.append({"file": name, "why": why})
		else:
			others.append(name)
	outputs, stays = [], []
	for items in sequences(titles):
		owner, members = group(items), {}
		for i, ((t, c), first) in enumerate(zip(items, owner)):
			file = held.get((id(t), c["chapter"]))
			if c["kind"] in DROPPED or (first is None and not file):
				stays.append({"titleFile": t["title_file"], "chapter": c["chapter"], "kind": c["kind"], "file": file, "why": "dropped, stays on disk" if file else "not ripped"})
			else:
				members.setdefault(i if first is None else first, []).append((t, c, file))
		for ms in members.values():
			if any(f and (c["kind"] == "music" or len(ms) == 1) for _, c, f in ms):
				own = ms[0][1]["kind"] != "music" and len(ms) == 1
				home = spoken_to if own and spoken_to else publish_to
				outputs.append({**describe(ms, [d for d in (work_in, home) if d], songs), "to": str(home) if home else None})
				ms = [m for m in ms if m[1]["kind"] != "music"]
			else:
				unclassified += [{"file": f, "why": "the music that it belongs to has no file"} for _, _, f in ms if f]
			stays += [{"titleFile": t["title_file"], "chapter": c["chapter"], "kind": c["kind"], "file": f, "why": "not ripped"} for t, c, f in ms if not f]
	violations, taken = {}, [o["name"].casefold() for o in outputs]
	for o in outputs:
		bad = N.violations(o["name"], [s["chapterName"] for s in o["sources"]], [d for d in (work_in, o["to"]) if d])
		if taken.count(o["name"].casefold()) > 1 or o["name"].casefold() in {f.casefold() for f in held.values()}:
			bad.append("another file has this name")
		if o["ownFile"] and publish_to and not spoken_to:
			bad.append("spoken: plan with --spoken-to, the folder where it goes")
		if bad:
			violations[o["name"]] = bad
	if publish_to and publish_to.resolve() == work_in.resolve():
		violations["--publish-to"] = ["is --work-in: leave it out when the works are made in their own folder"]
	return {
		"folder": str(folder),
		"workIn": str(work_in),
		"publishTo": str(publish_to) if publish_to else None,
		"spokenTo": str(spoken_to) if spoken_to else None,
		"research": str(Path(research).resolve()) if research else None,
		"songs": songs,
		"tagsSha256": P.sha256(folder / "tags.json"),
		"outputs": outputs,
		"stays": stays + [{"file": f, "why": "no movement file"} for f in others],
		"unclassified": unclassified,
		"violations": violations,
	}


def show_plan(plan):
	for i, o in enumerate(plan["outputs"], 1):
		print(f"\n[{i}] {o['name']}\n    to: {o['to'] or plan['workIn']}\n    flags: {', '.join(o['flags']) or 'none'}")
		for j, s in enumerate(o["sources"], 1):
			print(f"    {j}. {s['chapterName']}  <-  {s['file']}  [{s['titleFile']} chapter {s['chapter']}, {s['kind']}]")
		for m in o["missing"]:
			print(f"    MISSING: {m['chapter']}: {m['why']}")
	for s in plan["stays"]:
		print(f"in no work: {s['file'] or s['titleFile'] + ' chapter ' + str(s['chapter'])}: {s['why']}")
	for u in plan["unclassified"]:
		print(f"UNCLASSIFIED: {u['file']}: {u['why']}")
	for name, why in plan["violations"].items():
		print(f"VIOLATION: {name}: {'; '.join(why)}")


def join_files(o, folder, path):
	part = path.with_name(PART)
	args = ["mkvmerge", "-o", part, "--generate-chapters", "when-appending"]
	for i, s in enumerate(o["sources"]):
		args += [*(["+"] if i else []), "--no-chapters", folder / s["file"]]
	M.read(args)
	names, marks = [s["chapterName"] for s in o["sources"]], [t for t, _ in M.chapters(part)] or [0.0]
	if len(marks) != len(names):
		raise ValueError(f"mkvmerge made {len(marks)} chapters for {len(names)} files")
	# The first mark sits on the first packet; at 0 nothing before it falls outside a chapter.
	M.write_chapters(part, zip([0.0, *marks[1:]], names))
	M.write_title(part, path.stem)
	part.rename(path)


def check(o, folder, path):
	"""Compare a work with its movement files. Every packet of each must be in the work, one file after the other, and nothing else."""
	stored, names = M.titles(path), [n for _, n in M.chapters(path)]
	want, work, last, content, faults = [s["chapterName"] for s in o["sources"]], M.Packets(path), -1, "", []
	held = [bytearray(len(t.pts)) for t in work.tracks]
	try:
		for s in o["sources"]:
			part = M.Packets(folder / s["file"])
			faults += [f"{s['file']}: {x}" for x in M.cut_off(folder / s["file"], part)]
			found, _ = M.align(part, work, last + 1)
			if found[0][0] <= last:
				raise ValueError("it comes before the file in front of it")
			last = max(found[0])
			for got, where in zip(held, found):
				for i in where:
					got[i] = 1
		if extra := sum(g.count(0) for g in held):
			content = f"{extra} packets of the work are in none of its files"
	except ValueError as e:
		content = f"{s['file']} is not in the work as it is: {e}"
	return {
		"title": "" if stored == (path.stem, path.stem) else f"stored titles are {stored}",
		"chapters": "" if names == want else f"chapters are {names}",
		"content": content,
		"faults": "; ".join(faults + M.faults(path, work)),
	}


def shape(plan):
	return [(o["name"], o["to"], [(s["file"], s["chapterName"]) for s in o["sources"]]) for o in plan["outputs"]], plan["unclassified"], plan["tagsSha256"]


def merge(args):
	raw = Path(args.plan).read_bytes()
	plan, key, log = P.parse(raw), hashlib.sha256(raw).hexdigest(), Path(args.plan).with_name(Path(args.plan).stem + "-runlog.jsonl")
	folder, work_in, publish_to, spoken_to = (Path(plan[k]) if plan[k] else None for k in ("folder", "workIn", "publishTo", "spokenTo"))
	with P.lock([folder, work_in, publish_to, spoken_to]):
		state, row = P.state(log, key)
		if state == "done":
			print("done by an earlier run\nFOLDER PASS")
			return 0
		if state == "proven":
			print("proven by an earlier run: finishing its deletions")
			return P.finish(log, row)
		if plan["violations"] or plan["unclassified"]:
			raise SystemExit("the plan has violations or files that it can't place; nothing changed")
		if args.delete_sources and not publish_to and P.STAGING.resolve() in work_in.resolve().parents:
			raise SystemExit("the plan names no library folder, so the works would stay in staging: plan with --publish-to; nothing changed")
		if args.accept_faults and not P.settled(args.accept_faults):
			raise SystemExit("--accept-faults needs what is wrong and who accepted it; nothing changed")
		if shape(make_plan(folder, work_in, publish_to, spoken_to, plan["research"], plan["songs"])) != shape(plan):
			raise SystemExit("the folder or its tags.json is not what the plan was made from; plan again and ask again")
		sources = [folder / s["file"] for o in plan["outputs"] for s in o["sources"]]
		going = [("movement file", p, P.listing(p)) for p in sources]
		work_in.mkdir(parents=True, exist_ok=True)
		need = sum((folder / s["file"]).stat().st_size for o in plan["outputs"] if not (work_in / o["name"]).exists() for s in o["sources"])
		if shutil.disk_usage(work_in).free < need:
			raise SystemExit(f"{work_in} needs {need:,} B free; nothing changed")
		read = {}
		for o in plan["outputs"]:
			path = work_in / o["name"]
			existed = path.exists()
			print(f"--- {o['name']}" + (": it is there, checked again, never overwritten" if existed else ""))
			if not existed:
				join_files(o, folder, path)
			read[path] = P.listing(path)
			found = check(o, folder, path)
			bad = [f"{k}: {v}" for k, v in found.items() if v and not (k == "faults" and args.accept_faults)]
			P.emit(log, {"rowType": "output", "output": o["name"], "bytes": path.stat().st_size, "approvedBy": args.approved_by, "existed": existed, "checks": found, "acceptedFaults": args.accept_faults, "pass": not bad})
			if bad:
				print("stopped; nothing repaired, every source kept:\n  " + "\n  ".join(bad))
				return 1
			print("    titles and chapters are right, and it holds its files packet for packet" + (f"\n    ACCEPTED: {found['faults']}" if found["faults"] else ", without a fault"))
		P.still_as_read(read)
		pairs = [(work_in / o["name"], Path(o["to"]) / o["name"]) for o in plan["outputs"] if o["to"]]
		if publish_to:
			pairs.append((folder / "tags.json", publish_to / "tags.json"))
		pairs = [(src, out) for src, out in pairs if not P.same_file(src, out)]
		kept = P.publish(pairs, log)
		if not args.delete_sources:
			print("FOLDER PASS")
			return 0
		leaving = {src for src, _ in pairs}
		kept += [P.in_place(work_in / o["name"]) for o in plan["outputs"] if work_in / o["name"] not in leaving]
		goes = [*going, *(("published copy", src, P.listing(src)) for src, _ in pairs)]
		return P.finish(log, P.prove(log, key, kept, goes, [work_in, folder] if publish_to else []), fresh=True)


def main():
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	sub = ap.add_subparsers(dest="cmd", required=True)
	p = sub.add_parser("plan")
	p.add_argument("folder", type=Path)
	p.add_argument("--out", type=Path, required=True)
	p.add_argument("--work-in", type=Path, required=True, help="where the works are made")
	p.add_argument("--publish-to", type=Path, help="the disc's library folder")
	p.add_argument("--spoken-to", type=Path, help="where talks, interviews, documentaries and rehearsals go")
	p.add_argument("--research", type=Path, help='corrections of tags.json: {"<title_file>|<chapter>": {"<field>": <value>}}')
	p.add_argument("--songs", action="store_true", help="name songs by their artist, not their composer")
	m = sub.add_parser("merge")
	m.add_argument("plan")
	m.add_argument("--approved-by", required=True)
	m.add_argument("--delete-sources", action="store_true", help="delete the movement files once everything is proven")
	m.add_argument("--accept-faults", help="let works through whose movement files are damaged: what is wrong, and who accepted it")
	args = ap.parse_args()
	sys.stdout.reconfigure(encoding="utf-8")
	if args.cmd == "merge":
		try:
			return merge(args)
		except (OSError, RuntimeError, ValueError, LookupError, TypeError) as e:
			raise SystemExit(f"stopped: {e!r}\nNothing is deleted but what a line above says") from e
	folder, *places = (p and p.absolute() for p in (args.folder, args.work_in, args.publish_to, args.spoken_to))
	plan = make_plan(folder, *places, args.research, args.songs)
	show_plan(plan)
	args.out.parent.mkdir(parents=True, exist_ok=True)
	args.out.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
	print(f"\nplan written: {args.out}")
	return int(bool(plan["violations"] or plan["unclassified"] or not plan["outputs"]))


if __name__ == "__main__":
	sys.exit(main())
