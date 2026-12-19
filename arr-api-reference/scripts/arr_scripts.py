import os
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

# Ports, bind addresses and paths are read from this machine's own config files; nothing is hardcoded to a device.
PROGRAMDATA = Path(os.environ["ProgramData"])
APPDATA = Path(os.environ["APPDATA"])
LOCALAPPDATA = Path(os.environ["LOCALAPPDATA"])
ARR_API_VER = {"Sonarr": "v3", "Radarr": "v3", "Prowlarr": "v1"}


def secrets_env(service):
    """`KEY=value` lines of `~/.secrets/<service>.env` as a dict; `{}` when that file is absent.

    The stem is matched case-insensitively and no other file is opened; file and key names per
    service are in references/credentials.md. Nothing secret is ever stored in this repo.
    """
    folder = Path.home() / ".secrets"
    wanted = f"{service}.env".lower()
    values = {}
    for f in folder.iterdir() if folder.is_dir() else ():
        if f.name.lower() == wanted:
            for line in f.read_text(encoding="utf-8").splitlines():
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.split("=", 1)
                    values[k.strip()] = v.strip()
    return values


def get_arr_api_key(app):
    """`<APP>_API_KEY` from ~/.secrets/<App>.env, else the app's own config.xml `ApiKey`."""
    secret = secrets_env(app).get(f"{app.upper()}_API_KEY")
    if secret:
        return secret
    api_key = _arr_root(app).find("ApiKey")
    return api_key.text if api_key is not None and api_key.text is not None else ""


def get_sab_api_key():
    """`SABNZBD_API_KEY` from ~/.secrets/SABnzbd.env, else `api_key` in this machine's sabnzbd.ini."""
    secret = secrets_env("SABnzbd").get("SABNZBD_API_KEY")
    if secret:
        return secret
    key = _misc_value(sab_ini(), "api_key")
    if not key:
        raise ValueError(f"api_key not found in {sab_ini()}")
    return key


def _reachable_bind(addr):
    """Address to call for a bind value: a wildcard bind is reached on loopback."""
    return "127.0.0.1" if addr in ("", "*", "0.0.0.0", "::", "[::]") else addr


def _arr_config(app):
    return PROGRAMDATA / app / "config.xml"


def _arr_root(app):
    return ET.parse(_arr_config(app)).getroot()


def arr_port(app):
    """`<Port>` from the app's config.xml: the port this machine's instance listens on."""
    port = _arr_root(app).findtext("Port")
    if not port:
        raise ValueError(f"<Port> not found in {_arr_config(app)}")
    return int(port)


def arr_host(app):
    """Address to call this machine's instance on: its `<BindAddress>`, reached on loopback when wildcard."""
    return _reachable_bind(_arr_root(app).findtext("BindAddress") or "")


def sab_ini():
    return LOCALAPPDATA / "sabnzbd" / "sabnzbd.ini"


def _misc_value(path, key):
    """Value of `key` inside the `[misc]` section of an ini file, or "" when absent."""
    text = path.read_text(encoding="utf-8")
    misc = re.search(r"^\[misc\]\n((?:(?!\[).*\n?)*)", text, re.MULTILINE)
    m = re.search(rf"^{key}\s*=\s*(.*)$", misc.group(1) if misc else "", re.MULTILINE)
    return m.group(1).strip() if m else ""


def sab_base():
    """SABnzbd API base from `[misc] host` and `port` in this machine's sabnzbd.ini."""
    ini = sab_ini()
    port = _misc_value(ini, "port")
    if not port:
        raise ValueError(f"[misc] port not found in {ini}")
    return f"http://{_reachable_bind(_misc_value(ini, 'host'))}:{port}/api"


def emby_url():
    """Emby base URL from `HttpServerPortNumber` in system.xml of the running EmbyServer's folder, else E:\\Programs\\Emby-Server."""
    exe = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-Process EmbyServer -ErrorAction SilentlyContinue | Select-Object -First 1).Path"], check=False, capture_output=True, text=True).stdout.strip()
    root = Path(exe).parent.parent if exe else Path(r"E:\Programs\Emby-Server")
    system = root / "programdata" / "config" / "system.xml"
    port = ET.parse(system).getroot().findtext("HttpServerPortNumber")
    if not port:
        raise ValueError(f"HttpServerPortNumber not found in {system}")
    return f"http://localhost:{port}"


def _bazarr_config():
    return PROGRAMDATA / "Bazarr" / "config" / "config.yaml"


def qbt_base():
    """WebUI base URL from this machine's qBittorrent.ini.

    qBittorrent writes either `WebUI\\Port=` under [Preferences] or `Port=` under [WebUI],
    depending on version; the WebUI may be bound to one address (then localhost is
    refused and the bound address is the one to call).
    """
    text = (APPDATA / "qBittorrent" / "qBittorrent.ini").read_text()
    web = re.search(r"^\[WebUI\]\n((?:(?!\[).*\n?)*)", text, re.MULTILINE)
    section = web.group(1) if web else ""

    def key(name):
        m = re.search(rf"^{name}=(.*)$", section, re.MULTILINE) or re.search(rf"^WebUI\\{name}=(.*)$", text, re.MULTILINE)
        return m.group(1).strip() if m else ""

    return f"http://{_reachable_bind(key('Address'))}:{key('Port') or 8080}"


def bazarr_base():
    """Bazarr base URL from `general.ip`/`general.port` in its config.yaml."""
    text = _bazarr_config().read_text()
    general = re.search(r"^general:\n((?:  .*\n)*)", text, re.MULTILINE)
    block = general.group(1) if general else ""
    ip = re.search(r"^  ip: (\S+)", block, re.MULTILINE)
    port = re.search(r"^  port: (\d+)", block, re.MULTILINE)
    addr = _reachable_bind(ip.group(1).strip("'\"") if ip else "")
    return f"http://{addr}:{port.group(1) if port else 6767}"


def arr_base_and_headers(app):
    base = f"http://{arr_host(app)}:{arr_port(app)}/api/{ARR_API_VER[app]}"
    return base, {"X-Api-Key": get_arr_api_key(app)}


def sab_api(**params):
    params.setdefault("apikey", get_sab_api_key())
    params.setdefault("output", "json")
    resp = requests.get(sab_base(), params=params, timeout=10)
    resp.raise_for_status()
    return resp.json()


def merge_arr_fields(fields):
    return list({f["name"]: f for f in fields}.values())


def set_arr_field_value(fields, name, value):
    for f in fields:
        if f["name"] == name:
            f["value"] = value


def add_arr_download_client(
    app,
    implementation,
    dc_host,
    dc_port,
    api_key,
    category_value,
):
    category_field = {"Sonarr": "tvCategory", "Radarr": "movieCategory"}[app]
    base, headers = arr_base_and_headers(app)

    resp = requests.get(f"{base}/downloadclient/schema", headers=headers, timeout=10)
    resp.raise_for_status()
    tmpl = next(
        (t for t in resp.json() if t["implementation"].casefold() == implementation.casefold()),
        None,
    )
    if tmpl is None:
        raise ValueError(f"No download client implementation named '{implementation}' in {app}'s schema.")

    set_arr_field_value(tmpl["fields"], "host", dc_host)
    set_arr_field_value(tmpl["fields"], "port", dc_port)
    set_arr_field_value(tmpl["fields"], "apiKey", api_key)
    set_arr_field_value(tmpl["fields"], category_field, category_value)

    body = {
        "enable": True,
        "protocol": tmpl["protocol"],
        "priority": 1,
        "name": implementation,
        "fields": tmpl["fields"],
        "implementationName": tmpl["implementationName"],
        "implementation": tmpl["implementation"],
        "configContract": tmpl["configContract"],
        "infoLink": tmpl["infoLink"],
        "tags": [],
    }

    resp = requests.post(f"{base}/downloadclient", headers=headers, json=body, timeout=10)
    resp.raise_for_status()
    return resp.json()


def set_prowlarr_category_map(client_id, mapping, default_category=None):
    base, headers = arr_base_and_headers("Prowlarr")

    resp = requests.get(f"{base}/downloadclient/{client_id}", headers=headers, timeout=10)
    resp.raise_for_status()
    client = resp.json()
    client["fields"] = merge_arr_fields(client["fields"])

    if default_category:
        set_arr_field_value(client["fields"], "category", default_category)

    client["categories"] = [{"clientCategory": k, "categories": v} for k, v in mapping.items()]

    resp = requests.put(f"{base}/downloadclient/{client_id}", headers=headers, json=client, timeout=10)
    resp.raise_for_status()
    return resp.json()


def set_sab_category_dir(category, dir_):
    return sab_api(mode="set_config", section="categories", keyword=category, dir=dir_)


def remove_sab_category(category):
    return sab_api(mode="del_config", section="categories", keyword=category)


def set_qbt_category_dir(category, dir_):
    resp = requests.post(
        f"{qbt_base()}/api/v2/torrents/editCategory",
        data={"category": category, "savePath": dir_},
        timeout=10,
    )
    resp.raise_for_status()


def qbt_info_hash(data):
    """SHA-1 infohash of a .torrent's raw bytes (hash of the bencoded `info` dict)."""
    import hashlib

    def parse(i):
        c = data[i : i + 1]
        if c == b"i":
            j = data.index(b"e", i)
            return int(data[i + 1 : j]), j + 1
        if c in (b"l", b"d"):
            i += 1
            items, info_span = [], None
            while data[i : i + 1] != b"e":
                start = i
                v, i = parse(i)
                items.append(v)
                if c == b"d" and len(items) % 2 == 0 and items[-2] == b"info":
                    info_span = (start, i)
            return (items, info_span), i + 1
        j = data.index(b":", i)
        n = int(data[i:j])
        return data[j + 1 : j + 1 + n], j + 1 + n

    (_, span), _ = parse(0)
    return hashlib.sha1(data[span[0] : span[1]]).hexdigest()


def _qbt_torrents(base):
    # A 401/403 comes back as a plain-text body; check status first so it surfaces as
    # that, not a JSONDecodeError.
    resp = requests.get(f"{base}/api/v2/torrents/info", timeout=30)
    if resp.status_code != 200:
        raise RuntimeError(f"qBittorrent {base}: HTTP {resp.status_code} {resp.text!r}")
    return resp.json()


def add_qbt_torrents(paths, base=None, save_path=None, category=None):
    """Upload .torrent files to qBittorrent, skipping ones it already has.

    base defaults to this machine's WebUI (qbt_base()); pass another machine's tailnet
    URL to target it. Dedupes by infohash against /torrents/info (re-adding a known hash
    is a silent no-op, so counting is the only way to see what landed). Sends no login:
    needs the localhost bypass or a whitelisted subnet, else /torrents/add returns 403.
    Returns (added, skipped, count_after).
    """
    base = base or qbt_base()
    have = {t["hash"] for t in _qbt_torrents(base)}
    paths = [Path(p) for p in paths]
    todo = []
    for p in paths:
        raw = p.read_bytes()
        if qbt_info_hash(raw) not in have:
            todo.append((p.name, raw))
    if todo:
        data = {k: v for k, v in (("savepath", save_path), ("category", category)) if v}
        resp = requests.post(
            f"{base}/api/v2/torrents/add",
            data=data,
            files=[("torrents", (n, b, "application/x-bittorrent")) for n, b in todo],
            timeout=120,
        )
        resp.raise_for_status()  # body "Ok." on success, "Fails." if every file was rejected
    return len(todo), len(paths) - len(todo), len(_qbt_torrents(base))


def find_arr_job(name_match):
    hist = sab_api(mode="history", limit=200)
    pattern = re.compile(re.escape(name_match), re.IGNORECASE)
    return [
        {
            "name": slot["name"],
            "category": slot["category"],
            "status": slot["status"],
            "storage": slot["storage"],
            "path": slot["path"],
            "fail_message": slot["fail_message"],
        }
        for slot in hist["history"]["slots"]
        if pattern.search(slot["name"])
    ]


def add_emby_library_path(library_name, path, api_key, emby_base=None):
    emby_base = emby_base or emby_url()
    headers = {"X-Emby-Token": api_key}
    resp = requests.get(f"{emby_base}/Library/VirtualFolders", headers=headers, timeout=10)
    resp.raise_for_status()
    libs = resp.json()
    target = next((lib for lib in libs if lib["Name"].casefold() == library_name.casefold()), None)
    if target is None:
        raise ValueError(f"No Emby library named '{library_name}'.")

    resp = requests.post(
        f"{emby_base}/Library/VirtualFolders/Paths",
        params={"id": target["Guid"], "path": path, "refreshLibrary": "true"},
        headers=headers,
        timeout=10,
    )
    resp.raise_for_status()
    if resp.text:
        try:
            return resp.json()
        except ValueError:
            return resp.text
    return None


def get_bazarr_api_key():
    # `BAZARR_API_KEY` from ~/.secrets/Bazarr.env, else the top-level `auth:` block of config.yaml
    # (not `general:`, as older docs said). A scoped regex avoids a pyyaml dependency;
    # ceiling: breaks if Bazarr stops writing 2-space-indented keys.
    secret = secrets_env("Bazarr").get("BAZARR_API_KEY")
    if secret:
        return secret
    text = _bazarr_config().read_text()
    m = re.search(r"^auth:\n(?:  .*\n)*?  apikey: (\S+)", text, re.MULTILINE)
    if m is None:
        raise ValueError("auth.apikey not found in Bazarr config.yaml")
    return m.group(1)


def wire_bazarr(bazarr=None):
    """Point Bazarr at Sonarr + Radarr. Returns {app: wired?} read back from Bazarr.

    The endpoint takes form-encoded `settings-<section>-<key>` fields, not JSON (JSON is
    silently ignored); it saves partial updates, answers 204, and needs no restart.
    """
    bazarr = bazarr or bazarr_base()
    headers = {"X-API-KEY": get_bazarr_api_key()}
    form = {}
    for app in ("Sonarr", "Radarr"):
        s = app.lower()
        form |= {
            f"settings-general-use_{s}": "true",
            f"settings-{s}-ip": arr_host(app),
            f"settings-{s}-port": str(arr_port(app)),
            f"settings-{s}-base_url": "/",
            f"settings-{s}-ssl": "false",
            f"settings-{s}-apikey": get_arr_api_key(app),
        }
    resp = requests.post(f"{bazarr}/api/system/settings", headers=headers, data=form, timeout=10)
    resp.raise_for_status()
    got = requests.get(f"{bazarr}/api/system/settings", headers=headers, timeout=10).json()
    return {s: bool(got["general"][f"use_{s}"] and got[s]["apikey"]) for s in ("sonarr", "radarr")}
