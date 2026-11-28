import asyncio
import os
import re
import sys

import httpx

DATE = r"(late Old English|Old English)|(?:(early|mid-|late) ?)?\b(\d{1,2})c\.|\b(1\d{3}|20\d\d)s?\b"


def age(text):
    if not (m := re.search(DATE, text)):
        return 9999
    old, part, century, year = m.groups()
    if old:
        return 1050 if old.startswith("late") else 900
    if century:
        return (int(century) - 1) * 100 + {"early": 10, "late": 90}.get(part, 50)
    return int(year)


async def main():
    terms = [t.strip() for t in " ".join(sys.argv[1:]).split(",") if t.strip()]
    failed = False
    async with httpx.AsyncClient(timeout=60) as c:
        tags = {t: [] for t in terms}
        if len(terms) == 1:
            r = await c.get("https://api.datamuse.com/words", params={"ml": terms[0], "max": 40, "md": "pf"})
            if r.is_error:
                failed = True
                print(f"DATAMUSE FAILED: HTTP {r.status_code}. Typed word only.")
            else:
                tags |= {w["word"]: w.get("tags", []) for w in r.json() if w["word"].lower() != terms[0].lower()}
        urls = {f"https://www.etymonline.com/word/{w.replace(' ', '%20')}": w for w in tags}
        r = await c.post("https://api.exa.ai/contents", headers={"x-api-key": os.environ["EXA_API_KEY"]},
                         json={"urls": list(urls), "text": {"maxCharacters": 700}, "maxAgeHours": -1})
        if r.is_error:
            sys.exit(f"EXA FAILED: HTTP {r.status_code}. No page was read.")
    body = r.json()
    text = {urls[x["id"]]: " ".join(x.get("text", "").split("## ", 1)[-1].split()) for x in body["results"] if x["id"] in urls}
    errors = {urls[s["id"]]: s["error"]["tag"] for s in body.get("statuses", []) if s["status"] == "error" and s["id"] in urls}
    for word in sorted(tags, key=lambda w: age(text.get(w, ""))):
        if not (note := text.get(word)):
            failed |= errors.get(word) != "CRAWL_NOT_FOUND"
            note = "no Etymonline entry" if errors.get(word) == "CRAWL_NOT_FOUND" else f"READ FAILED ({errors.get(word, 'no result')})"
        print(f"{word} {tags[word]} | {note}")
    if failed:
        sys.exit(1)


sys.stdout.reconfigure(encoding="utf-8")
asyncio.run(main())
