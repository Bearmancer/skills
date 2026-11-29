import asyncio
import os
import re
import sys
from html import unescape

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


async def etymologies(c, words):
    api, agent = "https://en.wiktionary.org/w/api.php", {"User-Agent": "language-skill/1.0"}
    form = {"format": "json", "formatversion": 2}
    text, source, reason = {}, {}, "no content"
    try:
        r = await c.get(api, headers=agent, params=form | {"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main", "titles": "|".join(words)})
        r.raise_for_status()
        pages = {p["title"]: p for p in r.json()["query"]["pages"]}
        for i, word in enumerate(words):
            page = pages.get(word, {})
            if page.get("missing"):
                text[word] = "no Wiktionary entry"
            elif "revisions" in page:
                english = re.search(r"^==English==$(.*?)(?=^==[^=]|\Z)", page["revisions"][0]["slots"]["main"]["content"], re.MULTILINE | re.DOTALL)
                if parts := re.findall(r"^===+ *Etymology[ \d]*===+ *$(.*?)(?=^==|\Z)", english[1] if english else "", re.MULTILINE | re.DOTALL):
                    source[i] = re.sub(r"\{\{(?:senseno|sno)\|[^{}]*\}\}", "This sense", "\n\n".join(parts))
                else:
                    text[word] = "no English etymology on its Wiktionary page"
        if source:
            blob = "\n\n".join(f"<div>@@{i}@@</div>\n{part}" for i, part in source.items())
            r = await c.post(api, headers=agent, data=form | {"action": "parse", "contentmodel": "wikitext", "prop": "text", "text": blob})
            r.raise_for_status()
            chunks = re.split(r"@@(\d+)@@", r.json()["parse"]["text"])
            for i, body in zip(map(int, chunks[1::2]), chunks[2::2]):
                prose = " ".join(re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.DOTALL))
                if re.search(r'scribunto-error|class="error|title="Template:', prose):
                    text[words[i]] = "READ FAILED (Wiktionary render error)"
                    continue
                prose = unescape(re.sub(r"<[^>]*>", "", re.sub(r"<(style|sup)\b.*?</\1>", "", prose, flags=re.DOTALL)))
                prose = re.sub(r"\((?:[^()]*; )?[Ss]ee\b(?:[^()]|\([^()]*\))*\)|Related:.*|#", "", prose)
                text[words[i]] = " ".join(prose.split())[:700] or "no etymology prose on its Wiktionary page"
    except (httpx.HTTPError, KeyError, ValueError) as e:
        reason = f"HTTP {e.response.status_code}" if isinstance(e, httpx.HTTPStatusError) else type(e).__name__
    return {word: text.get(word, f"READ FAILED ({reason})") for word in words}


async def wiktionary(c, tags, failed=False):
    words = list(tags)
    batches = await asyncio.gather(*(etymologies(c, words[i:i + 21]) for i in range(0, len(words), 21)))
    text = {word: note for batch in batches for word, note in batch.items()}
    print("Source: Wiktionary (EXA_API_KEY not set)")
    for word in sorted(words, key=lambda w: age(text[w])):
        print(f"{word} {tags[word]} | {text[word]}")
    if failed or any(note.startswith("READ FAILED") for note in text.values()):
        sys.exit(1)


async def attest(c, word):
    if not word:
        sys.exit('usage: language.py --attest "<word or phrase>"')
    literal, found = re.compile(rf"(?<![\w-]){re.escape(word)}(?![\w-])", re.IGNORECASE), []
    try:
        r = await c.get("https://openlibrary.org/search/inside.json", headers={"User-Agent": "language-skill/1.0"}, params={"q": f'"{word}"'})
        r.raise_for_status()
        body = r.json()
        hits, total = body["hits"]["hits"], body["hits"]["total"]
        for hit in hits:
            field = {key: value[0] for key, value in hit["fields"].items() if value}
            title = field.get("meta_title", "untitled")
            passages = (" ".join(re.sub(r"\{\{\{|\}\}\}", "", t).split()) for t in hit["highlight"]["text"])
            if "meta_year" in field and not re.search(r"dictionar|thesaurus|glossar|vocabular|lexic|spelling|crossword|wordsmanship|\bwords?\b", title, re.IGNORECASE) and (passage := next(filter(literal.search, passages), None)):
                found.append(f"Work: {title} | {field.get('meta_creator', 'author not given')} | language: {field.get('meta_languageSorter', 'not given')}\n"
                             f"Date: {field['meta_year']} (year of this scanned edition per its Internet Archive record; not first publication)\n"
                             f"Link: {httpx.URL('https://archive.org/details/' + field['identifier'], params={'q': word})}\n"
                             f"Passage (OCR): {passage}")
        if not found and (body.get("timed_out") or body.get("_shards", {}).get("failed")):
            raise ValueError("partial search")
    except (httpx.HTTPError, KeyError, ValueError) as e:
        sys.exit(f"READ FAILED ({f'HTTP {e.response.status_code}' if isinstance(e, httpx.HTTPStatusError) else type(e).__name__}): Open Library full-text search was not read")
    print(f"Source: {r.url} (Open Library full-text search of Internet Archive scans; relevance order, not date order)")
    print("\n\n".join(found[:5]) or f"No qualifying passage in the first {len(hits)} of {total} hits")


async def main():
    terms = [t.strip() for t in " ".join(sys.argv[1:]).split(",") if t.strip()]
    failed = False
    async with httpx.AsyncClient(timeout=60) as c:
        if sys.argv[1:2] == ["--attest"]:
            return await attest(c, " ".join(" ".join(sys.argv[2:]).split()))
        tags = {t: [] for t in terms}
        if len(terms) == 1:
            r = await c.get("https://api.datamuse.com/words", params={"ml": terms[0], "max": 40, "md": "pf"})
            if r.is_error:
                failed = True
                print(f"DATAMUSE FAILED: HTTP {r.status_code}. Typed word only.")
            else:
                tags |= {w["word"]: w.get("tags", []) for w in r.json() if w["word"].lower() != terms[0].lower()}
        if not os.environ.get("EXA_API_KEY"):
            return await wiktionary(c, tags, failed)
        urls = {f"https://www.etymonline.com/word/{w.lower().replace(' ', '%20')}": w for w in tags}
        r = await c.post("https://api.exa.ai/contents", headers={"x-api-key": os.environ["EXA_API_KEY"]},
                         json={"urls": list(urls), "text": {"maxCharacters": 700}, "maxAgeHours": -1})
        if r.is_error:
            sys.exit(f"EXA FAILED: HTTP {r.status_code}. No page was read.")
    body = r.json()
    text = {urls[x["id"]]: " ".join(x.get("text", "").split("## ", 1)[-1].split()) for x in body["results"] if x["id"] in urls}
    errors = {urls[s["id"]]: (s.get("error") or {}).get("tag", "read error") for s in body.get("statuses", []) if s.get("status") == "error" and s.get("id") in urls}
    for word in sorted(tags, key=lambda w: age(text.get(w, ""))):
        if not (note := text.get(word)):
            failed |= errors.get(word) != "CRAWL_NOT_FOUND"
            note = "no Etymonline entry" if errors.get(word) == "CRAWL_NOT_FOUND" else f"READ FAILED ({errors.get(word, 'no result')})"
        print(f"{word} {tags[word]} | {note}")
    if failed:
        sys.exit(1)


sys.stdout.reconfigure(encoding="utf-8")
asyncio.run(main())
