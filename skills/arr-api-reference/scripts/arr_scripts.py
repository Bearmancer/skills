"""Calls to this PC's Sonarr, Radarr, Prowlarr, SABnzbd, qBittorrent, Emby and Bazarr, for import.

Every port, address and path is read from the apps' own config files, so nothing here belongs to one PC.
`uv run arr_scripts.py` lists the functions. Needs: uv pip install requests
"""

import hashlib
import inspect
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

sys.dont_write_bytecode = True
from emby_log import emby_root

PROGRAMDATA = Path(os.environ["ProgramData"])
APPDATA = Path(os.environ["APPDATA"])
LOCALAPPDATA = Path(os.environ["LOCALAPPDATA"])
ARR_API_VER = {"Sonarr": "v3", "Radarr": "v3", "Prowlarr": "v1"}


def send(method, url, **kwargs):
	"""One request whose errors carry the app's own message and never a key: SABnzbd's travels in the URL."""
	kwargs.setdefault("timeout", 10)
	where = f"{method} {url}"
	try:
		resp = requests.request(method, url, **kwargs)
	except requests.RequestException as error:
		raise RuntimeError(f"{where}: {type(error).__name__}: is the app running and listening there?") from None
	if not resp.ok:
		said = re.sub(r"\b[0-9a-fA-F]{32}\b", "***", resp.text[:500])  # a refusal can quote the key it was sent
		raise RuntimeError(f"{where}: HTTP {resp.status_code} {said}")
	return resp


def _call_address(bind):
	"""The host to call for a bind value: a wildcard bind answers on loopback, any other only on itself."""
	bind = bind.strip("[]")
	if bind in ("", "*", "0.0.0.0", "::"):
		return "127.0.0.1"
	return f"[{bind}]" if ":" in bind else bind


def secrets_env(service):
	"""`KEY=value` lines of `~/.secrets/<service>.env` as a dict, or `{}` without that file. Opens no other file."""
	folder = Path.home() / ".secrets"
	values = {}
	for f in folder.iterdir() if folder.is_dir() else ():
		if f.name.lower() == f"{service}.env".lower():
			for line in f.read_text(encoding="utf-8-sig").splitlines():
				if "=" in line and not line.lstrip().startswith("#"):
					k, v = line.split("=", 1)
					values[k.strip()] = v.strip()
	return values


def arr_config(app, key):
	"""A value from the config.xml of this PC's Sonarr, Radarr or Prowlarr, or "" without it."""
	path = PROGRAMDATA / app / "config.xml"
	try:
		return ET.parse(path).getroot().findtext(key) or ""
	except ET.ParseError as error:
		raise ValueError(f"{path} is damaged: {error}") from None


def get_arr_api_key(app):
	"""`<APP>_API_KEY` from ~/.secrets, else `ApiKey` in the app's own config.xml."""
	key = secrets_env(app).get(f"{app.upper()}_API_KEY") or arr_config(app, "ApiKey")
	if not key:
		raise ValueError(f"no API key for {app} in ~/.secrets or its config.xml")
	return key


def arr_port(app):
	"""The port this PC's Sonarr, Radarr or Prowlarr listens on."""
	port = arr_config(app, "Port")
	if not port:
		raise ValueError(f"<Port> not found in {app}'s config.xml")
	return int(port)


def arr_host(app):
	"""The address to call this PC's Sonarr, Radarr or Prowlarr on."""
	return _call_address(arr_config(app, "BindAddress"))


def arr_base_and_headers(app):
	"""(API base URL, headers with the key) for Sonarr, Radarr or Prowlarr."""
	root = arr_config(app, "UrlBase").strip("/")
	base = f"http://{arr_host(app)}:{arr_port(app)}" + (f"/{root}" if root else "")
	return f"{base}/api/{ARR_API_VER[app]}", {"X-Api-Key": get_arr_api_key(app)}


def sab_ini():
	"""This PC's sabnzbd.ini: the `-f` path that its Windows service starts with, else the user's own."""
	if sys.platform == "win32":
		import winreg

		for value in ("ImagePath", "CommandLine"):
			try:
				with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\SABnzbd") as service:
					line = winreg.QueryValueEx(service, value)[0]
			except OSError:
				continue
			given = re.search(r'(?:^|\s)-f\s+(?:"([^"]+)"|(.+?\.ini))', line if isinstance(line, str) else " ".join(line))
			if given:
				return Path(given[1] or given[2])
	return LOCALAPPDATA / "sabnzbd" / "sabnzbd.ini"


def _sab_misc(key):
	"""A value from the `[misc]` section of sabnzbd.ini: `[[servers]]` blocks hold a `host` and `port` too."""
	text = sab_ini().read_text(encoding="utf-8-sig")
	misc = re.search(r"^\[misc\]\n((?:(?!\[).*\n?)*)", text, re.MULTILINE)
	found = re.search(rf"^{key}\s*=\s*(.*)$", misc[1] if misc else "", re.MULTILINE)
	return found[1].strip().strip("\"'") if found else ""


def get_sab_api_key():
	"""`SABNZBD_API_KEY` from ~/.secrets, else `api_key` in sabnzbd.ini."""
	key = secrets_env("SABnzbd").get("SABNZBD_API_KEY") or _sab_misc("api_key")
	if not key:
		raise ValueError(f"api_key not found in {sab_ini()}")
	return key


def sab_base():
	"""SABnzbd's API URL on this PC."""
	port = _sab_misc("port")
	if not port:
		raise ValueError(f"[misc] port not found in {sab_ini()}")
	return f"http://{_call_address(_sab_misc('host'))}:{port}/api"


def sab_api(timeout=10, **params):
	"""One SABnzbd API call, such as `sab_api(mode="queue")`. SABnzbd answers 200 to a refused call too; this raises."""
	answer = send("GET", sab_base(), params={"apikey": get_sab_api_key(), "output": "json"} | params, timeout=timeout).json()
	if isinstance(answer, dict) and answer.get("status") is False:
		raise RuntimeError(f"SABnzbd {params.get('mode')}: {answer.get('error') or 'refused'}")
	return answer


def set_sab_category_dir(category, dir_):
	"""Create a SABnzbd category or change its folder. SABnzbd lowercases the name; `dir_` keeps its case."""
	return sab_api(mode="set_config", section="categories", keyword=category, dir=dir_)


def remove_sab_category(category):
	"""Delete a SABnzbd category."""
	return sab_api(mode="del_config", section="categories", keyword=category.lower())


def find_arr_job(name_match):
	"""Finished SABnzbd jobs whose name holds `name_match`: category, status, folders and failure of each."""
	keys = ("name", "category", "status", "storage", "path", "fail_message")
	slots = sab_api(mode="history", limit=200)["history"]["slots"]
	return [{k: slot[k] for k in keys} for slot in slots if name_match.casefold() in slot["name"].casefold()]


def merge_arr_fields(fields):
	"""A `fields` list with one entry per name: a client saved more than once can hold a field twice."""
	return list({f["name"]: f for f in fields}.values())


def set_arr_field_value(fields, name, value):
	"""Set one field of a Servarr item. Raises when the implementation has no such field."""
	hits = [f for f in fields if f["name"] == name]
	if not hits:
		raise ValueError(f"no field '{name}'; there are {sorted(f['name'] for f in fields)}")
	for f in hits:
		f["value"] = value


def add_arr_download_client(app, implementation, dc_host, dc_port, api_key, category_value):
	"""Add a download client to Sonarr or Radarr from its schema: `Sabnzbd`, or `QBittorrent` with `api_key=None`."""
	category_field = {"Sonarr": "tvCategory", "Radarr": "movieCategory"}[app]
	base, headers = arr_base_and_headers(app)
	schema = send("GET", f"{base}/downloadclient/schema", headers=headers).json()
	client = next((t for t in schema if t["implementation"].casefold() == implementation.casefold()), None)
	if client is None:
		raise ValueError(f"{app} has no download client '{implementation}'; there are {sorted(t['implementation'] for t in schema)}")
	set_arr_field_value(client["fields"], "host", dc_host)
	set_arr_field_value(client["fields"], "port", dc_port)
	if api_key:
		set_arr_field_value(client["fields"], "apiKey", api_key)
	set_arr_field_value(client["fields"], category_field, category_value)
	client |= {"name": implementation, "enable": True}
	return send("POST", f"{base}/downloadclient", headers=headers, json=client, timeout=60).json()


def set_prowlarr_category_map(client_id, mapping, default_category=None):
	"""Replace the whole category map of a Prowlarr download client: `{"tv": [5000, 5040], "movies": [2000]}`."""
	base, headers = arr_base_and_headers("Prowlarr")
	client = send("GET", f"{base}/downloadclient/{client_id}", headers=headers).json()
	client["fields"] = merge_arr_fields(client["fields"])
	if default_category:
		set_arr_field_value(client["fields"], "category", default_category)
	client["categories"] = [{"clientCategory": k, "categories": v} for k, v in mapping.items()]
	return send("PUT", f"{base}/downloadclient/{client_id}", headers=headers, json=client, timeout=60).json()


def qbt_base():
	"""This PC's qBittorrent WebUI URL. Newer versions write `Port=` under [WebUI], older ones `WebUI\\Port=`."""
	text = (APPDATA / "qBittorrent" / "qBittorrent.ini").read_text(encoding="utf-8-sig")
	web = re.search(r"^\[WebUI\]\n((?:(?!\[).*\n?)*)", text, re.MULTILINE)

	def key(name):
		found = re.search(rf"^{name}=(.*)$", web[1] if web else "", re.MULTILINE) or re.search(rf"^WebUI\\{name}=(.*)$", text, re.MULTILINE)
		return found[1].strip().strip('"') if found else ""

	return f"http://{_call_address(key('Address'))}:{key('Port') or 8080}"


def set_qbt_category_dir(category, dir_):
	"""Create a qBittorrent category or change its save path."""
	known = send("GET", f"{qbt_base()}/api/v2/torrents/categories").json()
	action = "editCategory" if category in known else "createCategory"
	send("POST", f"{qbt_base()}/api/v2/torrents/{action}", data={"category": category, "savePath": dir_})


def _info_dict(data):
	"""The raw bytes of the `info` dict in a .torrent."""

	def end(i):
		"""Index just past the value that starts at `i`."""
		if data[i : i + 1] == b"i":
			return data.index(b"e", i) + 1
		if data[i : i + 1] in (b"l", b"d"):
			i += 1
			while data[i : i + 1] != b"e":
				i = end(i)
			return i + 1
		colon = data.index(b":", i)
		if not data[i:colon].isdigit():
			raise ValueError("bad length")
		return colon + 1 + int(data[i:colon])

	i = 1
	while data[:1] == b"d" and data[i : i + 1] != b"e":
		value = end(i)
		if data[i:value] == b"4:info":
			stop = end(value)
			if data[value : value + 1] == b"d" and stop <= len(data):
				return data[value:stop]
			break
		i = end(value)
	raise ValueError("no info dict")


def qbt_info_hash(data):
	"""The v1 infohash of a .torrent's bytes, as hex."""
	return hashlib.sha1(_info_dict(data)).hexdigest()


def _torrent_ids(data):
	"""The ids qBittorrent may give this torrent: v1, and v2 cut to the same length for v2 and hybrid torrents."""
	return {qbt_info_hash(data), hashlib.sha256(_info_dict(data)).hexdigest()[:40]}


def _known_ids(base, headers):
	"""(every id of every torrent that qBittorrent holds, how many it holds)."""
	torrents = send("GET", f"{base}/api/v2/torrents/info", headers=headers, timeout=30).json()
	return {h for t in torrents for h in (t["hash"], t.get("infohash_v1"), (t.get("infohash_v2") or "")[:40]) if h}, len(torrents)


def add_qbt_torrents(paths, base=None, save_path=None, category=None, stopped=False, headers=None):
	"""Upload .torrent files to qBittorrent, skipping those it has. Returns (added, skipped, torrents it now holds).

	`base` is this PC's WebUI, or another PC's `http://<tailnet name>:<port>`. Sends no login, so qBittorrent must let
	this client in without one. Its HTTP code proves little, so each file counts only once its infohash is listed;
	otherwise this raises and names the files.
	"""
	base = base or qbt_base()
	known, _ = _known_ids(base, headers)
	todo, skipped = {}, 0
	for p in map(Path, paths):
		raw = p.read_bytes()
		try:
			ids = _torrent_ids(raw)
		except (ValueError, RecursionError):
			raise ValueError(f"{p} is not a .torrent file; nothing was sent") from None
		if ids & known:
			skipped += 1
		else:
			known |= ids
			todo[p] = (raw, ids)
	form = {k: v for k, v in (("savepath", save_path), ("category", category)) if v}
	if stopped:
		form |= {"stopped": "true", "paused": "true"}  # qBittorrent before v5 reads only `paused`
	refusals = set()
	files = [("torrents", (p.name, raw, "application/x-bittorrent")) for p, (raw, _) in todo.items()]
	for i in range(0, len(files), 25):
		try:
			send("POST", f"{base}/api/v2/torrents/add", data=form, files=files[i : i + 25], headers=headers, timeout=120)
		except RuntimeError as error:
			refusals.add(str(error))
	for _ in range(20):
		listed, count = _known_ids(base, headers)
		missing = [str(p) for p, (_, ids) in todo.items() if not ids & listed]
		if not missing:
			return len(todo), skipped, count
		time.sleep(0.5)
	raise RuntimeError("\n".join([f"added {len(todo) - len(missing)}, but qBittorrent does not list:", *missing, *sorted(refusals)]))


def emby_url():
	"""This PC's Emby URL, running or not."""
	system = emby_root() / "programdata" / "config" / "system.xml"
	port = ET.parse(system).getroot().findtext("HttpServerPortNumber")
	if not port:
		raise ValueError(f"HttpServerPortNumber not found in {system}")
	return f"http://localhost:{port}"


def add_emby_library_path(library_name, path, api_key, emby_base=None):
	"""Add a folder to an Emby library, found by its name, and scan it."""
	emby_base = emby_base or emby_url()
	headers = {"X-Emby-Token": api_key}
	libraries = send("GET", f"{emby_base}/Library/VirtualFolders", headers=headers).json()
	target = next((lib for lib in libraries if lib["Name"].casefold() == library_name.casefold()), None)
	if target is None:
		raise ValueError(f"no Emby library '{library_name}'; there are {sorted(lib['Name'] for lib in libraries)}")
	resp = send("POST", f"{emby_base}/Library/VirtualFolders/Paths", params={"id": target["Guid"], "path": path, "refreshLibrary": "true"}, headers=headers)
	try:
		return resp.json()
	except ValueError:
		return resp.text or None


def _bazarr_config(section, key):
	"""A plain value from Bazarr's config.yaml, which writes each section's keys two spaces deep."""
	text = (PROGRAMDATA / "Bazarr" / "config" / "config.yaml").read_text(encoding="utf-8")
	block = re.search(rf"^{section}:\n((?:  .*\n?)*)", text, re.MULTILINE)
	found = re.search(rf"^  {key}: (.+)$", block[1] if block else "", re.MULTILINE)
	return found[1].strip().strip("'\"") if found else ""


def get_bazarr_api_key():
	"""`BAZARR_API_KEY` from ~/.secrets, else `auth.apikey` in Bazarr's config.yaml."""
	key = secrets_env("Bazarr").get("BAZARR_API_KEY") or _bazarr_config("auth", "apikey")
	if not key:
		raise ValueError("auth.apikey not found in Bazarr's config.yaml")
	return key


def bazarr_base():
	"""This PC's Bazarr URL."""
	root = _bazarr_config("general", "base_url").strip("/")
	return f"http://{_call_address(_bazarr_config('general', 'ip'))}:{_bazarr_config('general', 'port') or 6767}" + (f"/{root}" if root else "")


def wire_bazarr(bazarr=None):
	"""Point Bazarr at this PC's Sonarr and Radarr. Returns {app: saved?} from what Bazarr then says it holds."""
	bazarr = bazarr or bazarr_base()
	headers = {"X-API-KEY": get_bazarr_api_key()}
	want = {
		app.lower(): {"ip": arr_host(app), "port": arr_port(app), "base_url": f"/{arr_config(app, 'UrlBase').strip('/')}", "ssl": False, "apikey": get_arr_api_key(app)}
		for app in ("Sonarr", "Radarr")
	}
	form = {f"settings-general-use_{s}": "true" for s in want}
	form |= {f"settings-{s}-{k}": str(v).lower() if isinstance(v, bool) else str(v) for s, values in want.items() for k, v in values.items()}
	send("POST", f"{bazarr}/api/system/settings", headers=headers, data=form, timeout=60)
	got = send("GET", f"{bazarr}/api/system/settings", headers=headers).json()
	return {s: bool(got["general"][f"use_{s}"]) and all(str(got[s][k]) == str(v) for k, v in values.items()) for s, values in want.items()}


if __name__ == "__main__":
	for name, fn in inspect.getmembers(sys.modules[__name__], inspect.isfunction):
		if fn.__module__ == __name__ and not name.startswith("_"):
			print(f"{name}{inspect.signature(fn)}\n    {inspect.getdoc(fn).splitlines()[0]}")
