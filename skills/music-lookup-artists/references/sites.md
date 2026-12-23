# Sites: routes and traps

A route listed here as failing was measured on that site: it already counts as a failed route. A site refuses by its own choice and can change it, so a route that works again is news for this file.

## MusicBrainz

| Command                                                                      | Prints                                                                                                       |
| ---------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| `toolbox audio lookup --barcode <n>`, `--catno <n>` or `--search "<lucene>"` | Releases that match, at most 100: title, artist, date, barcode, catalogue number, MBID                       |
| `toolbox audio search "<lucene>"`                                            | The same matches with their number of tracks, which helps to pick an edition                                 |
| `toolbox audio lookup --mbid <id or link>`                                   | One release as Toolbox tags it: by track, the composer, conductor, orchestra, soloists, venue, date and work |
| `toolbox audio lookup --work <mbid or title> [--artist <text>]`              | The recordings of a work, its movements included, whose artist credit holds that text                        |
| `toolbox audio lookup --batch <file>`                                        | One release query a line; hits go to `<file>.jsonl`, and a rerun skips the lines already there               |
| `uv run scripts/mb_release.py <id, link or lucene>...`                       | The sessions of each recording: begin, end, place, and the relation that dates them                          |
| `uv run scripts/mb_release.py --json <file> <id or link>`                    | The whole release, with artist types, ids and every credit                                                   |

In Windows PowerShell 5.1 write each quote inside a query as `\"`, or the query falls apart: `--search 'artist:\"Georg Solti\" AND release:\"Symphony no. 5\"'`. PowerShell 7 takes the plain quotes, and so does a `--batch` file.

A plain fetch of the MusicBrainz API gets a 503, which says nothing about the release. Toolbox keeps answers for a week; `--refresh` asks again. More than about three queries go through `--batch`, never through a row of page fetches.

**What `--mbid` leaves out**

- Every disc that is no CD or SACD: an LP, DVD or download comes back with no rows. Read it with `mb_release.py`.
- The catalogue number, barcode and release date: take them from `mb_release.py`, or from the search that found the release.
- The exact dates: it writes a session of March and April 1974 as `1974`. `mb_release.py` keeps both ends.
- Names as credited: it gives sort names, `Solti, Georg`.

**What `--work` leaves out**

- Every session after the first, though `Venue` names each hall, and a date that only a singer, the area or the work carries. `mb_release.py` reads both from the release.
- Singers, narrators and choirs, and who plays or conducts: `Performers` is names alone. `mb_release.py --json` saves every credit.

A work that its composer revised can have an entry for each version, as Bruckner's symphonies do: give `--work` the title, which takes in every entry that matches, or each version's MBID.

**Searching.** The fields are `barcode:`, `catno:` (spaces and case don't matter), `release:` (the title alone), `artist:` and `label:`. A disc titled `Symphony no. 5` is missed by `release:Mahler`, so search `artist:"<conductor>" AND release:"<work>"`. A session is often titled by its movement alone: for every recording of a work, use `--work`, never a title.

**Traps**

- `Symphony no. 9 in D minor` is Bruckner's and Beethoven's. Attribute by the work or the composer credit.
- A release credits the _composer_ on the track, and the performers on the recording. Soloists and ensembles share that credit: tell them apart by artist type. A second conductor of a few discs can land among the soloists.
- Performers turn up as composers. On one Haitink box MusicBrainz made composers of Haitink, two orchestras and two soloists; on Bernstein's Harvard lectures, of Bernstein. Check composers against a retailer's contents list. The rules are in [extract.md](extract.md).
- One box can have several entries. Take the one whose barcode a retailer confirms, and say which. [boxes.md](boxes.md) holds the choices already made.
- A box's release date is the year it was compiled, never a recording date.
- Radio and archive boxes, and the orchestras' own labels (RCO Live, Berliner Philharmoniker, LPO, Berlin Classics' archive series), are often absent. Try the barcode, the catalogue number and the title, report that as "no MusicBrainz entry", and go to Discogs.

Cover: `https://coverartarchive.org/release/<mbid>` lists the images, and answers 404 when there are none.

## Discogs

**Find the release:** a search scoped to `discogs.com` with artist, title, label and catalogue number. Discogs' own search always returns rows, close or not: read the titles before you call one a hit. A bare catalogue number goes in quotes with the word `box`, through Exa: a mirror site's image address often holds the release id (`R-<id>`). A label prefix proves nothing, since one prefix spans many boxes. A hit on `newreleases.discogs.com` can be another edition under another id.

**Read `https://www.discogs.com/release/<id>`:**

1. ZenRows scrape: the track list, the credits and the notes. Read its markdown as text; escaped as JSON, it breaks patterns.
2. Tavily extract, `advanced`: title, artists, label, number and date alone.
3. Exa by id or exact title: a snippet.
4. Firecrawl scrape: everything. Try once more when a shell comes back.

A plain fetch, Tavily `basic` and ZenRows `extract` fail there.

**Box dates** are in the `notes`, copied from the booklet: `CD 12 44:27`, then `Recording: <place>, January 27, 1979 [1-15]; September 25, 1978 [16]`. The brackets are tracks, and one block can cover several discs. The API call that `SKILL.md` allows returns `notes` whole; it refuses a call without the token. Discogs has no other recording dates but `Recorded At` credits.

**Credits** are free text roles, and a main artist has none, so tell an ensemble by its name. Boxes are under-credited: use Discogs for the track list and the split by disc, not as the full cast.

## AllMusic

Tavily extract, ZenRows scrape, then Firecrawl; a plain fetch gets 403. In the credits tab each row is a name and its roles, separated by commas: judge each role. It lists no composers.

## Retailers and reviews

| Site                                                                                                                                     | Gives                                                                                                    | Route and traps                                                                                                                                                                                                            |
| ---------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| MusicWeb International (`musicwebinternational.com`; its archive, with the older reviews and box contents, `musicweb-international.com`) | `rec.` lines with date and venue for each work; contents pages of boxes, under `/classrev/<year>/<Mon>/` | The snippet often has the line. Then a plain fetch in text mode, or Firecrawl: Tavily extract returns menus only, and old pages fail over https                                                                            |
| Presto (`prestomusic.com/classical/products/<id>--<slug>`)                                                                               | `Recorded:` and `Recording Venue:` for each work, label, number, contents; new boxes first               | The snippet often has the lines. The page refuses a plain fetch; Firecrawl reads it. A search that finds nothing shows the shop's front page. Its `og:image` address is base64 JSON: set `width` to 800 for a larger cover |
| Europadisc (`europadisc.co.uk/classical/<id>/<slug>.htm`)                                                                                | Contents by disc                                                                                         | Refuses a plain fetch, however often: go on in the owner's order                                                                                                                                                           |
| Horizons (`horizonsmusic.co.uk/products/<slug>`)                                                                                         | Contents by disc, `CD n` with timings                                                                    | A shop for every genre: a search that finds nothing returns unrelated products                                                                                                                                             |
| Clicmusique                                                                                                                              | `Recording :` and `Location :` lines                                                                     |                                                                                                                                                                                                                            |
| classite.com                                                                                                                             | Performers, venue and date for each work; archive boxes                                                  |                                                                                                                                                                                                                            |
| abruckner.com                                                                                                                            | Every Bruckner recording                                                                                 | ZenRows scrape; Tavily extract returns menus only                                                                                                                                                                          |
| Gramophone                                                                                                                               | Reviews                                                                                                  | The site refuses every fetch. Its old issues are on archive.org as scanned text, which Firecrawl's library searches: provider `archive-org`, `search_text`, then `get_text` with the query. The text has reading errors    |
| jpc.de                                                                                                                                   |                                                                                                          | Refuses every fetch: go to the next source                                                                                                                                                                                 |

Firecrawl's library also has Discogs (`discogs-com`: search, release with roles and notes) and early cylinders (`cylinders-library-ucsb-edu`). It is Firecrawl, so it comes last, and it bills each read.

## Labels' own pages

- Naxos lists a distributed label at `naxos.com/individuallabel?labelid=<code>`, Orfeo as `OFO`. Tavily extract reads it.
- `orfeomusic.de/CatalogueDetail/?id=<number>` is drawn by script, and comes back empty at times: Firecrawl, and once more before you call it empty.
- `haensslerprofil.de/shop/` has the full track list with timings.

## Leads, never sources

- A blog's `Label :` line can be wrong. Take the label from a database or a retailer.
- A forum post (TalkClassical, Reddit) needs a database, retailer or catalogue behind each value.
- WorldCat needs a sign-in: leave the OCLC number out rather than guess it.

Cut tracking off an address you cite (`#:~:text=`, `srsltid`): the id alone resolves.
