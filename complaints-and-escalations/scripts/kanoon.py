"""Indian Kanoon API client for checking a case before it is cited.
Usage: uv run kanoon.py search "<query>" [pages] | doc <docid> | meta <docid> | frag <docid> "<query>"
Token: user-scope env var INDIANKANOON_TOKEN (api.indiankanoon.org, prepaid, Rs 500 free on signup).
Cost per call: search 0.50, doc 0.20, frag 0.05, meta 0.02 rupees. Prints compact JSON."""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

token = os.environ.get("INDIANKANOON_TOKEN")
if not token:
    sys.exit("INDIANKANOON_TOKEN is not set: generate it at api.indiankanoon.org and set it as a user environment variable")
cmd, *a = sys.argv[1:] or ["help"]
base = "https://api.indiankanoon.org"
routes = {
    "search": lambda: f"/search/?formInput={urllib.parse.quote(a[0])}&pagenum=0&maxpages={a[1] if len(a) > 1 else 1}",
    "doc": lambda: f"/doc/{a[0]}/?maxcites=10&maxcitedby=10",
    "meta": lambda: f"/docmeta/{a[0]}/",
    "frag": lambda: f"/docfragment/{a[0]}/?formInput={urllib.parse.quote(a[1])}",
}
if cmd not in routes or not a:
    sys.exit(__doc__)
req = urllib.request.Request(base + routes[cmd](), method="POST", headers={"Authorization": f"Token {token}", "Accept": "application/json"})
try:
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
except urllib.error.HTTPError as e:
    sys.exit(f"HTTP {e.code}: {'bad token or no credit' if e.code == 403 else e.reason}")
if cmd == "search":
    body = [{"tid": d.get("tid"), "title": d.get("title"), "court": d.get("docsource"), "headline": d.get("headline")} for d in body.get("docs", [])]
elif cmd == "doc":
    body = {"title": body.get("title"), "court": body.get("docsource"), "text": body.get("doc"), "cites": body.get("citeList"), "citedby": body.get("citedbyList")}
print(json.dumps(body, ensure_ascii=False, indent=1))
