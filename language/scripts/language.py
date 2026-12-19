"""Fetches synonym candidates, Wiktionary etymology entries and attestation passages; the agent judges.

Every source is keyless. SKILL.md quotes the output markers verbatim (READ FAILED (<tag>), DATAMUSE FAILED,
Source: Wiktionary, No qualifying passage): change script and skill together, or failure handling breaks.
"""

import asyncio
import re
import sys
from html import unescape

import httpx

AGENT = {"User-Agent": "language-skill/1.0"}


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
    print("Source: Wiktionary")
    for word in words:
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
        return await wiktionary(c, tags, failed)


sys.stdout.reconfigure(encoding="utf-8")
asyncio.run(main())
