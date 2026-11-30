---
name: language
description: Synonyms, etymology and word origins, whether two words are related, archaic or anachronistic terms, and formal alternatives for words or verbal phrases/idioms. Use whenever the user asks for synonyms, "another word for", "terms for X", word origins, "where does X come from", "is X related to Y", "X == Y?", fancier/formal/older words, or a better way to say a phrase, even if they never say "thesaurus" or "etymology", and even when you think you know the answer, because popular word origins are often wrong. When nothing is specified, presume synonyms. Fetches dated etymologies for ~40 candidate terms per run; you pick the 20 and order them as lineages. Also use for literary attestation, meaning a published passage, quotation or example from a book that uses a word.
---

# Language

```
uv run "$HOME/.agents/skills/language/scripts/language.py" "<word or phrase>"
uv run "$HOME/.agents/skills/language/scripts/language.py" "<word>, <word>, ..."
```

Run the command bare: the output is already capped at ~41 lines, and piping it through `tail`/`grep` is guard-blocked.

One word prints it plus 40 Datamuse candidates (`ml`: related by meaning; tags give part of speech, `syn` and frequency). Several comma-separated words print only those. Case stays as typed ("March" is not "march"). With `EXA_API_KEY`, each line is the opening of the Etymonline page (all parts of speech run together); a word Etymonline does not serve falls back to Wiktionary and its line is prefixed `WIKTIONARY:`, and "no Etymonline entry" means the site has no page. Fetched lines are cached per word in `~/.cache/language-etym.json` — only uncached words are fetched, in chunks of 10 with one retry; delete the file to force a refetch. Without `EXA_API_KEY`, the output starts `Source: Wiktionary` and each line is that page's English etymology prose, which seldom dates first use. `READ FAILED (<tag>)` and `DATAMUSE FAILED` are failures, not missing entries: any of them exits 1; report what was not read and never call it "no entry". Needs `httpx` (`uv pip install httpx`); `EXA_API_KEY` is optional; never print the key.

You do the judging: pick the 20 that fit the sense and part of speech asked, order them oldest first by first attestation (archaic words come first), write each etymology as a lineage, and say two words are related only when both entries show the shared root. Take nothing from memory.

## Anti-patterns

- **Trusting the script's order.** It sorts by the first date it finds, which may belong to another part of speech or sense. Check each date against the sense asked, then re-sort.
- **Mistaking age for obscurity.** `like`, `want` and `hope` are Old English and common. For "obscure" or "archaic", drop high-frequency words (the `f:` tag) and prefer entries marked archaic or obsolete.
- **Padding to 20.** Datamuse returns loose associates (`strongly`, `demanding` for "urge"). Drop them; return fewer.
- **Wrong part of speech.** Entries run all senses together. Use the tags to keep verbs with verbs, and cite the matching section.
- **Stating relatedness from sound or spelling.** `salary`/`salt` needs both entries showing the shared root. `perpend` is not `prepend`. Answer for the exact word typed.
- **Filling gaps from memory.** "no Etymonline entry" is not proof of absence; a `WIKTIONARY:` line is that fallback's prose. Report disagreements between sources.
- **Dumping raw text.** Condense each entry to one lineage, oldest stage first, with no `{{...}}` markup, cross-references or "Related:" tails.
- **Fetching etymonline.com directly.** Cloudflare returns 403. With a key, the script reads it through Exa.

## A passage that uses the word

When the user asks for a book passage, quotation or attestation of a word, run this instead of the list:

```
uv run "$HOME/.agents/skills/language/scripts/language.py" --attest "<word or phrase>"
```

It prints up to 5 passages that literally contain the exact form typed, in search order. Report the first one that uses the word in a sentence of the language asked about, skipping word lists, definitions and OCR noise: work, author, passage as printed, date with its label, link and `Source` URL. Quote only what the run printed. It is the first one found, never the earliest use, and a play or poem in a later edition is older than the date shown. `READ FAILED` (exit 1) means the search was not read; report that, never "no passage". "No qualifying passage" covers only the hits it counts.

## Where a word comes from only

When the user asks only where a word comes from, give one answer, in this order:

1. A deep dive on that word: its root, each source checked, and dates. Take the word's own line from the same single-word run that feeds the 20-term list. The script cuts each entry to 700 characters, so read the English Etymology section of `en.wiktionary.org/wiki/<word>` in full. Name each source checked, and any you could not read.
2. The usual 20-term list, as above.
