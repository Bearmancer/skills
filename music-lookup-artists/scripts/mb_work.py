import sys, csv, json, re, time, urllib.parse, urllib.request

import musicbrainzngs as mb

mb.set_useragent("music-lookup-artists", "1.0")
mb.set_rate_limit(1.0)

BASE = "https://musicbrainz.org/ws/2"


def raw(path, params):
    url = f"{BASE}/{path}?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    for a in range(8):
        time.sleep(1.0 + a)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "music-lookup-artists/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                if r.status == 200:
                    return json.loads(r.read())
        except Exception:
            pass
    sys.exit(f"MusicBrainz stayed busy for {url}")


query = sys.argv[1]
if query.count("K.") == 1 and "K. " not in query:  # "K.425" tokenizes wrong — the spaced form is the one the index honors
    query = query.replace("K.", "K. ")
limit = int(sys.argv[2]) if len(sys.argv) > 2 else 100

hits, offset = [], 0
while True:
    found = mb.search_recordings(query=query, limit=50, offset=offset)["recording-list"]
    hits += found
    if len(found) < 50 or len(hits) >= limit:
        break
    offset += 50

if not hits:
    # Recording titles often omit the work name (a Bruckner 9 session is titled by movement only),
    # so the recording index cannot see them. work:"…" enumerates through the work entity instead:
    # matched works, their parts, every recording linked to any of them, filtered by artist:"…".
    wq = re.search(r'work:"([^"]+)"', query)
    ap = re.search(r'artist:"([^"]+)"', query)
    if not (wq and ap):
        sys.exit('No recordings found. Add work:"<work title>" AND artist:"<performer>" to enumerate via the work entity. Working shapes (measured 2026-12-03): \'artist:"<performer>" AND "K. <n>"\' (space after K. — the index tokenizes it) or \'artist:"<performer>" AND recording:"<title fragment>"\'. The work: field on the recording index matches loosely and returns wrong works; composer: is not honored.')
    queue = [w["id"] for w in raw("work", {"fmt": "json", "query": wq.group(1), "limit": 25}).get("works", [])]
    ids, seen = [], set()
    while queue:
        wid = queue.pop()
        if wid in seen:
            continue
        seen.add(wid)
        w = raw(f"work/{wid}", {"fmt": "json", "inc": "work-rels"})
        for rel in w.get("relations", []):
            if rel.get("type") == "parts" and rel.get("direction") != "backward" and rel.get("work"):
                queue.append(rel["work"]["id"])
        off = 0
        while True:
            j = raw("recording", {"fmt": "json", "work": wid, "limit": 100, "offset": off, "inc": "artist-credits"})
            recs = j.get("recordings", [])
            for r in recs:
                if any(ap.group(1) in (c.get("name") or c.get("artist", {}).get("name", "")) for c in r.get("artist-credit", [])):
                    ids.append(r["id"])
            if len(recs) < 100:
                break
            off += 100
    hits = [{"id": i} for i in dict.fromkeys(ids)][:limit]
    if not hits:
        sys.exit(f"No recordings among {len(seen)} matched works credit {ap.group(1)}.")

out = csv.writer(sys.stdout, lineterminator="\n")
out.writerow(["recording", "title", "performers", "session_begin", "session_end", "venue", "released_on"])
for rec in hits[:limit]:
    d = mb.get_recording_by_id(rec["id"], includes=["artist-rels", "place-rels", "releases"])["recording"]
    performers, begin, end, venue = set(), "", "", ""
    for rel in d.get("artist-relation-list", []):
        if rel.get("type") in ("conductor", "performing orchestra", "ensemble", "orchestra", "performer"):
            performers.add(rel.get("artist", {}).get("name", ""))
            begin = begin or rel.get("begin", "")
            end = end or rel.get("end", "")
    for rel in d.get("place-relation-list", []):
        if rel.get("type") == "recording location":
            venue = rel.get("place", {}).get("name", "")
            begin = begin or rel.get("begin", "")
            end = end or rel.get("end", "")
    performers.discard("")
    releases = [f"{r.get('title', '')} ({r.get('date', '')})" for r in d.get("release-list", [])][:5]
    out.writerow([d["id"], d.get("title", ""), " / ".join(sorted(performers)), begin, end, venue, "; ".join(releases)])
