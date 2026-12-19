# Quality ranking for 1970s titles

Rank a title pool by editorial signals, so a roster-to-great-titles run reuses one formula. Measured 2026-12-11 on IAFD. The formula is a prototype checked on four held-out titles, not a calibrated model. Re-measure before relying on a figure.

## Run it

1. Build the pool. Take IAFD person pages of the roster's performers, keep filmography rows dated 1970-1979, and dedupe by title id. Fetch the rendered HTML (not markdown) and keep only `table.table`: markdown output does not link rows to title ids reliably. The 2026-12-11 sample used a fetch route since purged; re-measure on `web-mcp-routing` rung 3 and record the route here.
2. Fetch each title page `https://www.iafd.com/title.rme/id=<uuid>` as HTML; markdown works for one page. Skip stub pages, which have no minutes and no performers.
3. Read the five signals below, score, then sort descending.
4. Hold out known classics, check they retrieve unnamed, and record the date and sample in this file.

## Signals

IAFD title page, measured on 98 non-stub 1970s titles (a random draw from 828 pooled titles, seed 20261211, plus four held-out titles):

| Signal                                                       | Titles with it | Share |
| ------------------------------------------------------------ | -------------- | ----- |
| Magazine review (`Adam Film World`, `Hustler Erotic Video`)  | 31             | 31.6% |
| Any `Honors and Awards` entry                                | 9              | 9.2%  |
| `AVN 500 Greatest Adult Films` honor                         | 4              | 4.1%  |
| At least 1 external review line (Adult DVD Talk, RAME, CAVR) | 26             | 26.5% |
| At least 5 external review lines                             | 7              | 7.1%  |
| Release date present                                         | 0              | 0.0%  |

- External review lines: median 0, maximum 22. IAFD has no user-rating field.
- 41 of the 98 titles are 10-minute loop pages; none carries a magazine review, honor or external review. Among the other 57, 31 carry a magazine review. Drop runtimes of 10 minutes or less before ranking, or report coverage per class.
- Wikipedia lists `Golden_Age_of_Porn`, `XRCO_Hall_of_Fame` and `XRCO_Award` fetch statically. `AVN_500_Greatest_Adult_Films` 404s, so the AVN 500 honor is readable per title on IAFD only. The XRCO Hall of Fame page lists people, not titles.

## Formula (prototype)

`score = 2 * avn500 + honors_count + min(external_review_lines, 10) / 2 + best_magazine_score / 2`

`best_magazine_score` is the highest numeric score among the magazine lines. Weights were set once from the signal inventory and not fitted to the held-out titles.

## Check on held-out titles

Of ten named classics, four exist on IAFD under those names and six do not (`Radha`, `Marilyn and Jackie`, `The Married Woman`, `Boogie Woogie Doll`, `Teenage Lesbian`, `Sexual Nurse in White`: title search returns only later or unrelated titles). IAFD coverage is Western release data, so a held-out title from another market needs another source.

| Held-out title (IAFD year)            | Score | Rank of 98 | External lines | AVN 500 |
| ------------------------------------- | ----- | ---------- | -------------- | ------- |
| The Opening of Misty Beethoven (1975) | 14.5  | 1          | 16             | yes     |
| The Devil in Miss Jones (1973)        | 13.5  | 2          | 13             | yes     |
| Debbie Does Dallas (1978)             | 12.0  | 3          | 22             | yes     |
| Behind the Green Door (1972)          | 9.5   | 4          | 7              | yes     |

Unnamed finds in the top 10: Barbara Broadcast (1977, rank 5), Taxi Girls (1979), China Girl (1974), Teenage Twins (1976), Autobiography of a Flea (1976), Legend of Lady Blue (1978).

Limits: four positives and a 98-title sample cannot calibrate weights or give precision and recall. The four held-out titles are also the best-known titles in the pool, so a high rank is the easy case. Calibrate on a larger held-out set before publishing a ranked list as authoritative. Calibration date: not yet calibrated; prototype run 2026-12-11.
