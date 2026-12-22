"""Check the category chain on this PC: uv run verify_category_wiring.py

The category that each enabled Sonarr and Radarr download client sends must exist in the client it sends to, SABnzbd or
qBittorrent, and must be mapped in a Prowlarr client of the same kind. Prints every mismatch, and every client it could
not check, and exits 1 if there is one. Needs: uv pip install requests
"""

import argparse
import sys

sys.dont_write_bytecode = True
from arr_scripts import arr_base_and_headers, qbt_base, sab_api, send


def sab_categories():
	return {c["name"] for c in sab_api(mode="get_config", section="categories")["config"]["categories"]}


def qbt_categories():
	return set(send("GET", f"{qbt_base()}/api/v2/torrents/categories").json())


def download_clients(app):
	base, headers = arr_base_and_headers(app)
	return [c for c in send("GET", f"{base}/downloadclient", headers=headers).json() if c.get("enable", True)]


def field(client, name):
	return next((f.get("value") for f in client["fields"] if f["name"] == name), None) or ""


def check():
	"""(problems, what was compared)."""
	problems, seen, known, mapped = [], [], {}, {}

	def read(name, call):
		try:
			return call()
		except (RuntimeError, OSError, ValueError) as error:
			problems.append(f"not checked: {name}: {error}")

	for name, call in (("SABnzbd", sab_categories), ("QBittorrent", qbt_categories)):
		known[name.casefold()] = read(name, call)
	prowlarr = read("Prowlarr", lambda: download_clients("Prowlarr"))
	for client in prowlarr or ():
		mapped.setdefault(client["implementation"].casefold(), set()).update(c["clientCategory"] for c in client.get("categories") or ())

	for app, name in (("Sonarr", "tvCategory"), ("Radarr", "movieCategory")):
		for client in read(app, lambda app=app: download_clients(app)) or ():
			kind, category = client["implementation"].casefold(), field(client, name)
			who = f"{app} '{client['name']}'"
			if kind not in known:
				problems.append(f"not checked: {who}: this script does not know {client['implementation']}")
				continue
			seen.append(f"{who} -> {category or '(no category)'}")
			if not category:
				problems.append(f"{who} sends no category, so its downloads land in the client's default folder")
				continue
			if known[kind] is not None and category not in known[kind]:
				problems.append(f"{who} sends '{category}', which {client['implementation']} does not have; it has {sorted(known[kind])}")
			if prowlarr is not None and kind in mapped and category not in mapped[kind]:
				problems.append(f"{who} sends '{category}', which no Prowlarr {client['implementation']} client maps to; it maps {sorted(mapped[kind])}")
			if prowlarr is not None and kind not in mapped:
				problems.append(f"Prowlarr has no enabled {client['implementation']} client, so nothing there maps to '{category}'")
	if not seen:
		problems.append("no Sonarr or Radarr download client was compared")
	return problems, seen


def main():
	argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
	problems, seen = check()
	print("Compared:", *seen, sep="\n  ")
	if problems:
		print(f"Problems ({len(problems)}):", *problems, sep="\n  ")
		return 1
	print("Category wiring OK")
	return 0


if __name__ == "__main__":
	sys.exit(main())
