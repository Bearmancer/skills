# Rank 1970s titles by quality

Editorial signals stand in for quality, because IAFD has no user rating. The weights are a prototype: they put four famous titles on top of a sample of about a hundred, which is the easy case. Say so with every list, and calibrate on a larger held-out set before you call a ranking authoritative.

## Run it

1. **Pool.** Take the IAFD person page of each roster performer, keep the rows from 1970 to 1979, and merge them by title id. Read the HTML and its `table.table`: markdown output does not tie a row to its title id reliably.
2. **Read each title page,** `https://www.iafd.com/title.rme/id=<uuid>`. Skip a stub, which has neither minutes nor performers, and a loop of 10 minutes or less: loops carry no signal at all.
3. **Score and sort,** highest first.
4. **Test it.** Without being named, each title of the held-out list below that is in the pool must outrank nine in ten of the pool's other titles.

## Score

`2 * avn500 + honors + min(external_reviews, 10) / 2 + best_magazine_score / 2`

| Term                  | On the title page                                                                                                                          |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| `avn500`              | 1 when Honors and Awards lists `AVN 500 Greatest Adult Films`, else 0                                                                      |
| `honors`              | Number of award headings, such as `AFAA Awards, 1976`; several wins under one heading count once, and the AVN 500's own heading counts too |
| `external_reviews`    | Review lines under External Reviews (Adult DVD Talk, RAME and others)                                                                      |
| `best_magazine_score` | Highest number under Magazine Reviews (Adam Film World, Hustler Erotic Video)                                                              |

Check your reading on The Opening of Misty Beethoven: 5 award headings, more than 10 review lines, a best magazine score of 5 and the AVN 500 make 14.5.

Coverage of the decade is thin: with the loops left out, about half of the titles have a magazine review, a little fewer an external review, and one in six any honor. A zero means that nobody wrote about it there, not that it is bad. IAFD gives no release date for these titles, only a year.

## Held-out titles

The Opening of Misty Beethoven, The Devil in Miss Jones, Debbie Does Dallas, Behind the Green Door. IAFD covers Western releases, so a held-out title from another market needs another source.

Wikipedia adds canon lists that a plain fetch can read: `Golden_Age_of_Porn`, `XRCO_Award`, and `List_of_members_of_the_XRCO_Hall_of_Fame`, whose Films section names titles. It has no page for the AVN 500, so read that honor off each IAFD title.
