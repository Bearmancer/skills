import sys, csv

import musicbrainzngs as mb

mb.set_useragent("music-lookup-artists", "1.0")
mb.set_rate_limit(1.0)

query = sys.argv[1]
offset = int(sys.argv[2]) if len(sys.argv) > 2 else 0
limit = int(sys.argv[3]) if len(sys.argv) > 3 else 100

found = mb.search_releases(query=query, limit=limit, offset=offset)["release-list"]
if not found:
    sys.exit("No releases found")

out = csv.writer(sys.stdout, lineterminator="\n")
out.writerow(["release", "release_date", "label_catno", "medium", "recording", "performers", "session_begin", "session_end", "venue"])
for hit in found:
    r = mb.get_release_by_id(
        hit["id"],
        includes=["labels", "recordings", "artist-credits", "recording-level-rels", "artist-rels", "place-rels"],
    )["release"]
    li = r["label-info-list"][0] if r.get("label-info-list") else {}
    label = " / ".join(filter(None, [li.get("label", {}).get("name", ""), li.get("catalog-number", "")]))
    for medium in r.get("medium-list", []):
        for trk in medium.get("track-list", []):
            rec = trk.get("recording") or {}
            performers, begin, end, venue = set(), "", "", ""
            for rel in rec.get("artist-relation-list", []):
                if rel.get("type") in ("conductor", "performing orchestra", "ensemble", "performer"):
                    performers.add(rel.get("artist", {}).get("name", ""))
                    begin = begin or rel.get("begin", "")
                    end = end or rel.get("end", "")
            for rel in rec.get("place-relation-list", []):
                if rel.get("type") == "recorded at":
                    venue = rel.get("place", {}).get("name", "")
                    begin = begin or rel.get("begin", "")
                    end = end or rel.get("end", "")
            performers.discard("")
            out.writerow(
                [
                    r["title"],
                    r.get("date", ""),
                    label,
                    medium.get("position", ""),
                    rec.get("title", trk.get("title", "")),
                    " / ".join(sorted(performers)),
                    begin,
                    end,
                    venue,
                ]
            )
