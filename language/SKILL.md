---
name: language
description: "Synonyms, etymology, word origins, related words, archaic alternatives, literary attestation."
---

# Language

```
uv run "$HOME/.claude/skills/language/scripts/language.py" "<word or phrase>"
uv run "$HOME/.claude/skills/language/scripts/language.py" "<word>, <word>, ..."
```

SKILL.md invokes the script by its installed path under `~/.claude/skills`, so moving the script breaks these commands: change the path here in the same edit.

It needs `uv pip install httpx` once. Run it bare: output is capped at ~41 lines, and piping through `grep` is guard-blocked.

One word prints it plus 40 Datamuse candidates (`ml`: related by meaning; tags give part of speech, `syn` and frequency). Several comma-separated words print only those. Case stays as typed ("March" is not "march"). The output starts `Source: Wiktionary`, and each line is that page's English etymology prose in script order, which seldom dates first use. `READ FAILED (<tag>)` and `DATAMUSE FAILED` are failures, not missing entries: either exits 1; report what was not read, never "no entry". Needs `httpx` (`uv pip install httpx`).

You do the judging: pick the 20 that fit the sense and part of speech asked, write each etymology as a lineage, and say two words are related only when both entries show the shared root. Take nothing from memory.

## Dates: fetch Etymonline for each chosen word

For each chosen word, fetch `https://www.etymonline.com/word/<word>` with the `web-mcp-routing` skill (read a known URL). Take the first attestation date for the sense asked from that page and order the 20 oldest first, archaic words first. State one of these per word:

- `dated: Etymonline`: the page was read and gave a date for the sense asked.
- `undated: Wiktionary only`: the page could not be read or has no entry for the word; say which. Place the word after the dated ones and never fill its date from memory.

## Anti-patterns

- **Trusting the script's order.** The script does not sort by date. Order the words by the dates read from Etymonline, each checked against the sense asked: an entry's first date may belong to another part of speech or sense.
- **Mistaking age for obscurity.** `like`, `want` and `hope` are Old English and common. For "obscure" or "archaic", drop high-frequency words (the `f:` tag) and prefer entries marked archaic or obsolete.
- **Padding to 20.** Datamuse returns loose associates (`strongly`, `demanding` for "urge"). Drop them; return fewer.
- **Wrong part of speech.** Entries run all senses together. Use the tags to keep verbs with verbs, and cite the matching section.
- **Phrase noise.** Candidates include multiword phrases. Drop them unless a phrase was asked, and keep only entries whose part-of-speech tag (`md=p`) matches the sense.
- **Stating relatedness from sound or spelling.** `salary`/`salt` needs both entries showing the shared root. `perpend` is not `prepend`. Answer for the word as typed.
- **Filling gaps from memory.** A page that could not be read is not proof of no entry. Report disagreements between sources.
- **Dumping raw text.** Condense each entry to one lineage, oldest stage first, with no `{{...}}` markup, cross-references or "Related:" tails.
- **Fetching Etymonline outside `web-mcp-routing`.** A plain fetch gets a Cloudflare 403; take the route from that skill.

## A passage that uses the word

For a book passage, quotation or attestation of a word, run this instead of the list:

```
uv run "$HOME/.claude/skills/language/scripts/language.py" --attest "<word or phrase>"
```

It prints up to 5 passages that literally contain the form as typed, in search order. Report the first one that uses the word in a sentence of the language asked about, skipping word lists, definitions and OCR noise: work, author, passage as printed, date with its label, link and `Source` URL. Quote only what the run printed. It is the first one found, never the earliest use, and a play or poem in a later edition is older than the date shown. `READ FAILED` (exit 1) means the search was not read; report that, never "no passage". "No qualifying passage" covers only the hits it counts.

## Where a word comes from only

When asked only where a word comes from, answer in this order:

1. A deep dive on that word: its root, each source checked, and dates. Take the word's own line from the same single-word run that feeds the 20-term list. The script cuts each entry to 700 characters, so read the English Etymology section of `en.wiktionary.org/wiki/<word>` in full. Name each source checked, and any you could not read.
2. The usual 20-term list, as above.
