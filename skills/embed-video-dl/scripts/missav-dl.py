# Downloads a missav.ws video through curl_cffi; "Get past a block" in SKILL.md says why.
# usage: uv run missav-dl.py <page-url> <new-folder> [maxSegs, 0 = all] [height such as 720p, default the best]
#
# The CDN's .m3u8 URLs in the page source or a packed script come first. Without one that answers, each uuid in the page is
# tried at <uuid>/playlist.m3u8 on the CDN, then any other .m3u8 URL; those are guesses, and the output says so.
# Keep in an edit: a run that misses a segment says which, exits 1 and leaves no partial video.
# Segments are named .jpeg but are MPEG-TS, sometimes behind an image stub; "Disguised segments" in
# references/downloaders.md says how to find its end.
# videplay-dl.mjs reads playlists and joins segments by the same rules: change both, and selfcheck.py runs both.
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from itertools import islice
from pathlib import Path
from urllib.parse import quote, urldefrag, urljoin
import os, re, subprocess, sys, time

sys.stdout.reconfigure(encoding="utf-8")

page_url, folder, cap, height, *_ = [*sys.argv[1:], *[""] * 4]
wanted = re.fullmatch(r"(?:\d+x)?(\d+)p?", height)
if not page_url or not folder or not re.fullmatch(r"\d*", cap) or (height and not wanted):
	print("usage: uv run missav-dl.py <page-url> <new-folder> [maxSegs, 0 = all] [height such as 720p, default the best]")
	raise SystemExit(2)
outdir = Path(folder).resolve()
if outdir.exists() and (not outdir.is_dir() or any(outdir.iterdir())):
	print(f"{outdir} is not an empty folder: name a new one")
	raise SystemExit(2)
try:
	from curl_cffi import CurlOpt, requests
except ImportError:
	print("curl_cffi is missing: uv pip install curl_cffi")
	raise SystemExit(2)

partial, ts, remux, mp4 = (outdir / name for name in ("stream.part", "stream.ts", "stream.part.mp4", "stream.mp4"))
# A limit on idle time, not on the whole transfer: a slow line still finishes a segment.
idle = {CurlOpt.CONNECTTIMEOUT: 30, CurlOpt.LOW_SPEED_LIMIT: 1, CurlOpt.LOW_SPEED_TIME: 60}
session = requests.Session(impersonate="chrome", timeout=None, curl_options=idle, headers={"referer": quote(urldefrag(page_url).url, safe="%/:?#[]@!$&'()*+,;=~"), "accept": "*/*"})


class Stop(Exception):
	pass


def get(url):
	for tried in (1, 2, 3):
		wait = tried
		try:
			r = session.get(url)
			if tried == 3 or (r.status_code != 429 and r.status_code < 500):
				return r
			if (after := r.headers.get("retry-after", "")).isdigit():
				wait = min(int(after), 30)
		except requests.exceptions.RequestException as e:
			if tried == 3:
				raise Stop(f"{e} ({url})")
		time.sleep(wait)


# Only entities that end in ";": unescape() alone turns the &times of &timestamp= into a sign.
def unescape_source(source):
	source = re.sub(r"&(?:amp|quot|apos|lt|gt|#\d+|#x[0-9a-f]+);", lambda m: unescape(m[0]), source, flags=re.I)
	source = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), source)
	return re.sub(r"\\([\"'/])", r"\1", source)


# Dean Edwards' packer: every word of the payload is a number in the given base that indexes the word list.
def unpack(html):
	def token(n, base):
		return (token(n // base, base) if n >= base else "") + "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"[n % base]

	for payload, base, words in re.findall(r"\}\s*\(\s*'((?:\\.|[^'\\])*)'\s*,\s*(\d+)\s*,\s*\d+\s*,\s*'((?:\\.|[^'\\])*)'\.split\('\|'\)", html):
		if 2 <= int(base) <= 62:
			names = {token(i, int(base)): word for i, word in enumerate(words.split("|")) if word}
			yield re.sub(r"\b\w+\b", lambda m: names.get(m[0], m[0]), re.sub(r"\\(.)", r"\1", payload))


def attributes(line):
	return {name: value.strip('"') for name, value in re.findall(r'([A-Z0-9-]+)=("[^"]*"|[^,]*)', line)}


def join(base, uri):
	try:
		return urljoin(base, uri)
	except ValueError:
		return ""


def number(value):
	return float(value) if re.fullmatch(r"\d+(\.\d+)?", value or "") else 0


class Drm(Stop):
	pass


def cannot_join(url, line):
	raise Stop(f"stopped: this script cannot join {url} because of {line}")


def playlist(url, empty):
	try:
		r = get(url)
	except Stop as e:
		raise Stop(f"{empty}: {e}")
	lines = [l.strip() for l in r.content.decode("utf-8-sig", "replace").splitlines() if l.strip()]
	if not r.ok or not lines or not lines[0].startswith("#EXTM3U"):
		raise Stop(f"{empty}: HTTP {r.status_code}, no playlist at {url}")
	keys = [(line, attributes(line)) for line in lines if re.match("#EXT-X-(SESSION-)?KEY:", line)]
	for line, key in keys:
		if key.get("KEYFORMAT", "identity") != "identity" or key.get("URI", "").startswith("skd:"):
			raise Drm(f"stopped at DRM: {line}")
	for line in [*(line for line, key in keys if key.get("METHOD") != "NONE"), *(l for l in lines if l.startswith(("#EXT-X-MAP:", "#EXT-X-BYTERANGE:")))]:
		cannot_join(url, line)
	return r.url, lines


def pick_variant(base, lines):
	variants = []
	for i, line in enumerate(lines):
		if line.startswith("#EXT-X-STREAM-INF:") and (uri := next((l for l in lines[i + 1 :] if not l.startswith("#")), "")):
			a = attributes(line)
			named = number((re.search(r"(\d{3,4})p", uri) or ["", ""])[1])
			tall = number(a.get("RESOLUTION", "").partition("x")[2]) or named
			variants.append((tall, number(a.get("BANDWIDTH")), join(base, uri), a.get("AUDIO"), named))
	if not variants:
		raise Stop(f"0 variants in {base}")
	fitting = [v for v in variants if not wanted or int(wanted[1]) in (v[0], v[4])]
	if not fitting:
		raise Stop(f"0 variants at {height}: the manifest has {', '.join(f'{v[0]:.0f}p' for v in sorted(variants, key=lambda v: v[0]))}")
	best = max(fitting, key=lambda v: v[:2])
	audio = [(line, a) for line in lines if line.startswith("#EXT-X-MEDIA:") and (a := attributes(line)).get("TYPE") == "AUDIO" and best[3] and a.get("GROUP-ID") == best[3]]
	if audio and all("URI" in a for _, a in audio):
		cannot_join(base, audio[0][0])
	return best


def find_manifest():
	r = get(page_url)
	if not r.ok:
		raise Stop(f"0 manifest candidates: HTTP {r.status_code} at {page_url}")
	source = "\n".join([unescape_source(r.text), *map(unescape_source, unpack(r.text))])
	urls = re.findall(r"(?:https?:|(?<![^\s\"'`=(,]))//(?:(?!https?://)[^\"'`\s<>\\])+?\.m3u8[^\"'`\s<>\\]*", source)
	urls = [u for u in dict.fromkeys(join(r.url, u) for u in urls) if u]
	likely = [u for u in urls if "surrit" in u or "/playlist.m3u8" in u]
	uuids = list(dict.fromkeys(u.lower() for u in re.findall(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", source, re.I)))
	by_uuid = [f"https://c.surrit.com/{uuid}/playlist.m3u8" for uuid in uuids]
	failed = []
	for group, guess in ((likely, ""), (by_uuid, "from an id in the page"), ([u for u in urls if u not in likely], "from an address that is not the site's own")):
		media = None
		for url in group:
			try:
				found = playlist(url, "0 variants")
			except Drm:
				raise
			except Stop as e:
				failed.append(str(e))
				continue
			media = media or (url, found)
			if guess == "from an id in the page" or not any(l.startswith("#EXTINF") for l in found[1]):
				media = (url, found)
				break
		if media:
			if guess:
				print(f"guess: {guess}, so check that this is the right film")
			return media
	failed.sort(key=lambda why: why.startswith("stopped"))
	raise Stop("\n".join([f"tried {len(urls)} .m3u8 URLs and {len(uuids)} ids in the page", *failed[-5:]] if failed else ["0 manifest candidates: the page has no .m3u8 URL and no id"]))


def mpeg_ts(body):
	if body and len(body) % 188 == 0 and set(body[::188]) == {0x47}:
		return body
	at = body.find(0x47)
	while at != -1 and len(body) - at >= 3 * 188:
		if set(body[at : at + min(5, (len(body) - at) // 188) * 188 : 188]) == {0x47}:
			return body[at:]
		at = body.find(0x47, at + 1)


def segment(i, urls):
	try:
		r = get(urls[i])
	except Stop as e:
		raise Stop(f"failed at segment {i + 1} of {len(urls)}: {e}")
	if r.ok and (body := mpeg_ts(r.content)):
		return body
	why = f"not MPEG-TS, starts with {r.content[:16]!r}" if r.ok else f"HTTP {r.status_code}"
	raise Stop(f"failed at segment {i + 1} of {len(urls)}: {why} at {urls[i]}")


try:
	manifest, (base, lines) = find_manifest()
	print(f"manifest: {manifest}")
	if not any(l.startswith("#EXTINF") for l in lines):
		tall, _, variant, *_ = pick_variant(base, lines)
		print(f"variant: {f'{tall:.0f}' if tall else '?'}p {variant}")
		base, lines = playlist(variant, "0 segments")
	if "#EXT-X-ENDLIST" not in lines:
		print("warning: the playlist has no end mark, so it may be live or cut short")
	every = [join(base, l) for l in lines if not l.startswith("#")]
	urls = every[: int(cap or 0) or None]
	if not urls:
		raise Stop(f"0 segments in {base}")
	print(f"segments: {len(urls)} of {len(every)}")

	outdir.mkdir(parents=True, exist_ok=True)
	pool = ThreadPoolExecutor(max_workers=6)
	with partial.open("wb") as out:
		waiting = iter(range(len(urls)))
		running = deque(pool.submit(segment, i, urls) for i in islice(waiting, 6))
		while running:
			out.write(running.popleft().result())
			if (i := next(waiting, None)) is not None:
				running.append(pool.submit(segment, i, urls))
	partial.replace(ts)
	print(f"downloaded {len(urls)}/{len(urls)}")
	print(f"{ts} ({ts.stat().st_size / 1e6:.1f} MB)")
except (Stop, OSError) as e:
	if partial.exists():
		partial.unlink()
	print(e, flush=True)
	# A normal exit would first wait for the downloads that are still running.
	os._exit(1)

try:
	subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", ts, "-map", "0:v", "-map", "0:a?", "-c", "copy", remux], stdin=subprocess.DEVNULL, capture_output=True, check=True)
	remux.replace(mp4)
	print(mp4)
except FileNotFoundError:
	print("no ffmpeg on PATH: stream.ts kept, no stream.mp4")
except subprocess.CalledProcessError as e:
	remux.unlink(missing_ok=True)
	print(f"failed at the remux, stream.ts kept: {(e.stderr.decode('utf-8', 'replace').strip().splitlines() or [e])[-1]}")
	raise SystemExit(1)
