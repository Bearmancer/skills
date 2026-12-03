import sys, csv

import musicbrainzngs as mb

mb.set_useragent("music-lookup-artists", "1.0")
mb.set_rate_limit(1.0)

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
    sys.exit("No recordings found. Working shapes (measured 2026-12-03): 'artist:\"<performer>\" AND \"K. <n>\"' (space after K. — the index tokenizes it) or 'artist:\"<performer>\" AND recording:\"<title fragment>\"'. The work: field matches loosely and returns wrong works; composer: is not honored.")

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
