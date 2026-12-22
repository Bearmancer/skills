# Sweep: every recording of a work, or of an artist

The sites in `sites.md` are the floor, never the boundary (owner's rule). A sweep ends when each _kind_ of source is used up, not when a list is.

1. **Base list.** MusicBrainz first: `toolbox audio lookup --work <mbid or title> --artist <name>`, or `--batch` with one release query a line. For all that an artist recorded, search `artist:"<name>"`; a search returns 100 matches at most, so at 100 split it by `label:` or `date:`. Then Discogs, then box reviews on MusicWeb and classical.net for what a box claims to hold. Done when every matched row is read, not the first page alone.
2. **Media kinds.** Look for each of these, whatever the request says:
   - studio, live, radio broadcast, television or platform broadcast
   - video: DVD, Blu-ray, VHS, LaserDisc and VHD, of every region, Japan's too
   - digital-only releases, through their Discogs or MusicBrainz entries
   - bootlegs and unofficial issues: a Discogs unofficial entry or a marketplace listing is evidence, a forum post is a lead

   Done when each kind has a row, or a zero that names the routes tried.
3. **Scavenge** beyond the listed sites: new domains, sources in other languages, label catalogues, broadcast archives, marketplaces, national libraries, the catalogues of video platforms. Done when a round over these brings no new recording.
4. **Japan,** which is a first source and no fallback: the section below. Done when every label of the roster has been searched.
5. **Merge.** One row is one performance: trace each issue to its session, and give a reissue no row of its own. Every row has ensemble, date and source, or `not found` with the ledger.

## Japan

Search in Japanese: the artist and the work in katakana, and the numbers that Japanese and German catalogues use. Schubert's D. 944 is `第7番`, `第8番` or `第9番` there, `ザ・グレート` by name. A Japanese catalogue number is first-rank evidence that a carrier exists. Universal's Japanese pages are banned like its others, so its issues come from the shops.

| Site                                                                               | Gives                                                                               | Route                                                                                      |
| ---------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| cadenza-cd.com                                                                     | Japanese import numbers (`HEL-`, `ORFEOR-`), full track lists for Helicon and Orfeo | Plain fetch                                                                                |
| hmv.co.jp                                                                          | Japanese release dates and distributors                                             | Tavily extract; the text comes garbled but readable. Exa returns nothing for product pages |
| hifido.co.jp, lpshop-b-platte.com, eterna-trading.jp, recordsound.jp               | Used records, with pressing, country and number                                     | Plain fetch                                                                                |
| billboard-japan.com                                                                | Artist pages                                                                        | ZenRows scrape; a plain fetch returns a shell                                              |
| diskunion.net                                                                      | Used stock, artist pages                                                            | Slow: allow a minute                                                                       |
| auctions.yahoo.co.jp, jp.mercari.com, paypayfleamarket.yahoo.co.jp                 | That a Japanese pressing exists                                                     | The listing is drawn by script; the count is in the page's meta description                |
| lddb.com                                                                           | LaserDiscs and VHD                                                                  | A bot check stops ZenRows, Exa, Tavily and a plain fetch: Firecrawl                        |
| tower.jp                                                                           | Shop                                                                                | Refuses a plain fetch: take the next route                                                 |
| Label pages: King Records, Nippon Columbia, Opus Kura, Exton, Fontec, Cryston, ALM | Their own catalogue                                                                 | Tavily search scoped to the site                                                           |

**Labels to sweep on every Japanese pass** (owner's rule): King Records and King International; Nippon Columbia (Denon); Toshiba-EMI; Sony Music Japan; Universal Music Japan; Pony Canyon; Victor Entertainment (JVC); Warner Music Japan; BMG Japan; Nippon Grammophon and PolyGram Japan; Naxos Japan; Exton and Octavia Records; Cryston; Fontec; ALM Records; Camerata Tokyo; Opus Kura; Meister Music; Altus; Triton; Apollon; Extreme; Seven Seas; Helicon and Orfeo through Cadenza.

Check a label's number prefix on a page before you cite it, and never make one up.
