---
name: language
description: "Word research: synonyms, archaic or obscure words for a sense, where a word comes from and when, whether two words are related, or a book passage that uses a word."
---

# Language

Everything you report (each candidate, root, date, label and quotation) comes from a source **read** in this run, never from memory. What was not read stays a named gap.

```
uv run "<skill dir>/scripts/language.py" "<word or phrase>"             # it, plus up to 40 candidates related by meaning
uv run "<skill dir>/scripts/language.py" "<word>, <word>, ..."          # only those words
uv run "<skill dir>/scripts/language.py" --attest "<word or phrase>"    # book passages that use it
```

`<skill dir>` is the folder that holds this file. The script needs `uv pip install httpx` once. Quote the whole list, and run it with no pipe: the output is already cut to fit. Keep the case that is meant: `March` is not `march`.

| Asked for                                      | Do                                             |
| ---------------------------------------------- | ---------------------------------------------- |
| Synonyms, or related, archaic or obscure words | [The list](#the-list)                          |
| Where a word comes from                        | [The deep dive](#the-deep-dive), then the list |
| Whether words are related                      | [The comparison](#the-comparison)              |
| A passage, quotation or attestation            | [The passage](#the-passage)                    |

## Read or not read

| Output                                                              | Means                                                                                                                                                 |
| ------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| `READ FAILED (<tag>)`, exit 1                                       | Not read. Report which source and which word; whether an entry or a passage exists is unknown.                                                        |
| `DATAMUSE FAILED`, exit 1                                           | The candidates were not read, so there is no list to give. Report that with what was read of the word itself.                                         |
| `[not rendered]`                                                    | A piece of that entry was not read. Read its page, or report the gap.                                                                                 |
| `[…]`                                                               | More stands on the page: the script cut a candidate's entry, or left out a box such as a family tree.                                                 |
| `(redirects to <word>)`                                             | The etymology is that word's. Name it.                                                                                                                |
| `no Wiktionary entry`, `no English etymology`, `no etymology prose` | Read, and nothing there under that spelling and case. Answer for the word as typed: `perpend` is not a slip for `prepend`. |

An entry's page is `https://en.wiktionary.org/wiki/<word>`. Where two sources disagree, report both.

## The list

1. **Run** the word alone. Each line is a candidate, its tags (parts of speech with the commonest first, `syn`, and `f:` for uses per million words) and its Wiktionary etymology.
2. **Pick** up to 20 that fit the sense and part of speech asked. Return fewer rather than a loose associate (`demanding` for "urge"), and take a phrase only when a phrase was asked. For "obscure" or "archaic", start from the low `f:` and keep the words that their Wiktionary or Etymonline page marks archaic or obsolete. Age is no guide: `like` and `want` are Old English. Run the picks that hold `[…]` once more, as one typed list, which prints them whole.
3. **Date** each pick: read `https://www.etymonline.com/word/<word>` through the `web-mcp-routing` skill, since the site answers a plain client with a 403. Take the date given for the sense and part of speech asked, which may not be the first on the page. Give each word one status:
   - `dated: Etymonline`
   - `undated: Wiktionary only`, and why: page not read, no entry, or no date for this sense.
4. **Order** the dated words: those marked archaic first, then the rest, each group oldest first. The undated follow.
5. **Write** each word on one line: date, status and lineage, oldest stage first. Condense the lineage from the etymology that matches the sense (`[Etymology 2]`), without its markup and cross-references.

Done when every word has a status, and a lineage from an entry you read or its named gap.

## The deep dive

Give the word's root, its lineage and its dates, then name each source you checked and each you could not read. The typed word's own line in the list's run holds its Wiktionary etymology whole; its Etymonline page, read as in step 3, holds the dates.

## The comparison

Run the words as one typed list. Say they are related only when each entry shows the shared root, and unrelated only when the entries show different ones; otherwise say that the pages read do not settle it. A likeness in sound or spelling is no evidence, for `salary` and `salt` as for any other pair.

## The passage

`--attest` prints up to 5 passages in search order that hold the form as typed, in any letter case. Report the first that uses the word in a sentence of the language asked about, past any word list, definition or OCR noise: work, author, passage as printed, date with its label, link and `Source` URL. Quote only what the run printed.

Call it the first one found, never the earliest use: the date is the scanned edition's, and a play or poem in it can be far older. When none of the printed ones fits, or the run prints `No qualifying passage`, say so for the hits it counts and no further.
