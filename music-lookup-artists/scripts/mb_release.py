import sys, csv
import musicbrainzngs as mb

mb.set_useragent("music-lookup-artists", "1.0")
mb.set_rate_limit(1.0)

out = csv.writer(sys.stdout, lineterminator="\n")
out.writerow(["release", "release_date", "label_catno", "recording", "begin", "end", "place"])
for query in sys.argv[1:]:
    for rel in mb.search_releases(query=query, limit=10)["release-list"]:
        d = mb.get_release_by_id(rel["id"], includes=["recordings", "recording-level-rels", "artist-rels", "place-rels", "labels"])["release"]
        labels = "; ".join(f"{l.get('name', '')}/{l.get('catalog-number', '')}" for l in d.get("label-info-list", []))
        seen = set()
        for med in d.get("medium-list", []):
            for tr in med.get("track-list", []):
                rec = tr.get("recording", {})
                if rec.get("id") in seen:
                    continue
                seen.add(rec.get("id"))
                begin, end, place = "", "", ""
                for r in rec.get("place-relation-list", []):
                    if r.get("type") == "recorded at":
                        place = place or r.get("place", {}).get("name", "")
                        begin = begin or r.get("begin", "")
                        end = end or r.get("end", "")
                out.writerow([d.get("title", ""), d.get("date", ""), labels, rec.get("title", ""), begin, end, place])
