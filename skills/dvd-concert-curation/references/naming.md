# Names

`scripts/names.py` refuses what a name may not contain, and `scripts/namecheck.py` lists it. A nickname without quotes passes both; one in brackets does unless `NICKNAMES` there has it. The merge plan makes these names from `tags.json`; for a cut you write them.

| File                         | Name                                                  |
| ---------------------------- | ----------------------------------------------------- |
| Work                         | `<Surname>'s <Work> - <Performers> (<Year>).mkv`      |
| Song (pop, rock)             | `<Song> - <Artist> (<Year>).mkv`                      |
| Talk or interview            | `<Person or topic> interview - <Person> (<Year>).mkv` |
| Documentary, rehearsal, film | `<Title> - <Person> (<Year>).mkv`                     |
| Unidentified clip            | What is visible in it                                 |

- **Work:** the composer by surname alone, with `'s`, then the title with its opus number. No key, no nickname, no track number.
- **Performers:** soloists, conductor, orchestra, from `tags.json` and never from a file name. Two are joined by `and`, more by commas. A soloist belongs only to the works they play in.
- **Year:** the performance's, never the release's. When it is unknown, leave it out and flag it.
- **Accents** stay, in the name, the titles and the chapters.
- **`"` becomes `“ ”` and `:` becomes `꞉`** (U+A789) in names and titles. Chapter names keep the original characters.
- **Too long a path:** drop the opus number, then the orchestra, then whole words of the work. The surname and the year stay.

## Chapters

One per movement, with the number as `tags.json` has it (`1. Allegro con brio`), so a gap in the numbers shows a movement that is missing. A work of one part has its own title there, without a number. The order is the film's. Marks come from the source, never from lengths.

| `kind`                                  | Goes                                      |
| --------------------------------------- | ----------------------------------------- |
| applause, encore                        | Into the work before it, as a chapter     |
| intro (a title card or credits too)     | Into the work after it, or else before it |
| talk, interview, documentary, rehearsal | A file of its own, in `<spoken>`          |
| trailer                                 | Nowhere                                   |

## Disc folders

`<years of recording> - <title printed on the disc>`: `1975 - …`, `1967 to 1970 - …`. A month (`1983-09`) is allowed and never needed. A disc without a usable title gets one that says what is on it. The works of one disc lie directly in its folder. Only a set of several discs has a subfolder for each, with the years on the top folder alone.
