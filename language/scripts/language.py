"""Fetches synonym candidates, etymology entries and attestation passages; the agent judges.

SKILL.md quotes the output markers verbatim (READ FAILED (<tag>), DATAMUSE FAILED, no Etymonline entry,
the WIKTIONARY: line prefix, Source: Wiktionary, No qualifying passage): change script and skill together,
or failure handling breaks. Keep READ FAILED rows out of the cache file so the next run retries them.
The CACHE path must match the one in SKILL.md.
"""

import asyncio
import contextlib
import json
import os
import re
import sys
from html import unescape
from pathlib import Path

import httpx

DATE = r"(late Old English|Old English)|(?:(early|mid-|late) ?)?\b(\d{1,2})c\.|\b(1\d{3}|20\d\d)s?\b"
EXA = "https://api.exa.ai/contents"
AGENT = {"User-Agent": "language-skill/1.0"}
CACHE = Path.home() / ".cache" / "language-etym.json"
NOENTRY = ("CONTENT_NOT_CACHED", "CRAWL_EMPTY_CONTENT", "CRAWL_UNKNOWN_ERROR", "no result")


def age(text):
    if not (m := re.search(DATE, text)):
        return 9999
    old, part, century, year = m.groups()
    if old:
        return 1050 if old.startswith("late") else 900
    if century:
        return (int(century) - 1) * 100 + {"early": 10, "late": 90}.get(part, 50)
    return int(year)


def why(e):
    return f"HTTP {e.response.status_code}" if isinstance(e, httpx.HTTPStatusError) else type(e).__name__


async def etymologies(c, words):
    api, form = "https://en.wiktionary.org/w/api.php", {"format": "json", "formatversion": 2}
    text, source, reason = {}, {}, "no content"
    try:
        r = await c.get(api, headers=AGENT, params=form | {"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main", "titles": "|".join(words)})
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
            r = await c.post(api, headers=AGENT, data=form | {"action": "parse", "contentmodel": "wikitext", "prop": "text", "text": blob})
            r.raise_for_status()
            chunks = re.split(r"@@(\d+)@@", r.json()["parse"]["text"])
            for i, body in zip(map(int, chunks[1::2]), chunks[2::2]):
                prose = " ".join(re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.DOTALL))
                prose = re.sub(r'<(strong|span|div)\b[^>]*(?:class="error"|scribunto-error|title="Template:)[^>]*>.*?</\1>', "", prose, flags=re.DOTALL)
                if re.search(r'scribunto-error|class="error|title="Template:', prose):
                    text[words[i]] = "READ FAILED (Wiktionary render error)"
                    continue
                prose = unescape(re.sub(r"<[^>]*>", "", re.sub(r"<(style|sup)\b.*?</\1>", "", prose, flags=re.DOTALL)))
                prose = re.sub(r"\((?:[^()]*; )?[Ss]ee\b(?:[^()]|\([^()]*\))*\)|Related:.*|#", "", prose)
                text[words[i]] = " ".join(prose.split())[:700] or "no etymology prose on its Wiktionary page"
    except (httpx.HTTPError, KeyError, ValueError) as e:
        reason = why(e)
    return {word: text.get(word, f"READ FAILED ({reason})") for word in words}


async def etym_all(c, words):
    batches = await asyncio.gather(*(etymologies(c, words[i : i + 21]) for i in range(0, len(words), 21)))
    return {word: note for batch in batches for word, note in batch.items()}


async def wiktionary(c, tags, failed):
    words = list(tags)
    text = await etym_all(c, words)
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
        r = await c.get("https://openlibrary.org/search/inside.json", headers=AGENT, params={"q": f'"{word}"'}, timeout=60)
        r.raise_for_status()
        body = r.json()
        hits, total = body["hits"]["hits"], body["hits"]["total"]
        for hit in hits:
            field = {key: value[0] for key, value in hit["fields"].items() if value}
            title = field.get("meta_title", "untitled")
            passages = (" ".join(re.sub(r"\{\{\{|\}\}\}", "", t).split()) for t in hit["highlight"]["text"])
            if "meta_year" in field and not re.search(r"dictionar|thesaurus|glossar|vocabular|lexic|spelling|crossword|wordsmanship|\bwords?\b", title, re.IGNORECASE) and (passage := next(filter(literal.search, passages), None)):
                found.append(f"Work: {title} | {field.get('meta_creator', 'author not given')} | language: {field.get('meta_languageSorter', 'not given')}\nDate: {field['meta_year']} (year of this scanned edition per its Internet Archive record; not first publication)\nLink: {httpx.URL(f'https://archive.org/details/{field['identifier']}', params={'q': word})}\nPassage (OCR): {passage}")
        if not found and (body.get("timed_out") or body.get("_shards", {}).get("failed")):
            raise ValueError("partial search")
    except (httpx.HTTPError, KeyError, ValueError) as e:
        sys.exit(f"READ FAILED ({why(e)}): Open Library full-text search was not read")
    print(f"Source: {r.url} (Open Library full-text search of Internet Archive scans; relevance order, not date order)")
    print("\n\n".join(found[:5]) or f"No qualifying passage in the first {len(hits)} of {total} hits")


def load_cache():
    with contextlib.suppress(OSError, ValueError):
        return json.loads(CACHE.read_text(encoding="utf-8"))
    return {}


async def exa_chunk(c, chunk):
    for _ in range(2):
        try:
            r = await c.post(EXA, headers={"x-api-key": os.environ["EXA_API_KEY"]}, json={"urls": list(chunk), "text": {"maxCharacters": 700}, "maxAgeHours": -1})
            r.raise_for_status()
            body = r.json()
            text = {x["id"]: " ".join(x.get("text", "").split("## ", 1)[-1].split()) for x in body["results"] if x["id"] in chunk and (x.get("text") or "").strip()}
            errors = {s["id"]: (s.get("error") or {}).get("tag", "read error") for s in body.get("statuses", []) if s.get("status") == "error" and s.get("id") in chunk}
            return {chunk[u]: ("text", text[u]) if u in text else ("tag", errors.get(u, "no result")) for u in chunk}
        except (httpx.HTTPError, KeyError, ValueError) as e:
            reason = why(e)
    return dict.fromkeys(chunk.values(), ("note", f"READ FAILED ({reason})"))


async def main():
    terms = [t.strip() for t in " ".join(sys.argv[1:]).split(",") if t.strip()]
    failed = False
    async with httpx.AsyncClient(timeout=20) as c:
        if sys.argv[1:2] == ["--attest"]:
            return await attest(c, " ".join(" ".join(sys.argv[2:]).split()))
        tags = {t: [] for t in terms}
        if len(terms) == 1:
            try:
                r = await c.get("https://api.datamuse.com/words", params={"ml": terms[0], "max": 40, "md": "pf"})
                r.raise_for_status()
                tags |= {w["word"]: w.get("tags", []) for w in r.json() if w["word"].lower() != terms[0].lower()}
            except (httpx.HTTPError, ValueError) as e:
                failed = True
                print(f"DATAMUSE FAILED: {why(e)}. Typed word only.")
        if not os.environ.get("EXA_API_KEY"):
            return await wiktionary(c, tags, failed)
        cache = load_cache()
        text = {w: cache[w] for w in tags if w in cache}
        items = [(f"https://www.etymonline.com/word/{w.lower().replace(' ', '%20')}", w) for w in tags if w not in text]
        raw = {w: v for chunk in await asyncio.gather(*(exa_chunk(c, dict(items[i : i + 10])) for i in range(0, len(items), 10))) for w, v in chunk.items()}
        fb = [w for w, (kind, v) in raw.items() if kind == "tag" and v in NOENTRY]
        for w, (kind, v) in raw.items():
            if kind != "tag":
                text[w] = v
                failed |= kind == "note"
            elif v == "CRAWL_NOT_FOUND":
                text[w] = "no Etymonline entry"
            elif v not in NOENTRY:
                text[w] = f"READ FAILED ({v})"
                failed = True
        for w, note in (await etym_all(c, fb)).items():
            text[w] = f"WIKTIONARY: {note}"
            failed |= "READ FAILED" in note
        cache |= {w: n for w, n in text.items() if "READ FAILED" not in n}
        with contextlib.suppress(OSError):
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            CACHE.write_text(json.dumps(cache), encoding="utf-8")
    for word in sorted(tags, key=lambda w: age(text.get(w, ""))):
        print(f"{word} {tags[word]} | {text.get(word, 'READ FAILED (no result)')}")
    if failed:
        sys.exit(1)


sys.stdout.reconfigure(encoding="utf-8")
asyncio.run(main())
