"""The check bar of the scripts here: `uv run selfcheck.py [name part]`, after `uv pip install requests paramiko`.

The apps are stand-ins on local ports, with made-up configs, keys and torrents in a temp folder, so nothing real is
read or changed. Runs on Windows; the cases marked `windows` are left out elsewhere.
"""

import contextlib
import hashlib
import io
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import zipfile
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

WORLD = tempfile.TemporaryDirectory(prefix="arr check ", ignore_cleanup_errors=True)
ROOT = Path(WORLD.name).resolve()  # the runner's temp folder is a short 8.3 path
REAL = dict(os.environ)
for name, folder in {"ProgramData": "pd", "APPDATA": "ad", "LOCALAPPDATA": "la", "USERPROFILE": "home", "HOME": "home", "ProgramFiles": "pf"}.items():
	(ROOT / folder).mkdir(exist_ok=True)
	os.environ[name] = str(ROOT / folder)
sys.dont_write_bytecode = True
import arr_scripts as arr
import backup_arr_stack as backup
import emby_log
import paramiko
import qbt_remote_add as remote
import verify_category_wiring as wiring

HERE = Path(__file__).parent
WINDOWS = sys.platform == "win32"
KEYS = {app: hashlib.md5(app.encode()).hexdigest() for app in ("Sonarr", "Radarr", "Prowlarr", "SABnzbd", "Bazarr", "Emby")}
CASES = []


def case(fn):
	CASES.append((fn.__name__, fn))
	return fn


def windows(fn):
	return case(fn) if WINDOWS else fn


@contextlib.contextmanager
def patched(target, **values):
	old = {k: getattr(target, k) for k in values}
	for k, v in values.items():
		setattr(target, k, v)
	try:
		yield
	finally:
		for k, v in old.items():
			setattr(target, k, v)


def raises(call, *words, never=()):
	"""The message of the error that `call` must raise, which holds each of `words`."""
	try:
		result = call()
	except Exception as error:
		text = str(error)
		assert all(w in text for w in words), f"{words} not all in: {text}"
		trace = "".join(traceback.format_exception(error))
		assert not any(w in trace for w in never), f"leaked: {trace}"
		return text
	raise AssertionError(f"no error, but {result!r}")


class App:
	"""A stand-in app on a free local port. `answer(method, path, query, headers, body)` gives (status, data)."""

	def __init__(self, answer):
		class Handler(BaseHTTPRequestHandler):
			protocol_version = "HTTP/1.1"

			def handle_any(self):
				url = urlsplit(self.path)
				body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
				query = {k: v[0] for k, v in parse_qs(url.query, keep_blank_values=True).items()}
				status, data = answer(self.command, url.path, query, self.headers, body)
				raw = data.encode() if isinstance(data, str) else json.dumps(data).encode()
				self.send_response(status)
				self.send_header("Content-Length", str(len(raw)))
				self.end_headers()
				self.wfile.write(raw)

			do_GET = do_POST = do_PUT = handle_any

			def log_message(self, *args):
				pass

		self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
		self.server.daemon_threads = True
		self.port = self.server.server_address[1]
		threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()

	def __enter__(self):
		return self

	def __exit__(self, *_):
		self.server.shutdown()
		self.server.server_close()


def write(path, text, **kwargs):
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_text(text, encoding="utf-8", **kwargs)
	return path


# Servarr: Sonarr, Radarr and Prowlarr


def client(name, implementation, **fields):
	return {"name": name, "implementation": implementation, "implementationName": implementation, "enable": True, "fields": [{"name": k, "value": v} for k, v in fields.items()]}


@contextlib.contextmanager
def servarr(app, clients=(), backup_ends="completed", makes=True, damaged=False, root=""):
	"""One Servarr app, whose backup `makes` a zip or only says so. Yields its state: `clients`, and the `saved` bodies of POST and PUT."""
	state = {"clients": [dict(c, id=i) for i, c in enumerate(clients, 1)], "saved": []}
	folder = arr.PROGRAMDATA / app
	category = {"Sonarr": "tvCategory", "Radarr": "movieCategory", "Prowlarr": "category"}[app]
	template = [{"name": "host", "value": "localhost"}, {"name": "port", "value": 1}, {"name": "apiKey"}, {"name": category, "value": "x"}]
	schema = [{"implementation": i, "implementationName": i, "configContract": f"{i}Settings", "protocol": "usenet", "priority": 1, "removeCompletedDownloads": True, "removeFailedDownloads": True, "fields": template, "tags": []} for i in ("Sabnzbd", "QBittorrent")]

	def answer(method, path, query, headers, body):
		if headers.get("X-Api-Key") != KEYS[app]:
			return 401, {"error": "Unauthorized"}
		route = path.removeprefix(f"{root}/api/{arr.ARR_API_VER[app]}/")
		if route == path:
			return 404, "not found"
		match method, route.split("/"):
			case "GET", ["downloadclient"]:
				return 200, state["clients"]
			case "GET", ["downloadclient", "schema"]:
				return 200, schema
			case "GET", ["downloadclient", number]:
				return 200, state["clients"][int(number) - 1]
			case (("POST" | "PUT"), ["downloadclient", *_]):
				sent = json.loads(body)
				if any(c["name"] == sent["name"] for c in state["clients"]) and method == "POST":
					return 400, [{"propertyName": "Name", "errorMessage": "Should be unique"}]
				state["saved"].append(sent)
				return 201, sent
			case "GET", ["config", "host"]:
				return 200, {"backupFolder": "Backups"}
			case "POST", ["command"]:
				if backup_ends == "completed" and makes:
					made = folder / "Backups" / "manual" / f"{app.lower()}_backup_{time.time_ns()}.zip"
					made.parent.mkdir(parents=True, exist_ok=True)
					with zipfile.ZipFile(made, "w") as zf:
						zf.writestr("config.xml", app)
					if damaged:
						made.write_bytes(made.read_bytes().replace(app.encode(), b"?" * len(app)))
				return 201, {"id": 7}
			case "GET", ["command", "7"]:
				return 200, {"status": backup_ends}
		return 404, "not found"

	with App(answer) as served:
		write(folder / "config.xml", f"<Config><BindAddress>*</BindAddress><Port>{served.port}</Port><UrlBase>{root}</UrlBase><ApiKey>{KEYS[app]}</ApiKey></Config>")
		yield state


@case
def a_download_client_is_posted_whole_with_every_value_set():
	with servarr("Sonarr") as state:
		arr.add_arr_download_client("Sonarr", "sabnzbd", "localhost", 8080, "k" * 32, "tv")
		(sent,) = state["saved"]
		assert {f["name"]: f.get("value") for f in sent["fields"]} == {"host": "localhost", "port": 8080, "apiKey": "k" * 32, "tvCategory": "tv"}
		assert sent["removeCompletedDownloads"] and sent["enable"] and sent["configContract"] == "SabnzbdSettings"
		raises(lambda: arr.add_arr_download_client("Sonarr", "Nope", "h", 1, None, "tv"), "Nope", "QBittorrent")


@case
def an_app_with_a_url_base_is_called_under_it():
	with servarr("Radarr", root="/films") as state:
		arr.add_arr_download_client("Radarr", "QBittorrent", "localhost", 1, None, "movies")
		assert state["saved"]


@case
def a_refusal_shows_the_apps_own_words():
	with servarr("Sonarr", [client("Sabnzbd", "Sabnzbd")]):
		raises(lambda: arr.add_arr_download_client("Sonarr", "Sabnzbd", "h", 1, None, "tv"), "HTTP 400", "Should be unique")


@case
def the_prowlarr_map_is_replaced_and_doubled_fields_are_merged():
	doubled = client("SAB", "Sabnzbd", category="old")
	doubled["fields"].append({"name": "category", "value": "older"})
	with servarr("Prowlarr", [doubled]) as state:
		arr.set_prowlarr_category_map(1, {"tv": [5000]}, default_category="general")
		(sent,) = state["saved"]
		assert sent["categories"] == [{"clientCategory": "tv", "categories": [5000]}]
		assert sent["fields"] == [{"name": "category", "value": "general"}]


@case
def a_missing_field_is_an_error():
	raises(lambda: arr.set_arr_field_value([{"name": "host"}], "tvCategory", "tv"), "tvCategory", "host")


@case
def the_address_to_call_follows_the_bind():
	for bind, call in {"*": "127.0.0.1", "": "127.0.0.1", "0.0.0.0": "127.0.0.1", "::": "127.0.0.1", "[::]": "127.0.0.1", "192.0.2.7": "192.0.2.7", "2001:db8::7": "[2001:db8::7]"}.items():
		assert arr._call_address(bind) == call, bind


@case
def a_key_comes_from_the_secrets_file_first():
	env = write(Path.home() / ".secrets" / "sonarr.env", "\ufeff# note\nSONARR_API_KEY=from=file\n")
	try:
		assert arr.get_arr_api_key("Sonarr") == "from=file"
	finally:
		env.unlink()
	write(arr.PROGRAMDATA / "Sonarr" / "config.xml", "<Config><Port>1</Port></Config>")
	raises(lambda: arr.get_arr_api_key("Sonarr"), "no API key for Sonarr")


# SABnzbd


@contextlib.contextmanager
def sabnzbd(categories=("*", "tv", "movies"), backup_works=True):
	state = {c: "" for c in categories}

	def answer(method, path, query, headers, body):
		if query.get("apikey") != KEYS["SABnzbd"]:
			return 403, f"API Key Incorrect: {query.get('apikey')}"
		match query.get("mode"), query.get("name"):
			case "get_config", _:
				return 200, {"config": {"categories": [{"name": k, "dir": v} for k, v in state.items()]}}
			case "set_config", _:
				state[query["keyword"].lower()] = query["dir"]
				return 200, {"config": {}}
			case "del_config", _:
				return 200, {"status": state.pop(query["keyword"], None) is not None}
			case "history", _:
				slot = {"name": "Some.Show.S01", "category": "tv", "status": "Completed", "storage": "s", "path": "p", "fail_message": "", "bytes": 1}
				return 200, {"history": {"slots": [slot, slot | {"name": "Other"}]}}
			case "config", "create_backup":
				made = ROOT / "sab backup.zip"
				if backup_works:
					with zipfile.ZipFile(made, "w") as zf:
						zf.writestr("sabnzbd.ini", "x")
				return 200, {"value": {"result": backup_works, "message": str(made) if backup_works else False}}
		return 200, {"status": False, "error": "not implemented"}

	with App(answer) as served:
		ini = f'__version__ = 19\n[misc]\nhost = 127.0.0.1\nport = {served.port}\nusername = ""\napi_key = {KEYS["SABnzbd"]}\n[servers]\n[[news]]\nhost = news.example\nport = 563\n'
		write(arr.LOCALAPPDATA / "sabnzbd" / "sabnzbd.ini", ini)
		yield state


@case
def sab_categories_are_set_and_removed():
	with sabnzbd() as state:
		arr.set_sab_category_dir("Music", "My Music")
		assert state["music"] == "My Music"
		arr.remove_sab_category("Music")
		assert "music" not in state
		assert [j["name"] for j in arr.find_arr_job("some.show")] == ["Some.Show.S01"]


@case
def a_sab_error_is_raised_and_never_shows_the_key():
	key = KEYS["SABnzbd"]
	with sabnzbd():
		raises(lambda: arr.sab_api(mode="set_cat"), "not implemented", never=[key])
		raises(lambda: arr.sab_api(mode="queue", apikey="0" * 32), "403", "API Key Incorrect", never=["0" * 32])
	raises(lambda: arr.sab_api(mode="queue"), "is the app running", never=[key])


@case
def the_sab_ini_follows_the_service():
	import types

	for value, line, want in (
		("ImagePath", r'"C:\Program Files\SABnzbd\SABnzbd.exe" -f C:\Users\A B\sab\sabnzbd.ini', r"C:\Users\A B\sab\sabnzbd.ini"),
		("ImagePath", r'"C:\x\SABnzbd.exe" -f "D:\s a\sabnzbd.ini" -b 0', r"D:\s a\sabnzbd.ini"),
		("CommandLine", ["-f", r"D:\s\sabnzbd.ini"], r"D:\s\sabnzbd.ini"),
		("ImagePath", r'"C:\x\SABnzbd.exe"', None),
	):

		def query(_, name, value=value, line=line):
			if name != value:
				raise OSError
			return line, 1

		fake = types.SimpleNamespace(OpenKey=lambda *_: contextlib.nullcontext(), QueryValueEx=query, HKEY_LOCAL_MACHINE=0)
		real = sys.modules.get("winreg")
		sys.modules["winreg"] = fake
		try:
			with patched(sys, platform="win32"):
				got = arr.sab_ini()
		finally:
			sys.modules.pop("winreg")
			if real:
				sys.modules["winreg"] = real
		assert got == (Path(want) if want else arr.LOCALAPPDATA / "sabnzbd" / "sabnzbd.ini"), (line, got)


# qBittorrent


def bencode(o):
	if isinstance(o, int):
		return b"i%de" % o
	if isinstance(o, str):
		o = o.encode()
	if isinstance(o, bytes):
		return b"%d:%s" % (len(o), o)
	if isinstance(o, list):
		return b"l" + b"".join(map(bencode, o)) + b"e"
	return b"d" + b"".join(bencode(k) + bencode(o[k]) for k in sorted(o)) + b"e"


def torrents(folder, count, v2=False):
	"""Torrent files with awkward names, whose outer dict holds a decoy `info` string before the real one."""
	folder.mkdir(parents=True, exist_ok=True)
	files = []
	for i in range(count):
		info = {"length": 9, "name": f"{folder.name} {i}", "piece length": 16384, "pieces": b"4:info" + bytes(14)} | ({"meta version": 2} if v2 else {})
		files.append(folder / f"ünï, {i}; (x).torrent")
		files[-1].write_bytes(bencode({"announce": "http://t.example/4:info", "comment": "info", "info": info}))
	return files


@contextlib.contextmanager
def qbittorrent(refuse=(), categories=("tv",), layout="new"):
	"""qBittorrent as of WebAPI 2.14: 409 when nothing was added, and a Host header with a foreign port is refused."""
	state = {"torrents": {}, "forms": [], "categories": {c: {"savePath": ""} for c in categories}}

	def answer(method, path, query, headers, body):
		if urlsplit("//" + headers["Host"]).port != served.port:
			return 401, "Unauthorized"
		form = {k: v[0] for k, v in parse_qs(body.decode("latin-1")).items()} if "urlencoded" in (headers.get("Content-Type") or "") else {}
		match path.removeprefix("/api/v2/torrents/"):
			case "info":
				return 200, list(state["torrents"].values())
			case "categories":
				return 200, state["categories"]
			case ("createCategory" | "editCategory") as action:
				if (form["category"] in state["categories"]) != (action == "editCategory"):
					return 409, "Unable to do that"
				state["categories"][form["category"]] = {"savePath": form["savePath"]}
				return 200, ""
			case "add":
				message = BytesParser().parsebytes(b"Content-Type: " + headers["Content-Type"].encode() + b"\r\n\r\n" + body)
				parts = [(p.get_param("name", header="content-disposition"), p.get_filename(), p.get_payload(decode=True)) for p in message.get_payload()]
				state["forms"].append({k: v.decode() for k, name, v in parts if not name})
				added = 0
				for _, name, raw in parts:
					if not name:
						continue
					info = arr._info_dict(raw)
					v1, v2 = hashlib.sha1(info).hexdigest(), hashlib.sha256(info).hexdigest() if b"12:meta version" in info else ""
					best = v2[:40] or v1
					if best in state["torrents"] or any(r in raw.decode("latin-1") for r in refuse):
						continue
					state["torrents"][best] = {"hash": best, "infohash_v1": v1, "infohash_v2": v2}
					added += 1
				return (200, {"success_count": added}) if added else (409, "Conflict")
		return 404, "not found"

	with App(answer) as served:
		state["port"] = served.port
		lines = f"[Preferences]\nWebUI\\Port={served.port}\nWebUI\\Address=*\n" if layout == "old" else f"[LegalNotice]\nAccepted=true\n[WebUI]\nAddress=127.0.0.1\nPort={served.port}\nUsername=ünï\n[Other]\nPort=1\n"
		write(arr.APPDATA / "qBittorrent" / "qBittorrent.ini", lines)
		yield state


@case
def torrents_are_added_once_and_only_when_listed():
	with qbittorrent() as state:
		files = torrents(ROOT / "many", 30)
		assert arr.add_qbt_torrents(files[:4], category="tv", save_path="D:/tv", stopped=True) == (4, 0, 4)
		assert state["forms"][0] == {"category": "tv", "savepath": "D:/tv", "stopped": "true", "paused": "true"}
		assert arr.add_qbt_torrents([*files, files[9]]) == (26, 5, 30)
		assert len(state["forms"]) == 3, "26 files go in two uploads"
		assert arr.add_qbt_torrents(files) == (0, 30, 30)


@case
def a_v2_torrent_is_known_by_its_short_hash():
	with qbittorrent():
		files = torrents(ROOT / "v2", 2, v2=True)
		assert arr.add_qbt_torrents(files) == (2, 0, 2)
		assert arr.add_qbt_torrents(files) == (0, 2, 2)


@case
def a_torrent_that_did_not_land_is_named():
	with qbittorrent(refuse=["bad 1"]), patched(arr.time, sleep=lambda _: None):
		files = torrents(ROOT / "bad", 3)
		text = raises(lambda: arr.add_qbt_torrents(files), "added 2", files[1].name)
		assert files[0].name not in text
		text = raises(lambda: arr.add_qbt_torrents(files), "added 0", "HTTP 409")


@case
def a_file_that_is_no_torrent_stops_the_upload():
	with qbittorrent() as state:
		for name, raw in {"page": b"<html>", "empty": b"", "cut": b"d4:info5:ab", "backwards": b"d-3:xxe"}.items():
			page = ROOT / f"{name}.torrent"
			page.write_bytes(raw)
			raises(lambda page=page: arr.add_qbt_torrents([*torrents(ROOT / "ok", 1), page]), page.name, "nothing was sent")
		assert not state["torrents"]


@case
def a_qbt_category_is_made_or_changed():
	for layout in ("new", "old"):
		with qbittorrent(layout=layout) as state:
			arr.set_qbt_category_dir("tv", "D:/tv")
			arr.set_qbt_category_dir("music", "D:/music")
			assert state["categories"] == {"tv": {"savePath": "D:/tv"}, "music": {"savePath": "D:/music"}}


# qBittorrent over SSH


@contextlib.contextmanager
def ssh_box(forwards=True):
	"""An SSH server that only forwards ports, and the ~/.ssh that reaches it as `box`."""
	host_key, user_key = paramiko.ECDSAKey.generate(), paramiko.ECDSAKey.generate()
	where = {}

	class Rules(paramiko.ServerInterface):
		def check_auth_publickey(self, username, key):
			return paramiko.AUTH_SUCCESSFUL if (username, key) == ("me", user_key) else paramiko.AUTH_FAILED

		def get_allowed_auths(self, username):
			return "publickey"

		def check_channel_direct_tcpip_request(self, chanid, origin, destination):
			where[chanid] = destination
			return paramiko.OPEN_SUCCEEDED if forwards else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

	def forward(channel):
		with channel, socket.create_connection(where[channel.get_id()]) as target:
			threading.Thread(target=remote.pump, args=(channel, target), daemon=True).start()
			remote.pump(target, channel)

	def serve(connection):
		transport = paramiko.Transport(connection)
		transport.add_server_key(host_key)
		with contextlib.suppress(paramiko.SSHException, EOFError, OSError):
			transport.start_server(server=Rules())
		while transport.is_active():
			if channel := transport.accept(0.2):
				threading.Thread(target=forward, args=(channel,), daemon=True).start()

	listener = socket.create_server(("127.0.0.1", 0))

	def listen():
		with contextlib.suppress(OSError):
			while True:
				threading.Thread(target=serve, args=(listener.accept()[0],), daemon=True).start()

	threading.Thread(target=listen, daemon=True).start()
	port, ssh = listener.getsockname()[1], Path.home() / ".ssh"
	ssh.mkdir(exist_ok=True)
	user_key.write_private_key_file(str(ssh / "box key"))
	write(ssh / "config", f'Host box\n  HostName 127.0.0.1\n  Port {port}\n  User me\n  IdentityFile "~/.ssh/box key"\nHost jump\n  HostName 127.0.0.1\n  ProxyJump box\n')
	write(ssh / "known_hosts", f"[127.0.0.1]:{port} {host_key.get_name()} {host_key.get_base64()}\n")
	try:
		yield ssh
	finally:
		listener.close()


def run_remote(*args):
	with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
		code = remote.main([str(a) for a in args])
	return code, out.getvalue() + err.getvalue()


@case
def torrents_reach_a_box_through_the_tunnel():
	with qbittorrent() as state, ssh_box():
		files = torrents(ROOT / "far", 27)
		code, text = run_remote("box", files[0].parent, state["port"])
		assert code == 0 and "added 27, skipped 0" in text and len(state["torrents"]) == 27, text
		code, text = run_remote("box", files[0].parent, state["port"])
		assert code == 0 and "added 0, skipped 27" in text, text


@case
def an_unknown_or_changed_host_key_is_refused():
	with qbittorrent() as state, ssh_box() as ssh:
		folder = torrents(ROOT / "refused", 1)[0].parent
		known = (ssh / "known_hosts").read_text(encoding="utf-8")
		stranger = paramiko.ECDSAKey.generate().get_base64()
		write(ssh / "known_hosts", " ".join([*known.split()[:2], stranger]) + "\n")
		code, text = run_remote("box", folder, state["port"])
		assert code == 1 and "has CHANGED" in text, text
		write(ssh / "known_hosts", "")
		code, text = run_remote("box", folder, state["port"])
		assert code == 1 and "--trust" in text, text
		(ssh / "known_hosts").unlink()
		code, text = run_remote("box", folder, state["port"])
		assert code == 1 and "--trust" in text, text
		assert not state["torrents"]


@case
def a_box_that_cannot_be_used_ends_with_a_reason():
	folder = torrents(ROOT / "stuck", 1)[0].parent
	with qbittorrent() as state, ssh_box(forwards=False) as ssh:
		code, text = run_remote("box", folder, state["port"])
		assert code == 1 and "did not open" in text, text
		code, text = run_remote("jump", folder, state["port"])
		assert code == 1 and "proxyjump" in text, text
		paramiko.ECDSAKey.generate().write_private_key_file(str(ssh / "box key"))
		code, text = run_remote("box", folder, state["port"])
		assert code == 1 and "refused for user me" in text, text
	assert run_remote("box", ROOT / "pd", 1)[0] == 1
	assert run_remote("box")[0] == 2


# The category chain


@contextlib.contextmanager
def chain(sonarr=("tv", "tv"), radarr=("movies", "movies"), mapped=("tv", "movies"), sab=("*", "tv", "movies"), qbt=("tv", "movies"), prowlarr=("Sabnzbd", "QBittorrent")):
	"""The whole stack; `sonarr` and `radarr` are the categories sent to SABnzbd and qBittorrent."""
	maps = [{"clientCategory": c, "categories": [1]} for c in mapped]
	with (
		servarr("Sonarr", [client("Usenet", "Sabnzbd", tvCategory=sonarr[0]), client("Torrents", "QBittorrent", tvCategory=sonarr[1])]),
		servarr("Radarr", [client("Usenet", "Sabnzbd", movieCategory=radarr[0]), client("Torrents", "QBittorrent", movieCategory=radarr[1])]),
		servarr("Prowlarr", [client(i, i) | {"categories": maps} for i in prowlarr]),
		sabnzbd(sab),
		qbittorrent(categories=qbt),
	):
		yield


@case
def a_chain_that_fits_has_no_problems():
	with chain():
		assert wiring.check()[0] == []


@case
def each_break_in_the_chain_is_found():
	for broken, words in (
		({"sonarr": ("TV", "tv")}, ["Sonarr 'Usenet' sends 'TV'"]),
		({"sonarr": ("tv", "shows")}, ["Sonarr 'Torrents' sends 'shows'"]),
		({"radarr": ("", "movies")}, ["Radarr 'Usenet' sends no category"]),
		({"mapped": ("tv",)}, ["no Prowlarr Sabnzbd client maps to", "Radarr"]),
		({"qbt": ("tv",)}, ["QBittorrent does not have"]),
		({"prowlarr": ("Sabnzbd",)}, ["Prowlarr has no enabled QBittorrent client"]),
	):
		with chain(**broken):
			text = "\n".join(wiring.check()[0])
			assert all(w in text for w in words), (broken, text)


@case
def an_app_that_is_down_is_not_a_pass():
	with chain():
		write(arr.APPDATA / "qBittorrent" / "qBittorrent.ini", "[WebUI]\nPort=1\n")
		problems, seen = wiring.check()
		assert len(seen) == 4 and len(problems) == 1 and "not checked: QBittorrent" in problems[0], problems
		write(arr.PROGRAMDATA / "Sonarr" / "config.xml", "<Config>")
		problems, seen = wiring.check()
		assert len(seen) == 2 and any("Sonarr" in p and "damaged" in p for p in problems), problems


# Backup


def stack_backup(**down):
	"""Back up into a made-up Drive with every app served, except those in `down`."""
	configs = ROOT / "drive"
	configs.mkdir(exist_ok=True)
	with (
		patched(backup, configs_dir=lambda: configs),
		patched(backup.time, sleep=lambda _: None),
		servarr("Sonarr", backup_ends=down.get("Sonarr", "completed")),
		servarr("Radarr", makes="Radarr" not in down),
		servarr("Prowlarr", damaged="Prowlarr" in down),
		sabnzbd(backup_works="SABnzbd" not in down),
		qbittorrent(),
	):
		write(arr.APPDATA / "qBittorrent" / "lockfile", "")
		return backup.backup_arr_stack()


@case
def every_app_is_backed_up_and_a_second_run_keeps_the_first():
	written, failed = stack_backup()
	assert not failed and len(written) == 5, failed
	assert all(re.fullmatch(r"\w+ - \d{4}-\d\d-\d\d\.zip", p.name) for p in written)
	first = {p: p.read_bytes() for p in written}
	assert zipfile.ZipFile(written[-1]).namelist() == ["qBittorrent.ini"]
	again, failed = stack_backup()
	assert not failed and len(again) == 5 and not set(again) & set(written)
	assert {p: p.read_bytes() for p in written} == first


@case
def one_app_that_fails_costs_the_others_nothing():
	written, failed = stack_backup(Sonarr="failed", SABnzbd=True)
	assert sorted(failed) == ["SABnzbd", "Sonarr"] and "'failed'" in failed["Sonarr"], failed
	assert [p.name.split(" - ")[0] for p in written] == ["Radarr", "Prowlarr", "qBittorrent"]


@case
def an_old_or_damaged_zip_is_no_backup():
	for old in (ROOT / "drive").glob("*.zip"):
		old.unlink()
	stack_backup()
	before = set((ROOT / "drive").iterdir())
	written, failed = stack_backup(Radarr=True, Prowlarr=True)
	assert "no new zip" in failed["Radarr"] and "Prowlarr" in failed and len(failed) == 2, failed
	assert set((ROOT / "drive").iterdir()) - before == set(written), "a failed zip stayed in the Drive folder"


@case
def the_newest_drive_is_started():
	for version in ("9.0.1.0", "100.0.0.0", "99.0.0.0"):
		write(ROOT / "pf" / "Google" / "Drive File Stream" / version / "GoogleDriveFS.exe", "")
	started = []
	with patched(subprocess, Popen=started.append):
		backup.start_drive()
	assert "100.0.0.0" in started[0][0], started


@windows
def the_drive_folder_is_found_on_its_letter():
	(ROOT / "letter" / backup.CONFIGS).mkdir(parents=True)
	assert backup.find_configs_dir() is None
	letter = next(x for x in "ZYXWVUTSRQP" if not Path(f"{x}:\\").exists())
	subprocess.run(["subst", f"{letter}:", str(ROOT / "letter")], check=True)
	try:
		assert backup.find_configs_dir() == Path(f"{letter}:\\") / backup.CONFIGS
	finally:
		subprocess.run(["subst", f"{letter}:", "/D"], check=True)
	assert backup.drive_running() is False


# Emby and Bazarr


def emby_folder(root, port=8096):
	write(root / "programdata" / "config" / "system.xml", f"<ServerConfiguration><HttpServerPortNumber>{port}</HttpServerPortNumber></ServerConfiguration>")
	return root


@case
def a_library_path_is_added_by_guid():
	seen = []

	def answer(method, path, query, headers, body):
		if headers.get("X-Emby-Token") != KEYS["Emby"]:
			return 401, "no"
		if method == "GET":
			return 200, [{"Name": "TV", "Guid": "ab" * 16, "ItemId": "3"}]
		seen.append(query)
		return 204, ""

	with App(answer) as served, patched(arr, emby_root=lambda: emby_folder(ROOT / "emby", served.port)):
		assert arr.add_emby_library_path("tv", "D:\\TV", KEYS["Emby"]) is None
		assert seen == [{"id": "ab" * 16, "path": "D:\\TV", "refreshLibrary": "true"}]
		raises(lambda: arr.add_emby_library_path("Nope", "D:\\TV", KEYS["Emby"]), "Nope", "TV")


@windows
def emby_is_found_while_it_is_stopped():
	raises(emby_log.emby_root, "Emby not found")
	server = emby_folder(ROOT / "é E" / "Emby-Server")
	exe = write(server / "system" / "EmbyServer.exe", "")
	link = arr.APPDATA / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Emby Server.lnk"
	link.parent.mkdir(parents=True)
	make = f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{link}'); $s.TargetPath = '{exe}'; $s.Save()"
	subprocess.run(["powershell", "-NoProfile", "-Command", make], check=True)
	assert emby_log.emby_root() == server


@case
def the_emby_log_is_grouped_and_shows_no_token():
	now = time.strftime("%Y-%m-%d %H:%M:%S")
	token = "f" * 32
	line = f"{now}.123 Info Server: http/1.1 Response 500 to host1. Time: 5ms. POST http://h:1/emby/Items/{{}}?X-Emby-Token={token}&api_key={token}"
	log = write(ROOT / "embyserver.txt", "\n".join([line.format(1), line.format(22), "\tSystem.FormatException: Unrecognized", f"{now}.1 Error App: Cannot open 'C:\\a b\\1'", f"{now}.1 Info App: fine", f"{now}.1 nonsense"]))
	groups, unparsed, _ = emby_log.scan([log], emby_log.datetime.datetime.min)
	assert [(k, g["n"]) for k, g in groups.items()] == [("HTTP 500 POST /emby/Items/N", 2), ("Error App: Cannot open '<path>'", 1)], groups
	assert groups["HTTP 500 POST /emby/Items/N"]["exc"].startswith("System.FormatException") and len(unparsed) == 1
	with contextlib.redirect_stdout(io.StringIO()) as out:
		assert emby_log.scan([log], emby_log.datetime.datetime.min, re.compile("Response"))[2] == 2
	assert "FormatException" in out.getvalue()
	assert token not in out.getvalue() + str(groups)


@case
def bazarr_is_wired_with_form_fields_and_read_back():
	saved, kept = {}, set()

	def answer(method, path, query, headers, body):
		if headers.get("X-API-KEY") != KEYS["Bazarr"]:
			return 401, "no"
		if method == "GET":
			return 200, saved
		for k, (v,) in parse_qs(body.decode(), keep_blank_values=True).items():
			_, section, key = k.split("-", 2)
			if key not in kept:
				saved.setdefault(section, {})[key] = {"true": True, "false": False}.get(v, int(v) if v.isdigit() else v)
		return 204, ""

	with App(answer) as served, servarr("Sonarr"), servarr("Radarr", root="/films"):
		write(arr.PROGRAMDATA / "Bazarr" / "config" / "config.yaml", f"addic7ed:\n  password: ünï\nauth:\n  apikey: {KEYS['Bazarr']}\n  type: null\ngeneral:\n  base_url: ''\n  enabled_providers:\n  - x\n  ip: '*'\n  port: {served.port}\nsonarr:\n  apikey: wrong\n  ip: 192.0.2.1\n")
		assert arr.wire_bazarr() == {"sonarr": True, "radarr": True}
		assert saved["radarr"]["base_url"] == "/films" and saved["sonarr"]["port"] == arr.arr_port("Sonarr")
		saved["radarr"]["ip"] = "192.0.2.9"
		kept.add("ip")
		assert arr.wire_bazarr() == {"sonarr": True, "radarr": False}, "a value that Bazarr dropped went unseen"


# The Servy check


@windows
def a_service_is_ok_only_when_it_runs_and_listens():
	stub = ROOT / "bin" / "servy-cli.exe"
	stub.parent.mkdir()
	code = 'public class P { public static int Main(string[] a) { if (a.Length != 2 || !a[1].StartsWith("--name=")) return 1; System.Console.WriteLine("Service status for \'x\': " + a[1].Substring(7)); return 0; } }'
	subprocess.run(["powershell", "-NoProfile", "-Command", f"Add-Type -TypeDefinition '{code.replace(chr(39), chr(39) * 2)}' -OutputAssembly '{stub}' -OutputType ConsoleApplication"], check=True, env=REAL)

	def verify(name, port):
		done = subprocess.run([sys.executable, str(HERE / "verify_service.py"), name, str(port)], check=False, capture_output=True, text=True, env=REAL | {"PATH": f"{stub.parent};{REAL['PATH']}"})
		return done.returncode, done.stdout + done.stderr

	with socket.create_server(("127.0.0.1", 0)) as listener:
		port = listener.getsockname()[1]
		assert verify("Running", port)[0] == 0, verify("Running", port)
		assert verify("Stopped", port)[0] == 1
	assert verify("Running", port)[0] == 1


@case
def each_script_says_how_to_run_it():
	for script in ("arr_scripts.py", "emby_log.py --help", "verify_category_wiring.py --help", "qbt_remote_add.py --help"):
		name, *args = script.split()
		done = subprocess.run([sys.executable, str(HERE / name), *args], check=False, capture_output=True, encoding="utf-8")
		assert done.returncode == 0 and len(done.stdout) > 200, (script, done.stderr)
	listed = subprocess.run([sys.executable, str(HERE / "arr_scripts.py")], check=False, capture_output=True, encoding="utf-8").stdout
	assert "add_qbt_torrents(paths" in listed and "\n    \n" not in listed, listed


def verdict(fn):
	try:
		fn()
		return ""
	except Exception as error:  # noqa: BLE001 - a case fails on any error
		return f"{type(error).__name__}: {str(error)[:2500]}"


if __name__ == "__main__":
	sys.stdout.reconfigure(encoding="utf-8")
	chosen = [c for c in CASES if "".join(sys.argv[1:2]) in c[0]]
	failed = [f"{name}: {why}" for name, fn in chosen if (why := verdict(fn))]
	print(*(f"FAIL {line}" for line in failed), f"{len(chosen) - len(failed)} of {len(chosen)} passed", sep="\n")
	raise SystemExit(bool(failed) or not chosen)
