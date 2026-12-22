# Lookups

Every fetch goes through the `web-mcp-routing` skill, plain read first; it says what to do when a route fails. A failed fetch, an empty page or a page of boilerplate shows nothing about the word: go to the next source. A certificate error is a failed fetch, never a check to switch off.

## Native script

Copy the lines from a page that has this song in the script the sheet needs.

- A Rekhta poem is at `https://www.rekhta.org/nazms/<slug>`, with `?lang=ur` for Urdu script and `?lang=hi` for Devanagari; it needs a route that renders JavaScript. A guessed `/ghazals/<slug>` lands on the general index, and the couplet above the title belongs to another poem.
- `gaana.com` and WordPress lyric pages answer a plain read; `hamariweb.com` and `smule.com` sit behind a JavaScript challenge.

When no page has the song in that script, write the lines in it yourself.

## Etymologies

### Which dictionary

| The word is                    | Read, in this order                                                                                                     |
| ------------------------------ | ----------------------------------------------------------------------------------------------------------------------- |
| Persian or Arabic, as most are | Platts, then Steingass; Lane's _Arabic-English Lexicon_ to state an Arabic root                                         |
| Indic (Sanskrit or Prakrit)    | Turner's CDIAL or McGregor's _Oxford Hindi-English Dictionary_. Platts is out of date on this layer: use its sense only |
| Turkic, or anything else       | Platts                                                                                                                  |
| Disputed between the above     | _Urdu Lughat_ (Urdu Dictionary Board)                                                                                   |

Wiktionary can point the way, but never stands as the only source.

### Where

| Source                    | Address                                                                                                                                             |
| ------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| Platts                    | `https://dsal.uchicago.edu/cgi-bin/app/platts_query.py?qs=<headword>&searchhws=yes&matchtype=exact`                                                 |
| Steingass                 | `https://dsal.uchicago.edu/cgi-bin/app/steingass_query.py?qs=<headword>&searchhws=yes&matchtype=exact`                                              |
| CDIAL                     | `https://dsal.uchicago.edu/dictionaries/soas/`                                                                                                      |
| Rekhta Dictionary         | `https://www.rekhtadictionary.com/search?wref=rweb&keyword=<Urdu script>`, or `https://www.rekhtadictionary.com/meaning-of-<roman>`: origin, senses |
| Platts' text on Hawramani | `https://urdu.hawramani.com/<Urdu script>`: carries an Origin tag                                                                                   |

- `<headword>` is native script, never roman. Ask Platts for the Urdu and the Devanagari spelling at once, since either may hit where the other misses.
- No rows on `matchtype=exact` often means that the dictionary spells the word another way: repeat it with `matchtype=default`.
- Platts puts the etymology in square brackets, with a letter for the language; its front matter has the key.

### Confirmed or not

The dictionaries at `dsal.uchicago.edu` share one host, and Hawramani copies Platts, so agreement among those is one source. An etymology is **confirmed** when a second source, such as Rekhta Dictionary, gives the same origin language.

| Read                   | Write                                                        |
| ---------------------- | ------------------------------------------------------------ |
| Two sources that agree | The clause                                                   |
| One source             | The clause as that source has it, then `(unverified)`        |
| None                   | `Etym: <language> (unverified)`, the language as you know it |

State only the steps a source states. Most Arabic words reached Urdu through Persian, but write "via Persian" only when the source does or the form itself is plainly Persian. A root, an older form or a "from X meaning Y" that no source gives stays out: a bare language is worth more than a confident wrong chain.

### The clause

One clause, in plain ASCII: source language, original form, then core sense or root. Roots are plain letters with hyphens, ain and hamza left out.

- `Arabic firaaq, from root f-r-q "to separate"`
- `Persian dasht "plain, wilderness"`
- `Turkish/Chagatai <form> "<sense>"`
- `Persian-Arabic compound: shab (Persian "night") + hijr (Arabic "separation")`
