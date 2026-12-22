"""The check bar of the scripts beside it: `uv run selfcheck.py [name part]`.

Every case serves made-up pages, playlists and segments on 127.0.0.1 and runs the scripts as a user would; the CDN host
in missav-dl.py is swapped for that server. Needs bun, ffmpeg, ffprobe and curl_cffi. Exit 0 only when every case passes.
A case that takes `dl` runs once for each downloader, which holds their two playlist readers to the same behaviour.
"""

from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import count
from pathlib import Path
import base64, contextlib, json, os, re, shutil, subprocess, sys, tempfile, threading, time

HERE = Path(__file__).resolve().parent
BUN, FFMPEG, FFPROBE = (shutil.which(tool) or sys.exit(f"selfcheck needs {tool} on PATH") for tool in ("bun", "ffmpeg", "ffprobe"))
TMP = Path(tempfile.mkdtemp(prefix="embed-video-dl-"))
SEGMENTS, HEIGHTS = 5, (180, 360, 540)
ROUTES, HITS, CASES = {}, [], []
CASE = count(1)
STUB = b"\x89PNG\r\n\x1a\n"


class Server(ThreadingHTTPServer):
	daemon_threads = True
	request_queue_size = 128

	def handle_error(self, *_):
		pass


class Handler(BaseHTTPRequestHandler):
	def do_GET(self):
		HITS.append((self.path, self.headers))
		answer = ROUTES.get(self.path, (404, b"<html>\n<p>Not found</p>\n</html>", {}))
		if isinstance(answer, list):
			answer = answer.pop(0) if len(answer) > 1 else answer[0]
		status, body, headers = answer(self.headers) if callable(answer) else answer
		self.send_response(status)
		headers = {"Content-Length": str(len(body))} | headers
		for name, value in headers.items():
			self.send_header(name, value)
		self.end_headers()
		self.wfile.write(body)

	def log_message(self, *_):
		pass


SERVER = Server(("127.0.0.1", 0), Handler)
ORIGIN = f"http://127.0.0.1:{SERVER.server_port}"


class Box:
	"""One case: its own URL prefix and folder."""

	def __init__(self):
		self.root = f"/{next(CASE)}"
		self.dir = TMP / self.root[1:]
		self.dir.mkdir()
		self.out = self.dir / "out"

	def serve(self, path, body, status=200, **headers):
		body = body.encode() if isinstance(body, str) else body
		ROUTES[self.root + path] = (status, body, {k.replace("_", "-"): v for k, v in headers.items()})
		return ORIGIN + self.root + path

	def film(self, heights=(360,), folder="/v", ext=".ts"):
		"""A master with absolute URLs, one media playlist for each height, and their segments."""
		master = ["#EXTM3U"]
		for h in heights:
			names = [self.serve(f"{folder}/{h}/s{i}{ext}", MEDIA[h][i]) for i in range(SEGMENTS)]
			media = self.serve(f"{folder}/{h}/index.m3u8", playlist(names))
			master += [f"#EXT-X-STREAM-INF:BANDWIDTH={h}000,RESOLUTION={h * 16 // 9}x{h}", media]
		return self.serve(f"{folder}/playlist.m3u8", "\n".join(master))

	def hits(self, part):
		return [path for path, _ in HITS if path.startswith(self.root) and part in path]


def playlist(uris, *tags):
	return "\n".join(["#EXTM3U", "#EXT-X-TARGETDURATION:1", *tags, *(f"#EXTINF:1.0,\n{u}" for u in uris), "#EXT-X-ENDLIST"])


def run(cmd, cwd=None, env=None, stdin=subprocess.DEVNULL):
	r = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
	out = r.stdout.decode("utf-8", "replace")
	assert "Traceback" not in out and "Bun v" not in out, f"crashed: {out[-400:]}"
	return r.returncode, out


def bun(script, *args, **kw):
	return run([BUN, HERE / script, *args], **kw)


MISSAV = "import sys; from pathlib import Path; p = Path(sys.argv.pop(1)); sys.argv[0] = str(p); exec(compile(p.read_text(encoding='utf-8').replace('https://c.surrit.com', sys.argv.pop(1)), str(p), 'exec'), {'__name__': '__main__'})"


def missav(*args, cdn=ORIGIN + "/none", **kw):
	return run([sys.executable, "-c", MISSAV, HERE / "missav-dl.py", cdn, *args], **kw)


def dp_for(url):
	"""The pox and dp of a videplay embed, encrypted as CryptoJS does it."""
	js = """const c = require("crypto"), pass = "secret", salt = Buffer.from("0011223344556677", "hex");
	let d = Buffer.alloc(0), p = d;
	while (d.length < 48) d = Buffer.concat([d, p = c.createHash("md5").update(Buffer.concat([p, Buffer.from(pass), salt])).digest()]);
	const e = c.createCipheriv("aes-256-cbc", d.subarray(0, 32), d.subarray(32, 48));
	const ct = Buffer.concat([e.update(JSON.stringify(process.env.PLAIN)), e.final()]).toString("base64");
	console.log(Buffer.from(JSON.stringify({ ct, iv: d.subarray(32, 48).toString("hex"), s: salt.toString("hex") })).toString("base64"));"""
	out = subprocess.run([BUN, "-e", js], env=os.environ | {"PLAIN": url}, capture_output=True, text=True, check=True)
	return "ab+xsecret+cd", out.stdout.strip()


def b64script(js):
	return f'<script src="data:text/javascript;base64,{base64.b64encode(js.encode()).decode()}"></script>'


class Videplay:
	name = "videplay"
	referer = "/embed"

	def __call__(self, box, manifest, *args, folder=None, **kw):
		pox, dp = dp_for(manifest)
		page = box.serve("/embed", f"<script>let pox = '{pox}'; let dp = '{dp}';</script>")
		return bun("videplay-dl.mjs", page, folder or box.out, *args, **kw)


class Missav:
	name = "missav"
	referer = "/page"

	def __call__(self, box, manifest, *args, folder=None, **kw):
		page = box.serve("/page", f'<script>source = "{manifest}"</script>')
		return missav(page, folder or box.out, *args, **kw)


def case(fn):
	CASES.append((fn.__name__, fn))
	return fn


def both(fn):
	for dl in (Videplay(), Missav()):
		CASES.append((f"{fn.__name__}.{dl.name}", lambda dl=dl: fn(dl, Box())))
	return fn


def frames(file):
	"""Height and number of decoded frames; a segment holds 10."""
	out = subprocess.run([FFPROBE, "-v", "error", "-count_frames", "-select_streams", "v", "-show_entries", "stream=height,nb_read_frames", "-of", "csv=p=0", str(file)], capture_output=True, text=True).stdout
	return tuple(int(n) for n in out.split()[0].strip(",").split(",")) if out.strip() else None


def whole(box, result, height=360, segments=SEGMENTS):
	code, out = result
	assert code == 0, f"exit {code}: {out}"
	got = frames(box.out / "stream.mp4")
	assert got == (height, segments * 10), f"stream.mp4 has (height, frames) {got}: {out}"
	assert (box.out / "stream.ts").read_bytes() == b"".join(MEDIA[height][:segments]), "the segments are not in order"
	assert sorted(p.name for p in box.out.iterdir()) == ["stream.mp4", "stream.ts"], "only the two streams are left"


def refused(box, result, *words):
	code, out = result
	assert code == 1, f"exit {code}: {out}"
	for word in words:
		assert word in out, f"no {word!r} in: {out}"
	left = list(box.out.iterdir()) if box.out.exists() else []
	assert not left, f"left behind: {left}"


# ---------------------------------------------------------------- both downloaders


@both
def takes_the_best_variant(dl, box):
	whole(box, dl(box, box.film((180, 540, 360))), 540)
	box = Box()
	box.film(HEIGHTS)
	tags = "#EXT-X-STREAM-INF:BANDWIDTH={},RESOLUTION=640x360\n{}/index.m3u8"
	whole(box, dl(box, box.serve("/v/playlist.m3u8", "\n".join(["#EXTM3U", tags.format("900.5", 180), tags.format(1000, 540), tags.format("", 360)]))), 540)


@both
def resolves_relative_addresses(dl, box):
	box.film()
	box.serve("/v/360/index.m3u8", playlist([f"{box.root}/v/360/s0.ts", "s1.ts?t=a/b", *(f"s{i}.ts" for i in range(2, SEGMENTS))]))
	box.serve("/v/360/s1.ts?t=a/b", MEDIA[360][1])
	ROUTES[box.root + "/v/360/index.m3u8?t=a/b"] = ROUTES[box.root + "/v/360/index.m3u8"]
	whole(box, dl(box, box.serve("/v/playlist.m3u8", "#EXTM3U\r\n#EXT-X-STREAM-INF:BANDWIDTH=1,RESOLUTION=640x360\r\n360/index.m3u8?t=a/b\r\n")))


@both
def resolves_against_the_address_after_a_redirect(dl, box):
	box.film()
	box.serve("/v/playlist.m3u8", "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\n360/index.m3u8")
	box.serve("/v/360/index.m3u8", playlist([f"s{i}.ts" for i in range(SEGMENTS)]))
	whole(box, dl(box, box.serve("/old/playlist.m3u8", "", 302, Location=f"{box.root}/v/playlist.m3u8")))


@both
def takes_a_media_playlist_directly(dl, box):
	box.film()
	whole(box, dl(box, f"{ORIGIN}{box.root}/v/360/index.m3u8"))


@both
def refuses_a_missing_segment(dl, box):
	manifest = box.film()
	box.serve("/v/360/s2.ts", "<html>expired</html>", 403)
	refused(box, dl(box, manifest), "segment 3 of 5", "HTTP 403")


@both
def refuses_an_error_page_that_answers_200(dl, box):
	manifest = box.film()
	box.serve("/v/360/s2.ts", "<html>Go away</html>" * 200)
	refused(box, dl(box, manifest), "segment 3 of 5", "not MPEG-TS")


@both
def names_the_segment_that_kept_failing(dl, box):
	manifest = box.film()
	cut = (200, MEDIA[360][0][:1000], {"Content-Length": "90000", "Connection": "close"})
	ROUTES[box.root + "/v/360/s1.ts"] = (403, b"no", {})
	ROUTES[box.root + "/v/360/s2.ts"] = [(503, b"busy", {"Retry-After": "25"})]
	began = time.monotonic()
	refused(box, dl(box, manifest), "failed at segment 2 of 5", "HTTP 403")
	assert time.monotonic() - began < 15, "waited for a download that no longer mattered"
	ROUTES[box.root + "/v/360/s0.ts"] = cut
	refused(box, dl(box, manifest), "failed at segment 1 of 5")


@both
def takes_a_short_last_segment(dl, box):
	manifest = box.film()
	box.serve("/v/360/s4.ts", MEDIA[360][4][:376])
	code, out = dl(box, manifest)
	assert code == 0 and (box.out / "stream.ts").read_bytes().endswith(MEDIA[360][4][:376]), f"exit {code}: {out}"


@both
def warns_of_a_playlist_without_an_end(dl, box):
	manifest = box.film()
	index = ROUTES[box.root + "/v/360/index.m3u8"][1]
	box.serve("/v/360/index.m3u8", index.replace(b"#EXT-X-ENDLIST", b""))
	assert "warning: the playlist has no end mark" in dl(box, manifest)[1]


@both
def reads_a_playlist_with_a_byte_order_mark(dl, box):
	manifest = box.film()
	for path in ("/v/playlist.m3u8", "/v/360/index.m3u8"):
		box.serve(path, b"\xef\xbb\xbf" + ROUTES[box.root + path][1])
	whole(box, dl(box, manifest))


@both
def retries_a_passing_fault(dl, box):
	manifest = box.film()
	good = [(200, MEDIA[360][i], {}) for i in range(SEGMENTS)]
	ROUTES[box.root + "/v/360/s1.ts"] = [(503, b"busy", {"Retry-After": "1"}), good[1]]
	ROUTES[box.root + "/v/360/s3.ts"] = [(200, good[3][1][:1000], {"Content-Length": str(len(good[3][1])), "Connection": "close"}), good[3]]
	whole(box, dl(box, manifest))


@both
def names_the_status_of_a_refused_playlist(dl, box):
	manifest = box.film()
	box.serve("/v/360/index.m3u8", "<html>\n<p>gone</p>\n</html>", 410)
	refused(box, dl(box, manifest), "0 segments", "HTTP 410")


@both
def stops_at_drm_before_any_segment(dl, box):
	box.film()
	box.film(folder="/clear")
	for key in ('METHOD=SAMPLE-AES,URI="skd://k",KEYFORMAT="com.apple.streamingkeydelivery",KEYFORMATVERSIONS="1"', 'METHOD=SAMPLE-AES,URI="skd://k"', 'METHOD=SAMPLE-AES-CTR,URI="data:text/plain;base64,AA==",KEYFORMAT="urn:uuid:edef8ba9-79d6-4ace-a3c8-27dcd51d21ed"'):
		box.serve("/v/360/index.m3u8", playlist([f"s{i}.ts" for i in range(SEGMENTS)], '#EXT-X-MAP:URI="init.mp4"', f"#EXT-X-KEY:{key}"))
		refused(box, dl(box, f"{ORIGIN}{box.root}/v/playlist.m3u8"), "stopped at DRM")
		refused(box, dl(box, box.serve("/s/playlist.m3u8", f"#EXTM3U\n#EXT-X-SESSION-KEY:{key}\n#EXT-X-STREAM-INF:BANDWIDTH=1\n../clear/360/index.m3u8")), "stopped at DRM")
	assert not box.hits("/360/s"), "no segment was fetched"


@both
def stops_at_a_stream_it_cannot_join(dl, box):
	box.film()
	uris = [f"s{i}.ts" for i in range(SEGMENTS)]
	for tag in ('#EXT-X-KEY:METHOD=AES-128,URI="k.bin"', '#EXT-X-KEY:URI="k.bin"', '#EXT-X-MAP:URI="init.mp4"', "#EXT-X-BYTERANGE:1000@0"):
		box.serve("/v/360/index.m3u8", playlist(uris, tag))
		refused(box, dl(box, f"{ORIGIN}{box.root}/v/playlist.m3u8"), "cannot join", f"{box.root}/v/360/index.m3u8", tag)
	assert not box.hits("/s"), "no segment was fetched"


@both
def stops_at_separate_audio(dl, box):
	box.film()
	master = '#EXTM3U\n#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",NAME="en"{}\n#EXT-X-STREAM-INF:BANDWIDTH=1,RESOLUTION=640x360,AUDIO="a"\n360/index.m3u8'
	refused(box, dl(box, box.serve("/v/playlist.m3u8", master.format(',URI="audio.m3u8"'))), "cannot join", "TYPE=AUDIO")
	for fine in (master.format(""), master.format(',URI="audio.m3u8"').replace('GROUP-ID="a"', 'GROUP-ID="b"')):
		whole(box, dl(box, box.serve("/v/playlist.m3u8", fine)))
		box.out = box.dir / "again"


@both
def keeps_to_an_empty_folder(dl, box):
	box.out.mkdir()
	(box.out / "seg-00009.ts").write_bytes(b"mine")
	code, out = dl(box, box.film())
	assert code == 2 and "not an empty folder" in out, out
	assert [(p.name, p.read_bytes()) for p in box.out.iterdir()] == [("seg-00009.ts", b"mine")]


@both
def reads_the_segment_cap(dl, box):
	manifest = box.film()
	for cap in ("-1", "abc", "1.5", "720p"):
		code, out = dl(box, manifest, cap)
		assert code == 2 and "usage" in out and not box.out.exists(), f"cap {cap}: exit {code}: {out}"
	whole(box, dl(box, manifest, "2"), segments=2)


@both
def cuts_an_image_stub(dl, box):
	manifest = box.film()
	for i, size in enumerate((70, 120, 5000)):
		box.serve(f"/v/360/s{i}.ts", STUB + bytes(size - len(STUB)) + MEDIA[360][i])
	whole(box, dl(box, manifest))


@both
def refuses_pictures(dl, box):
	manifest = box.film()
	for i in range(SEGMENTS):
		box.serve(f"/v/360/s{i}.ts", STUB + bytes(2000))
	refused(box, dl(box, manifest), "segment 1 of 5", "not MPEG-TS")


@both
def reports_a_failed_remux(dl, box):
	box.film()
	box.serve("/v/360/s0.ts", (b"\x47" + bytes(187)) * 50)
	code, out = dl(box, f"{ORIGIN}{box.root}/v/playlist.m3u8", "1")
	assert code == 1 and "failed at the remux" in out, f"exit {code}: {out}"
	assert [p.name for p in box.out.iterdir()] == ["stream.ts"]


@both
def reports_a_stream_without_video(dl, box):
	box.serve("/v/a.ts", AUDIO)
	code, out = dl(box, box.serve("/v/playlist.m3u8", playlist(["a.ts"])))
	assert code == 1 and "failed at the remux" in out, f"exit {code}: {out}"


@both
def keeps_the_ts_without_ffmpeg(dl, box):
	code, out = dl(box, box.film(), env=os.environ | {"PATH": str(box.dir)})
	assert code == 0 and "no ffmpeg" in out, f"exit {code}: {out}"
	assert frames(box.out / "stream.ts") == (360, SEGMENTS * 10)


@both
def takes_any_folder_name(dl, box):
	for name in ("-out", "a b 100%d", "映画-é"):
		box.out = box.dir / name
		whole(box, dl(box, box.film(), "1", folder=name, cwd=box.dir, env=os.environ | {"PYTHONIOENCODING": "cp1252"}), segments=1)


@both
def leaves_stdin_alone(dl, box):
	lines = box.dir / "urls.txt"
	lines.write_text("one\ntwo\n")
	with lines.open("rb", buffering=0) as stdin:
		whole(box, dl(box, box.film(), "1", stdin=stdin), segments=1)
		assert stdin.read() == lines.read_bytes(), "a script or ffmpeg read its caller's input"


@both
def sends_a_referer_and_a_browser_name(dl, box):
	manifest = box.film()
	for path in [p for p in list(ROUTES) if p.startswith(box.root + "/v/")]:
		answer = ROUTES[path]
		wanted = ORIGIN + box.root + dl.referer
		ROUTES[path] = lambda h, answer=answer: answer if h["Referer"] == wanted and h["User-Agent"].startswith("Mozilla") else (403, b"no", {})
	whole(box, dl(box, manifest))


# ---------------------------------------------------------------- videplay


def finds(box, page, manifest):
	code, out = bun("videplay-decrypt.mjs", page)
	assert (code, out.strip()) == (0, manifest), f"exit {code}: {out}"


@case
def decrypts_every_spelling():
	box = Box()
	manifest = "https://c.test/v-master.m3u8/QUJD-_x"
	pox, dp = dp_for(manifest)
	for page in (f"let pox = '{pox}'; let dp = '{dp}';", f'var pox="{pox}",dp="{dp}";'):
		finds(box, box.serve("/embed", page), manifest)
	code, out = bun("m3u8-hunt.mjs", box.serve("/embed", f'var pox="{pox}"'))
	assert code == 0 and "marker> pox" in out, out


@case
def falls_back_to_a_plain_url():
	box = Box()
	manifest = "https://c.test/vod-master.m3u8/QUJD-_x?a=1&b=2"
	for spelling in (manifest, manifest.replace("&", "&amp;"), manifest.replace("/", "\\/")):
		for broken in ("", "let pox = 'noplus'; let dp = 'bm90IGpzb24=';"):
			finds(box, box.serve("/embed", f'<script>{broken} src="{spelling}"; defaultUrl = "/dead/"</script>'), manifest)


@case
def follows_the_click_to_load_player():
	box = Box()
	manifest = box.film()
	pox, dp = dp_for(manifest)
	embed = box.serve("/embed", f"let pox = '{pox}'; let dp = '{dp}';")
	other = b64script("console.log('lazy')")
	for i, page in enumerate((b64script(f'var defaultUrl = "{embed}";'), other + '{"defaultUrl":"/home/"}' + b64script(f"var defaultUrl='{embed[5:]}'"), f'<script>var defaultUrl = "{embed}"</script>')):
		url = box.serve("/film", page)
		finds(box, url, manifest)
		box.out = box.dir / str(i)
		whole(box, bun("videplay-dl.mjs", url, box.out, "1"), segments=1)
		assert dict(HITS)[box.root + "/embed"]["Referer"] == url


@case
def names_the_reason_for_no_manifest():
	box = Box()
	for page, reason in ((box.serve("/a", "no", 403), "HTTP 403"), (box.serve("/b", "let pox = 'x'; let dp = 'y';"), "did not decrypt"), ("http://127.0.0.1:1/", "127.0.0.1:1")):
		code, out = bun("videplay-decrypt.mjs", page)
		assert code == 1 and out.startswith("0 candidates") and reason in out, f"exit {code}: {out}"
		refused(box, bun("videplay-dl.mjs", page, box.out), reason)


# ---------------------------------------------------------------- missav


def packed(payload, base, head):
	"""The packer's own output format: words become numbers in `base`, listed in order of first use."""
	digits = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
	name = lambda n: (name(n // base) if n >= base else "") + digits[n % base]
	words = [f"filler{i}" for i in range(40)] + list(dict.fromkeys(re.findall(r"\w+", payload)))
	body = re.sub(r"\w+", lambda m: name(words.index(m[0])), payload).replace("\\", "\\\\").replace("'", "\\'")
	return f"<script>eval(function(p,a,c,k,e,d){{{head}return p}}('{body}',{base},{len(words)},'{'|'.join(words)}'.split('|'),0,{{}}))</script>"


SHORT = r"while(c--)if(k[c])p=p.replace(new RegExp('\\b'+c.toString(a)+'\\b','g'),k[c]);"
LONG = r"e=function(c){return(c<a?'':e(parseInt(c/a)))+((c=c%a)>35?String.fromCharCode(c+29):c.toString(36))};if(!''.replace(/^/,String)){while(c--)d[e(c)]=k[c]||e(c);k=[function(e){return d[e]}];e=function(){return'\\w+'};c=1};while(c--)if(k[c])p=p.replace(new RegExp('\\b'+e(c)+'\\b','g'),k[c]);"


@case
def unpacks_a_packed_script():
	for base, head, size in ((10, SHORT, 0), (36, SHORT, 0), (36, LONG, 0), (62, LONG, 0), (62, LONG, 5000)):
		box = Box()
		manifest = box.film()
		wrong = box.film((180,), "/11111111-1111-4111-8111-111111111111")
		script = packed(f"var player='{'x ' * size}'; source='{manifest}'; it='works'", base, head)
		page = box.serve("/page", f'<a href="/x/11111111-1111-4111-8111-111111111111">related</a>{script}')
		whole(box, missav(page, box.out, "1", cdn=wrong.split("/11111111")[0]), segments=1)


@case
def an_unrelated_packed_script_does_no_harm():
	box = Box()
	page = box.serve("/page", packed("ad('x')", 36, SHORT) + f'<script>s="{box.film()}"</script>')
	whole(box, missav(page, box.out))


@case
def tries_the_next_address_when_one_fails():
	box = Box()
	manifest = box.film(folder="/other").replace("playlist", "master")
	ROUTES[box.root + "/other/master.m3u8"] = ROUTES[box.root + "/other/playlist.m3u8"]
	encrypted = box.serve("/aes/playlist.m3u8", playlist(["a.ts"], '#EXT-X-KEY:METHOD=AES-128,URI="k"'))
	page = box.serve("/page", f'"https://[cdn]/playlist.m3u8" "{encrypted}" a="{ORIGIN}{box.root}/dead/playlist.m3u8" b="{ORIGIN}{box.root}/other/360/index.m3u8" c="{manifest}"')
	code, out = missav(page, box.out)
	assert f"manifest: {manifest}" in out and "guess: from an address" in out, out
	whole(box, (code, out))


@case
def guesses_from_uuids_and_says_so():
	box = Box()
	dead, live = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
	box.film(folder=f"/{live}")
	advert = box.film((180,), "/advert").replace("playlist", "advert")
	ROUTES[box.root + "/advert/advert.m3u8"] = ROUTES[box.root + "/advert/playlist.m3u8"]
	page = box.serve("/page", f"<a>{dead}</a>" * 20 + live.upper() + f' "{advert}"')
	code, out = missav(page, box.out, cdn=ORIGIN + box.root)
	whole(box, (code, out))
	assert "guess: from an id" in out, out
	assert len(box.hits(dead)) == 1, "each uuid is tried once"
	box.out = box.dir / "gone"
	refused(box, missav(box.serve("/gone", live, 404), box.out, cdn=ORIGIN + box.root), "HTTP 404")


@case
def reads_an_escaped_address():
	for escape in (str, lambda u: u.replace("&", "&amp;"), lambda u: u.replace("/", "\\/").replace("&", "\\u0026")):
		box = Box()
		box.film()
		ROUTES[box.root + "/v/playlist.m3u8?a=1&timestamp=2"] = ROUTES[box.root + "/v/playlist.m3u8"]
		page = box.serve("/page", f"<code>{escape(f'{ORIGIN}{box.root}/v/playlist.m3u8?a=1&timestamp=2')}</code>")
		whole(box, missav(page, box.out))


@case
def picks_the_height_that_was_asked_for():
	for asked in ("360p", "360", "640x360"):
		box = Box()
		whole(box, missav(box.serve("/page", f'"{box.film((540, 360, 180), "/1360p")}"'), box.out, "", asked))
	box = Box()
	page = box.serve("/page", f'"{box.film((540, 180))}"')
	refused(box, missav(page, box.out, "0", "720p"), "180p, 540p")
	master = ROUTES[box.root + "/v/playlist.m3u8"][1]
	box.serve("/v/playlist.m3u8", master.replace(b"x180", b"x178").replace(b"/180/index.m3u8", b"/180/index.m3u8?q=180p"))
	ROUTES[box.root + "/v/180/index.m3u8?q=180p"] = ROUTES[box.root + "/v/180/index.m3u8"]
	whole(box, missav(page, box.out, "0", "180p"), 180)


@case
def reads_a_big_page_quickly():
	box = Box()
	blob = "/" * 200_000 + base64.b64encode(bytes(range(256)) * 4000).decode()
	page = box.serve("/page", f'<img src="data:image/png;base64,{blob}"><script>s="{box.film()[5:]}"</script>')
	began = time.monotonic()
	whole(box, missav(page, box.out, "1"), segments=1)
	assert bun("m3u8-hunt.mjs", page)[0] == 0
	assert time.monotonic() - began < 20, "a pattern backtracks over inline base64"


@case
def takes_a_page_address_in_any_script():
	box = Box()
	page = box.serve("/%E6%98%A0%E7%94%BB", f'"{box.film()}"')
	whole(box, missav(page.replace("%E6%98%A0%E7%94%BB", "映画") + "#top", box.out))


# ---------------------------------------------------------------- hunt


def hunt(page, status=200, **headers):
	box = Box()
	code, out = bun("m3u8-hunt.mjs", box.serve("/d/page", page, status, **headers))
	return code, [line.replace(ORIGIN, "") for line in out.splitlines()]


@case
def hunt_prints_whole_urls():
	for page, url in {
		'"https://c.test/a.m3u8?t=1&e=2"': "https://c.test/a.m3u8?t=1&e=2",
		'"https://c.test/a.m3u8?t=1&amp;e=2"': "https://c.test/a.m3u8?t=1&e=2",
		r'"https:\/\/c.test\/a.m3u8?t=1\u0026e=2"': "https://c.test/a.m3u8?t=1&e=2",
		'"https://c.test/v-master.m3u8/ab-cd_ef=="': "https://c.test/v-master.m3u8/ab-cd_ef==",
		'"https://c.test/film.mp4/master.m3u8"': "https://c.test/film.mp4/master.m3u8",
		'"https://c.test/,720,480,.mp4.urlset/index-v1.m3u8"': "https://c.test/,720,480,.mp4.urlset/index-v1.m3u8",
		'"HTTPS://c.test/A.M3U8"': "https://c.test/A.M3U8",
		"<p>https://c.test/a.mp4</p>": "https://c.test/a.mp4",
		"See https://c.test/a.mp4.": "https://c.test/a.mp4",
		'"https://c.test/a.m3u8&expires=1"': "https://c.test/a.m3u8&expires=1",
		'"https://c.test/a.m3u8%3Ftoken=1"': "https://c.test/a.m3u8%3Ftoken=1",
		'"https://c.test/a.mp4;x=1"': "https://c.test/a.mp4;x=1",
		'"https://c.test/a.mp4_720"': "https://c.test/a.mp4_720",
		'"https://c.test/a.m3u8/eyJhbGci.eyJz.SflK"': "https://c.test/a.m3u8/eyJhbGci.eyJz.SflK",
		'"https://c.test/dl.php?f=movie.mp4&k=1"': "https://c.test/dl.php?f=movie.mp4&k=1",
		'<base href="https://c.test/x/">"b.m3u8"': "https://c.test/x/b.m3u8",
		'"//c.test/a.mpd"': "http://c.test/a.mpd",
		'"https://p.test/play?file=https%3A%2F%2Fc.test%2Fa.m3u8"': "https://c.test/a.m3u8",
	}.items():
		assert hunt(page) == (0, [url]), f"{page}: {hunt(page)}"
	for between in (",[720p]", ",", ";", "|"):
		code, lines = hunt(f'"[360p]https://c.test/1.mp4{between}https://c.test/2.mp4"')
		assert lines == ["https://c.test/1.mp4", "https://c.test/2.mp4"], lines
	code, lines = hunt('"/hls/a.m3u8" "b.m3u8"')
	assert [re.sub(r"^/\d+", "", line) for line in lines] == ["/hls/a.m3u8", "/d/b.m3u8"], lines


@case
def hunt_ignores_what_only_looks_like_media():
	for page in ("https://c.test/film.mp4.jpg", "https://c.test/film.mp4/1.jpg", '<video src="blob:https://c.test/1">', "https://www.mpdistribution.test/", 'if (u.endsWith(".mp4")) e.mp4()'):
		assert hunt(page) == (1, ["0 candidates"]), f"{page}: {hunt(page)}"


@case
def hunt_prints_frames_and_players():
	code, lines = hunt('<iframe data-lazy-src="//p.test/e/1?a=1&amp;b=2" src="about:blank"></iframe><video src=/v/1><source src=\'https://c.test/a.mp4\'>')
	assert code == 0 and lines[:2] == ["https://c.test/a.mp4", "iframe> http://p.test/e/1?a=1&b=2"] and lines[2:] == ["video> /v/1"], lines
	code, lines = hunt(r'<script>d.write("<iframe src=\"https:\/\/p.test\/e\/2\">")</script>')
	assert lines == ["iframe> https://p.test/e/2"], lines


@case
def hunt_reads_base64_scripts():
	js = f"/* {'x' * 400} */ var defaultUrl = '/e/9'; var o = \"https:\\/\\/c.test\\/a.m3u8\";"
	for kind in ("text/javascript", "text/javascript;charset=utf-8", "application/javascript"):
		code, lines = hunt(b64script(js).replace("text/javascript", kind))
		assert code == 0 and lines[:3] == ["https://c.test/a.m3u8", "embed> /e/9", "b64> https://c.test/a.m3u8"], lines
		assert lines[3].startswith("b64js> ") and "characters cut" in lines[3], lines


@case
def hunt_tells_a_block_from_a_page():
	script = '<script src="/cdn-cgi/challenge-platform/scripts/jsd/main.js"></script>'
	assert hunt(f'{script}<iframe src="https://p.test/e/1">') == (0, ["iframe> https://p.test/e/1"])
	code, lines = hunt("<title>Just a moment...</title> jwplayer(", 403)
	assert code == 1 and lines[0] == "BLOCKED: HTTP 403, Cloudflare challenge", lines
	assert hunt("no", 403) == (1, ["BLOCKED: HTTP 403"])
	assert hunt("no", 404) == (1, ["HTTP 404"])
	assert hunt("nothing here") == (1, ["0 candidates"])


@case
def hunt_reads_a_saved_page():
	box = Box()
	for name in ("a b#1.html", "100%.html", "a%20b.html", "é.html"):
		file = box.dir / name
		file.write_text('"https://c.test/a.m3u8"', encoding="utf-16" if name[0] == "é" else "utf-8")
		for address in (str(file), "file:///" + file.as_posix().lstrip("/"), file.as_uri()):
			code, out = bun("m3u8-hunt.mjs", address)
			assert (code, out.strip()) == (0, "https://c.test/a.m3u8"), f"{address}: {out}"
	code, out = bun("m3u8-hunt.mjs", box.dir / "none.html")
	assert code == 1 and "none.html" in out, out


@case
def asks_for_missing_arguments():
	for script in ("m3u8-hunt.mjs", "videplay-decrypt.mjs", "videplay-dl.mjs"):
		code, out = bun(script)
		assert code == 2 and out.startswith("usage"), f"{script}: exit {code}: {out}"
	for args in ((), ("https://x.test/",), ("https://x.test/", "new", "720p")):
		code, out = missav(*args)
		assert code == 2 and out.startswith("usage"), f"{args}: exit {code}: {out}"


def ffmpeg(*args):
	subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-y", *args], check=True)


def make_media():
	media = {}
	for h in HEIGHTS:
		folder = TMP / f"media{h}"
		folder.mkdir()
		ffmpeg("-f", "lavfi", "-i", f"testsrc=size={h * 16 // 9}x{h}:rate=10", "-f", "lavfi", "-i", "sine", "-t", str(SEGMENTS), "-c:v", "mpeg2video", "-g", "10", "-c:a", "aac", "-f", "segment", "-segment_time", "1", str(folder / "%d.ts"))
		media[h] = [(folder / f"{i}.ts").read_bytes() for i in range(SEGMENTS)]
	audio = TMP / "audio.ts"
	ffmpeg("-f", "lavfi", "-i", "sine", "-t", "1", "-c:a", "aac", str(audio))
	return media, audio.read_bytes()


threading.Thread(target=SERVER.serve_forever, daemon=True).start()
sys.stdout.reconfigure(encoding="utf-8")
MEDIA, AUDIO = make_media()


def verdict(_, fn):
	try:
		fn()
		return ""
	except Exception as e:  # noqa: BLE001 - a case fails on any error
		return f"{type(e).__name__}: {str(e)[:600]}"


chosen = [c for c in CASES if "".join(sys.argv[1:2]) in c[0]]
failed = []
with ThreadPoolExecutor(max_workers=os.cpu_count()) as pool:
	for (name, _), why in zip(chosen, pool.map(lambda c: verdict(*c), chosen), strict=True):
		print(f"FAIL {name}: {why}" if why else f"PASS {name}")
		if why:
			failed.append(name)
SERVER.shutdown()
with contextlib.suppress(OSError):
	shutil.rmtree(TMP)
print(json.dumps({"passed": len(chosen) - len(failed), "failed": failed}))
raise SystemExit(bool(failed) or not chosen)
