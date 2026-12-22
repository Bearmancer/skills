# Which source, and when to stop

Find the row of the need. Ask its sources in order, and move on only when the current one has no row, lacks the field, or is blocked: every route that `SKILL.md` allows for it has failed. **Stop when the last column holds**, and check no lower rank unless the user asks for a cross-check.

| Need | Sources, in order | Stop when |
| --- | --- | --- |
| Which release is it (MBID, Discogs id, edition) | 1. MusicBrainz by barcode, catalogue number or title. 2. Discogs. 3. Presto, where new boxes appear first. 4. Europadisc, Horizons | The disc and track layout matches the files or the box asked about. With several editions, say which you chose and why |
| Recording date and venue | 1. MusicWeb: contents list, or the `rec.` lines of a review. 2. Presto or Europadisc contents, booklet notes. 3. An allowed label's catalogue page. 4. MusicBrainz sessions. 5. Discogs notes and `Recorded At` credits | Date and venue of the work asked about, both from one source |
| Credits | 1. MusicBrainz. 2. Discogs, which under-credits boxes. 3. AllMusic, which leaves composers out. 4. Retailer contents. 5. MusicWeb review | Every name traces to a credit line |
| Track list | 1. MusicBrainz. 2. Discogs. 3. Europadisc, Horizons. 4. MusicWeb contents page. 5. Presto. 6. AllMusic | Every disc's contents are listed, and the split by disc is confirmed |
| Label and catalogue number | 1. MusicBrainz. 2. Discogs. 3. Presto. 4. An allowed label's catalogue | Both come from a database or a retailer, never from a blog |
| Cover image | 1. Cover Art Archive. 2. The Discogs page's `og:image`. 3. Presto. 4. Europadisc, Horizons | The address answers 200 with an image content type |
| Concert-video chapters | 1. The disc folder's `tags.json` and scans. 2. An allowed video label's catalogue, medici.tv. 3. The venue's archive. 4. Reviews. 5. Retailer track lists (CDJapan, Oricon), then matching by duration | [dvd-tags-json.md](dvd-tags-json.md) says |

For a need with no row, use the order of the first row, and propose the new row in the reply.

An enumeration ends when every matched row is read. A first page is not a count.
