---
name: music-lookup-artists
description: "Look up a recording or release: dates, venue, credits, MBID or Discogs match, track list, cover art, cast sheet, tracker extract, every recording of a work, tags.json research, or a bare MusicBrainz or Discogs link. Not for writing tags (audio-tagging)."
---

# Music lookup

**A lookup ends at the first source that answers it.** A page that gives the date and the venue from the booklet is the answer: MusicBrainz has nothing to add to it.

| Task                                                                                                   | Follow                                          |
| ------------------------------------------------------------------------------------------------------ | ----------------------------------------------- |
| One fact: date and venue, credits, label, catalogue number, edition, track list, cover                 | [routing.md](references/routing.md)             |
| A bare link or id: say what it is, by title, artists, label and number, release date and contents      | [sites.md](references/sites.md)                 |
| Every recording of a work, or all that an artist recorded                                              | [sweeps.md](references/sweeps.md)               |
| Cast sheet (composers, orchestras, soloists), or the tracker extract that `file-tracker-request` reads | [extract.md](references/extract.md)             |
| Chapter data of a concert DVD                                                                          | [dvd-tags-json.md](references/dvd-tags-json.md) |

Before the first search of any of them, read [exclusions.md](references/exclusions.md): the banned sites. Before the first query of a site, read its part of [sites.md](references/sites.md): the route that works there, and its traps.

Tags are written by the `audio-tagging` skill. A date found here changes no DATE tag.

## Reaching a page

**MusicBrainz** goes through `toolbox audio lookup` and `scripts/mb_release.py`, which pace, retry and wait out a busy reply. Where neither can run, as in a chat, read the release page `musicbrainz.org/release/<mbid>`; without an id, search for it on that site.

**Any other site** starts at the route that `sites.md` names for it. Where it names none, or that fails, the owner's order is:

- No address yet: the built-in search, then Exa or Tavily scoped to the site that `routing.md` ranks first, Firecrawl search last.
- A known address: a plain fetch, Tavily extract, ZenRows scrape, Firecrawl scrape last.

**The tally gate** (owner's rule) stands before the first Firecrawl call on a site, and before you call a site unreachable: each other family that is connected and can fetch or scrape has a line in the ledger for that site. Those are a plain fetch, Exa, Tavily (search and extract), ZenRows (scrape and browser), Bright Data (fetch, scrape and browser) and Apify. A route that `sites.md` lists as failing there counts as its line, and a Firecrawl route that it names still waits for this gate. The user's own browser comes after Firecrawl, and only while Firecrawl is blocked.

**The ledger** is one running list of the sources that failed this lookup, each with its route and reason. A failed route stays failed; each other route to the same page may be tried once. Every hand-off to an agent carries the whole list, in the briefing of the `web-mcp-routing` skill, with two lines more:

- `RELEASE:` every identifier known: artist, title, label, catalogue number, barcode, MBID or Discogs id.
- `BANNED:` the domains in `exclusions.md`.

That skill also says how to drive each tool. Where the two differ, this one wins.

**The one credential** is the `DISCOGS_TOKEN` environment variable, for `GET api.discogs.com/releases/<id>` alone. Send it in the `Authorization` header and write it nowhere: no file, log, address, citation or briefing.

## Report

- Each value has its citation: the page's address, or the id that you looked up.
- Two sources of the same rank that differ are both reported, in one line. So is a lower rank that you happened to read.
- When every source is used up: `<field>: not found`, with the sources tried, and never a guess. A blocked page is a failed route, and one empty search proves nothing: neither is a zero.

## Upkeep

- A site's facts have one home, `sites.md`; the banned domains have one, `exclusions.md`. `research-rigorously` keeps a copy of the streaming domains that its code reads: change both together.
- `file-tracker-request` reads the extract's fields, and other skills name these files: rename a field or a file together with them.
