"""Read, compare and write MKV files with ffprobe, ffmpeg and MKVToolNix."""

import json
import re
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
import zlib
from array import array
from collections import Counter, namedtuple
from pathlib import Path
from statistics import median
from xml.sax.saxutils import escape

Track = namedtuple("Track", "kind pts marks")
NEAR, BESIDE, SILENT = 0.2, 0.04, 2.0


def read(args, tries=1):
	"""What a program prints. A scanner can hold a file for a moment, so a probe may try again; then it is an error."""
	for left in range(tries - 1, -1, -1):
		p = subprocess.run([str(a) for a in args], capture_output=True)
		# MKVToolNix ends with 1 when it only warns.
		if p.returncode == 0 or (p.returncode == 1 and str(args[0]).startswith("mkv")):
			return p.stdout.decode("utf-8", "replace").lstrip("\ufeff")
		if left:
			time.sleep(5)
	raise RuntimeError(f"{args[0]} exit {p.returncode}: {(p.stderr or p.stdout).decode('utf-8', 'replace').strip()[-600:]} ({args[-1]})")


def clock(sec):
	sec = round(sec, 1)
	return f"{int(sec // 3600)}:{int(sec % 3600 // 60):02d}:{sec % 60:04.1f}"


def info(path):
	return json.loads(read(["mkvmerge", "-J", path]))["container"].get("properties", {})


def seconds(path):
	"""The length that the header states. Only the packets show the real one. MKVToolNix has none for other films than MKVs."""
	return info(path).get("duration", 0) / 1e9 or float(read(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]).strip().replace("N/A", "") or 0)


def titles(path):
	"""The segment title and the global TITLE tag, None where there is none."""
	text, title = read(["mkvextract", "tags", path]), None
	for tag in ET.fromstring(text).findall("Tag") if text.strip() else []:
		targets = tag.find("Targets")
		if targets is None or not any(c.tag.endswith("UID") for c in targets):
			title = title or next((s.findtext("String") for s in tag.findall("Simple") if s.findtext("Name") == "TITLE"), None)
	return info(path).get("title"), title


def chapters(path):
	"""[(start in seconds, name)] in file order."""
	xml, found = read(["mkvextract", "chapters", path]), []
	for a in ET.fromstring(xml).iter("ChapterAtom") if xml.strip() else []:
		if start := a.findtext("ChapterTimeStart"):
			h, m, s = start.split(":")
			found.append((int(h) * 3600 + int(m) * 60 + float(s), a.findtext("ChapterDisplay/ChapterString") or ""))
	return found


def edit(path, options, name, xml):
	"""Change the header of a file in place, with an XML file in UTF-8 without a byte-order mark."""
	with tempfile.TemporaryDirectory() as tmp:
		file = Path(tmp) / name
		file.write_text('<?xml version="1.0" encoding="UTF-8"?>\n' + xml, encoding="utf-8")
		read(["mkvpropedit", path, *(o.replace("{xml}", str(file)) for o in options)])


def write_chapters(path, pairs):
	atoms = "".join(f"<ChapterAtom><ChapterTimeStart>{int(t // 3600):02d}:{int(t % 3600 // 60):02d}:{t % 60:012.9f}</ChapterTimeStart><ChapterDisplay><ChapterString>{escape(n)}</ChapterString></ChapterDisplay></ChapterAtom>\n" for t, n in pairs)
	edit(path, ["--chapters", "{xml}"], "chapters.xml", f"<Chapters><EditionEntry>\n{atoms}</EditionEntry></Chapters>\n")


def write_title(path, title):
	tags = f"<Tags><Tag><Targets><TargetTypeValue>50</TargetTypeValue></Targets><Simple><Name>TITLE</Name><String>{escape(title)}</String></Simple></Tag></Tags>\n"
	edit(path, ["--edit", "info", "--set", f"title={title}", "--tags", "all:{xml}"], "tags.xml", tags)


def shape(stream):
	w, _, h = str(stream.get("display_aspect_ratio", "")).partition(":")
	return round(int(w) / int(h), 1) if w.isdigit() and h.isdigit() and int(h) else None


class Packets:
	"""Every packet of a file in file order: when it shows, and a mark made of its CRC-32 and size. `first` reads only the first seconds."""

	def __init__(self, path, first=None):
		about = json.loads(read(["ffprobe", "-v", "error", "-show_entries", "format=start_time:stream=index,codec_type,codec_name,width,height,display_aspect_ratio,extradata_hash:stream_disposition=attached_pic", "-show_data_hash", "CRC32", "-of", "json", path], tries=3))
		streams = {s["index"]: s for s in about["streams"] if s["codec_type"] in ("video", "audio", "subtitle") and not s.get("disposition", {}).get("attached_pic")}
		video = next((i for i, s in streams.items() if s["codec_type"] == "video"), None)
		if video is None:
			raise RuntimeError(f"no video in {path}")
		self.codecs = [f"{s['codec_type']}:{s.get('codec_name', '?')}" for s in streams.values()]
		self.maps = [x for i in streams for x in ("-map", f"0:{i}")]
		self.sound, self.subtitles = (sum(s["codec_type"] == kind for s in streams.values()) for kind in ("audio", "subtitle"))
		# What a player reads from the header alone must be the same too: the shape of the picture and, but for MPEG video, which
		# repeats it in its packets, the setup of the decoder.
		self.headers = [[s.get("width"), s.get("height"), shape(s), "" if str(s.get("codec_name")).startswith("mpeg") else s.get("extradata_hash", "")] for s in streams.values()]
		self.start = float(about["format"].get("start_time") or 0)
		tracks = {i: Track(s["codec_type"], array("d"), array("Q")) for i, s in streams.items()}
		self.video, self.tracks = tracks[video], [tracks[video], *(t for i, t in tracks.items() if i != video)]
		self.keys, self.end, self.last = array("q"), 0.0, 0.0
		only = ["-read_intervals", f"%+{first}"] if first else []
		args = ["ffprobe", "-v", "error", *only, "-show_data_hash", "CRC32", "-show_entries", "packet=stream_index,pts_time,dts_time,duration_time,size,flags,data_hash", "-of", "compact=p=0", str(path)]
		p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
		for line in p.stdout:
			d = dict(x.split("=", 1) for x in line.rstrip().split("|") if "=" in x)
			t = tracks.get(int(d.get("stream_index", -1)))
			if t is None or "data_hash" not in d:
				continue
			when = next((float(v) for v in (d.get("pts_time"), d.get("dts_time")) if v not in (None, "N/A")), t.pts[-1] if t.pts else 0.0)
			until = when + (float(d["duration_time"]) if d.get("duration_time", "N/A") != "N/A" else 0.0)
			if t is self.video:
				self.end = max(self.end, until)
				if "K" in d.get("flags", ""):
					self.keys.append(len(t.pts))
			self.last = max(self.last, until)
			t.pts.append(when)
			t.marks.append(int(d["data_hash"].split(":")[1], 16) << 32 | int(d["size"]))
		if p.wait() or not self.video.pts:
			raise RuntimeError(f"ffprobe exit {p.returncode}, {len(self.video.pts)} pictures read: {path}")


def places(part, whole, near):
	"""Where the first video packets of `part` stand in `whole`, the place nearest to `near` first."""
	head = part.video.marks[:10]
	marks, found, at = whole.video.marks, [], -1
	while True:
		try:
			at = marks.index(head[0], at + 1)
		except ValueError:
			return sorted(found, key=lambda i: abs(i - near))
		if marks[at : at + len(head)] == head:
			found.append(at)


def align(part, whole, near=0):
	"""The place in `whole` of each packet of `part`, as one array per track, and the seconds between the two clocks.
	Raises ValueError when a packet of `part` is not in `whole`, in the same order and at the same moment."""
	if part.codecs != whole.codecs:
		raise ValueError(f"its tracks are {part.codecs}, not {whole.codecs}")
	if part.headers != whole.headers:
		raise ValueError(f"its pictures or sound are set up otherwise: {part.headers}, not {whole.headers}")
	why = "it begins with a picture that isn't there"
	for place in places(part, whole, near):
		shift, found = part.video.pts[0] - whole.video.pts[place], []
		for p, w in zip(part.tracks, whole.tracks):
			at, where = -1, array("q")
			for t, mark in zip(p.pts, p.marks):
				at += 1
				while at < len(w.pts) and (w.marks[at] != mark or abs(w.pts[at] + shift - t) > NEAR):
					at += 1
				if at == len(w.pts):
					why = f"its {p.kind} at {clock(t)} isn't there"
					break
				# In silence or black many packets are the same; the one at the same moment is meant.
				while at + 1 < len(w.pts) and w.marks[at + 1] == mark and abs(w.pts[at + 1] + shift - t) < abs(w.pts[at] + shift - t):
					at += 1
				where.append(at)
			else:
				found.append(where)
				continue
			break
		else:
			# Single packets may lie elsewhere, such as pictures that lean on the group before; a whole track may not.
			for p, w, where in zip(part.tracks, whole.tracks, found):
				if where and abs(off := median(t - w.pts[i] for t, i in zip(p.pts, where)) - shift) > BESIDE:
					raise ValueError(f"its {p.kind} lies {off:+.2f} s beside its picture")
			return found, shift
	raise ValueError(why)


# What ffmpeg says of its own output, such as the uneven times of film on an NTSC disc, is no fault of the file.
NOT_THE_FILE = re.compile(r"\[(null|out#|vost|aost)")


def decode(path):
	"""Decode video and audio to nothing. Returns what went wrong, counted, without the numbers that differ from run to run."""
	r = subprocess.run(["ffmpeg", "-nostdin", "-v", "repeat+error", "-i", str(path), "-map", "0:V", "-map", "0:a?", "-f", "null", "-"], capture_output=True)
	lines = (x for x in r.stderr.decode("utf-8", "replace").splitlines() if x.strip() and not NOT_THE_FILE.match(x))
	found = Counter(re.sub(r"\d+", "#", re.sub(r"(?<=@ )[0-9a-fA-Fx]+", "#", x)).strip() for x in lines)
	if r.returncode:
		found[f"ffmpeg exit {r.returncode}"] += 1
	return found


def picture(packets):
	"""A mark of the whole picture track: two files with the same one hold the same film."""
	return zlib.crc32(packets.video.marks.tobytes())


def kinds(faults):
	"""Faults without the counts of ffmpeg, which can differ from run to run."""
	return [re.sub(r"\d+ decode errors.*", "decode errors", x, flags=re.S) for x in faults]


def cut_off(path, packets):
	"""Whether a file is another length than its header says, as when its writer was stopped."""
	stated = seconds(path)
	return [f"its header says {clock(stated)}, its last packet ends at {clock(packets.last)}"] if abs(stated - packets.last) > 2 else []


def faults(path, packets):
	"""Why a rip can't stand for its disc title: it stops early, has a hole, or doesn't decode cleanly."""
	found = cut_off(path, packets)
	for t in packets.tracks:
		when = [packets.start, *sorted(t.pts), packets.last] if t.kind != "subtitle" else []
		found += [f"no {t.kind} from {clock(a)} to {clock(b)}" for a, b in zip(when, when[1:]) if b - a > SILENT]
	if errors := decode(path):
		found.append(f"{errors.total()} decode errors: " + "; ".join(f"{n} x {e}" for e, n in errors.most_common(3)))
	return found
