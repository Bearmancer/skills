# Downloads a missav.ws video through curl_cffi; "Get past a block" in SKILL.md says why.
# usage: uv run missav-dl.py <page-url> [outdir] [maxSegs] [resolution]
#
# An .m3u8 URL in the page source or a packed script wins. Without one, each uuid in the page is tried at
# <uuid>/playlist.m3u8 on the CDN.
# Segments are named .jpeg but are plain MPEG-TS. A PNG stub is cut only when MPEG-TS follows it (0x47 at byte 70).
# Every empty result prints a "0 ..." line. Keep that in an edit: an empty run is never silent.
from pathlib import Path
import re, sys, concurrent.futures
from curl_cffi import requests

page_url = sys.argv[1] if len(sys.argv) > 1 else ""
outdir = Path(sys.argv[2] if len(sys.argv) > 2 else ".")
max_segs = int(sys.argv[3]) if len(sys.argv) > 3 else 0
res = sys.argv[4] if len(sys.argv) > 4 else "720p"
if not page_url:
	print("usage: uv run missav-dl.py <page-url> [outdir] [maxSegs] [res]")
	raise SystemExit(2)

s = requests.Session()


def get(url, **kw):
	return s.get(url, impersonate="chrome", headers={"referer": page_url, "accept": "*/*"}, timeout=60, **kw)


def unpack_packer(src):
	m = re.search(r"eval\(function\(p,a,c,k,e,d?\)(.*?)\)\)", src, re.S)
	if not m:
		return src
	args = re.findall(r"'([^']*)'", m.group(1))
	if len(args) < 5:
		return src
	p, a, c, k = args[0], args[1].split("|"), int(args[2]), args[3]

	def rep(mo):
		i = int(mo.group(1))
		return k[i] if i < len(k) and k[i] else mo.group(0)

	return re.sub(r"\b(\d+)\b", rep, p)


html = get(page_url).text
candidates = re.findall(r"https?://[^\"'`\s]*?\.m3u8[^\"'`\s]*", html)
for pack in re.findall(r"eval\(function\(p,a,c,k,e,d?\).{0,4000}?\)\)", html, re.S):
	candidates += re.findall(r"https?://[^\"'`\s]*?\.m3u8[^\"'`\s]*", unpack_packer(pack))
uuids = re.findall(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", html)
playlist = next((u for u in candidates if "surrit" in u or "/playlist.m3u8" in u), "")
if not playlist:
	for u in uuids:
		probe = f"https://c.surrit.com/{u}/playlist.m3u8"
		r = get(probe)
		if r.status_code == 200 and "#EXTM3U" in r.text:
			playlist = probe
			break
if not playlist:
	print("0 manifest candidates")
	raise SystemExit(1)
print("manifest: " + playlist)

master = get(playlist).text
variants = [l.strip() for l in master.splitlines() if l.strip() and not l.startswith("#")]
pick = next((v for v in variants if res in v), variants[-1] if variants else "")
if not pick:
	print("0 variants")
	raise SystemExit(1)
variant_url = pick if pick.startswith("http") else re.sub(r"/[^/]+/playlist\.m3u8$", f"/{pick}", playlist)
variant_url = variant_url if pick.startswith("http") else playlist.rsplit("playlist.m3u8", 1)[0] + pick
print("variant: " + variant_url)

media = get(variant_url).text
segs = [l.strip() for l in media.splitlines() if l.strip() and not l.startswith("#")]
if not segs:
	print("0 segments")
	raise SystemExit(1)
base = variant_url.rsplit("/", 1)[0]
urls = [x if x.startswith("http") else f"{base}/{x}" for x in segs]
total = max_segs if max_segs else len(urls)
list_ = urls[:total]
print(f"segments: {len(list_)} of {len(urls)}")

outdir.mkdir(parents=True, exist_ok=True)
STUB = 70


def fetch_seg(i):
	r = get(list_[i])
	b = r.content
	if b[:4] == b"\x89PNG" and len(b) > STUB + 188 and b[STUB] == 0x47:
		b = b[STUB:]
	(outdir / f"seg-{i:05d}.ts").write_bytes(b)
	return r.status_code


with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
	codes = list(ex.map(fetch_seg, range(len(list_))))
ok = sum(1 for c in codes if c == 200)
print(f"downloaded {ok}/{len(list_)} (200s)")
parts = sorted(outdir.glob("seg-*.ts"))
big = b"".join(p.read_bytes() for p in parts)
(outdir / "stream.ts").write_bytes(big)
for p in parts:
	p.unlink()
print(f"{outdir / 'stream.ts'} ({len(big) / 1e6:.1f} MB)")
try:
	import subprocess

	subprocess.run(["ffmpeg", "-v", "error", "-i", str(outdir / "stream.ts"), "-c", "copy", str(outdir / "stream.mp4"), "-y"], check=True)
	print(str(outdir / "stream.mp4"))
except Exception:
	print("ffmpeg remux skipped/failed; .ts kept")
