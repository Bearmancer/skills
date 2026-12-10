# Routing matrix

Find the row for the metadata need. Query its sources in rank order, and move down a rank only when the current source has no row, is blocked, or lacks the field. Say which source failed, and append it to the failure ledger. Bans: `exclusions.md`. Per-site traps and page patterns: `sites.md`. How to drive the search MCPs: `mcp-playbook.md`.

## Stop rule (every row)

- **Stop** when the row's stop condition holds. Report the value with its citation. Do not cross-check a lower rank unless the owner asks for a cross-check.
- **Conflict**: if two sources at the same rank disagree, report both values with their citations in one line. Never pick one silently. A lower rank consulted anyway is reported the same way, in one line.
- **Exhausted**: if every rank has been tried, report `<field>: not found` and list the sources tried. Never guess a value.
- **Fact versus write**: a fact question ends at the stop condition. A tag write follows the `audio-tagging` skill (Claude Code only), and DATE stays as Toolbox writes it, even when a higher rank here disagrees.

## Matrix

| Need                                               | 1                                                                                            | 2                                                                                           | 3                                                                                  | 4                                                                                | 5                                                              | Stop when                                                                                                                                        |
| -------------------------------------------------- | -------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- | -------------------------------------------------------------------------------- | -------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| Release identification (MBID, Discogs id, edition) | `toolbox audio lookup --barcode/--catno/--search` (`sites.md`)                               | Discogs release search via Exa/Tavily scoped to `discogs.com`, then scrape the release page | Presto (newest boxes appear here first)                                            | Europadisc / Horizons                                                            | -                                                              | One release whose disc and track layout matches the files or the asked box. When several editions exist, record which edition you chose and why. |
| Credits / cast sheet                               | MusicBrainz release credits (`toolbox audio lookup --mbid` or release page)                  | Discogs release page credits via MCP scrape (under-credits boxes)                           | AllMusic credits tab via Firecrawl (never lists composers)                         | Retailer contents (Presto, Europadisc, Horizons)                                 | MusicWeb review                                                | Every name traces to a credit line. When a second source was used, it is reconciled.                                                             |
| Recording date and venue                           | MusicWeb contents list or review `rec.` lines                                                | Retailer contents (Presto, Europadisc), booklet notes                                       | Allowed label catalogue page (Naxos, Orfeo, Hänssler, CPO, Hyperion, Chandos, BIS) | MusicBrainz recording relations (`begin`/`end`, `recorded at` place; `sites.md`) | Discogs release notes / `Recorded At` credits                  | Date and venue for the asked work, both from one source.                                                                                         |
| Track list / contents                              | MusicBrainz media + tracks (`toolbox audio lookup --mbid`)                                   | Discogs tracklist via MCP scrape                                                            | Europadisc / Horizons                                                              | MusicWeb contents page                                                           | Presto, then AllMusic                                          | Every disc's contents listed, with the per-disc split confirmed.                                                                                 |
| Label and catalogue number                         | `toolbox audio lookup --mbid/--catno`                                                        | Discogs                                                                                     | Presto                                                                             | Allowed label catalogue                                                          | -                                                              | Label and catalogue number from a database or a retailer, never from a blog post.                                                                |
| Cover image                                        | Cover Art Archive (`coverartarchive.org/release/<mbid>`)                                     | Discogs `og:image`                                                                          | Presto (resize trick in `sites.md`)                                                | Europadisc / Horizons                                                            | -                                                              | HTTPS 200 with an image content-type. OPS needs a rehosted copy of any Discogs image.                                                            |
| DVD / concert-video chapter data                   | The disc folder's `tags.json` and its scans (`Scans\`)                                       | Allowed video-label catalogue (Arthaus, Unitel, C Major), medici.tv                         | Venue archives (Southbank, Concertgebouw, RFH)                                     | Reviews (MusicWeb, NRC)                                                          | Retailer track lists (CDJapan, Oricon), then duration matching | Every chapter has a value with `confidence` and `evidence`, or a flag for the owner (`dvd-tags-json.md`).                                        |
| Discography sweep (who/what/when across a corpus)  | `toolbox audio lookup --batch` / `--work` — paced JSON per release or recording (`sites.md`) | MusicWeb / classical.net box reviews for coverage claims                                    | Discogs release pages via Firecrawl                                                | -                                                                                | -                                                              | Every work in the asked corpus has ensemble + date from the script, or is reported not found with the ledger. Never a fetch series.              |

A need not in the matrix: use the release-identification order and propose the new row in the reply.

## Failure ledger

- Every failed source is appended with its route and reason: `<site> via <tool/route>: <reason>`.
- The whole ledger travels with every Exa/Tavily/Firecrawl delegation, together with the banned list and the next candidates (`mcp-playbook.md` template, seed in `failures.md`).
- A failed route is never retried. The same URL through a different route (Tavily extract → Firecrawl scrape) is a new route, allowed once.

## Finding and fetching pages

MCPs first: Exa, Tavily and Firecrawl before the built-in web search/fetch. The built-ins are the fallback when an MCP is not connected or its route failed.

- Discovery, static pages, JS-rendered pages and bot-blocked pages: the fetch ladder in `mcp-playbook.md` (Decision ladder) is the only copy. Measured dead routes are in `failures.md`.
- MusicBrainz: `toolbox audio lookup` (paced, cached, retried); a busy reply is never read as a result. When it stays blocked, read the human release page (`musicbrainz.org/release/<mbid>`) through Tavily extract or zenrows, Firecrawl last. Endpoints and traps: `sites.md`.

## Open radius (owner ruling 2026-12-05)

- The listed sites are the floor, never the boundary. A lookup does not end because a fixed site list is exhausted; it ends when a category of source is exhausted with its routes named. A measured zero names its routes.
- An enumeration ends only when every matched row is read; stopping at page one leaves rows the count already promised unread.
- Every discography sweep runs a scavenging pass beyond the listed sources: new domains, non-English sources, label catalogues, broadcast archives, marketplaces, national libraries, video-platform catalogues.
- Japanese sources are first-class, not fallback: search in Japanese keywords (katakana artist and work names), treat Japanese catalogue numbers as first-rank carrier evidence, and run the numbering trap (D. 944 appears as Symphony No. 7 or No. 8 in German and Japanese catalogues). The `universalmusic.*` ban includes `universalmusic.co.jp`; Japanese Decca/London evidence comes from retailers and Japanese label pages (King Records, Nippon Columbia, Opus Kura, Exton), never from UMG storefronts.

## Media-type coverage default (owner ruling 2026-12-05)

- Every discography/performance sweep searches ALL source types by default: studio, live, radio broadcast, TV/platform broadcast, video media (DVD, Blu-ray, VHS, LaserDisc, VHD — all regions, Japan included), digital-only releases, bootlegs and unofficial issues.
- The sweep is not done until each media type holds a row or an explicit measured zero naming its routes.
- Digital-only releases are recorded through database/retailer metadata witnesses (Discogs digital-format rows, MusicBrainz digital releases). A fact whose only witness is a banned streaming page stays UNVERIFIED and flagged (`exclusions.md`).
- Bootlegs: Discogs unofficial entries and marketplace witnesses count as evidence; forum-only sightings stay flagged leads.
- Video: check database video-format entries and the video routes in `sites.md` (Japanese table included); a VHS/VHD/LaserDisc zero claim names its routes.

## Alexandria library providers (classical)

- discogs-com `/library/shopping/discogs-com/releases/release.md`: `extra_artists` with role (Conductor, Orchestra, Engineer), tracklist durations, labels, catno. Credits with role are checkable. `releases/search.md` and `master_versions.md`: release ID, title, year, label, catno. Discogs `released` is a release year, not a recording date.
- archive-org `/library/entertainment/archive-org/audio-assets/search_text.md` and `get_text.md`: OCR of Gramophone magazine (subject "classical music reviews"). `get_text` returns matched paragraphs with OCR errors. Terms: "scholarship and research purposes only".
- sverigesradio-se `/library/music/sverigesradio-se/radio-broadcasts/channel_playlist.md`, channel 163 is P2: `artist` holds the composer; fields are composer, album_name, record_label, timings. No conductor or soloist field.
- wikipedia `/library/knowledge/wikipedia/articles/structured-contents.md`: abstract, infobox, sections. Reception only. CC BY-SA 4.0.
- tickpick-com `/library/places/tickpick-com/events/performer_events.md`: concert date, venue, price stats. No reviews.
- cylinders-library-ucsb-edu `/library/entertainment/cylinders-library-ucsb-edu/audio-recordings/search_cylinders.md`: performers, label, year (1890s to 1920s). CC BY-NC 2.5; public domain pre-1923. Terms from contract, not probed.
- particle `/library/podcasts/particle/podcasts/segment/transcript.md`: speaker-labelled transcript. Terms from contract, not probed.
- No provider observed with a soloist role; a concerto release is needed to test one.
- Rate limits are not stated in any contract and were not tested.
