# Cast sheet and tracker extract

Both come from one release's credits. Choose the release with [routing.md](routing.md), then save it:

- **MusicBrainz:** `uv run scripts/mb_release.py --json release.json <id>`. In that file, `media[].tracks[]` have the _composer_ in the track's `artist-credit` and the _performers_ in `recording.artist-credit`; each credit has `name`, as credited, and `artist` with `id`, `type` and `disambiguation`.
- **Discogs,** when MusicBrainz has no entry: the release page. The main artists are performers.

A box is long. Work through the file with a short script, not by eye.

## Whose role is it

**From MusicBrainz**, by artist id, for each distinct artist:

| Credited on                                                                           | Role                                                           |
| ------------------------------------------------------------------------------------- | -------------------------------------------------------------- |
| A track, as composer                                                                  | 4 Composer. When also a performer, add to `dual_credit_review` |
| Recordings, and the disambiguation ends in `conductor` without `and`, `&`, `,` or `/` | 5 Conductor                                                    |
| Recordings, and the disambiguation has `conductor` among other things                 | 1 Main, and add to `conductor_review`                          |
| Recordings, anyone else                                                               | 1 Main                                                         |

Leave out `[no artist]`, `[unknown]`, `[traditional]` and `[anonymous]`, and a track with no composer that is `applause`, `intro` or `introduction`.

**From Discogs or AllMusic**, by the words of the role, the first that fits:

| Role or name                                                                                                                                               | Is                |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------- |
| Composer, composed by                                                                                                                                      | Composer          |
| Producer, engineer, remaster, transfer, editor, archivist, design, photography, notes, text, writer, interview, coordination, music director or supervisor | Nobody: leave out |
| Conductor                                                                                                                                                  | Conductor         |
| Orchestra, choir, chorus, ensemble; or a name that reads like one                                                                                          | Ensemble          |
| Soloist, performer, an instrument, a voice                                                                                                                 | Soloist           |
| Anything else                                                                                                                                              | Nobody: leave out |

A Discogs track without a composer credit takes the track's main artist, else the release's only composer, else the heading above it. `CD n-t`, `Disc n-t` and `n-t` give the disc; an index track stands for its sub-tracks.

**Settle both review lists before you hand anything over.** The databases make composers of performers:

- The set's conductor who also has composer credits stays Conductor, once a retailer's contents list confirms the works. Lorin Maazel did co-write twelve Serge Lama songs in the Cleveland box, and is Conductor there too.
- An orchestra, or a soloist with no work of their own in the box, goes to Main.
- When the soloists also conduct (Ashkenazy, Perlman, Zukerman), name the box's conductors yourself: the disambiguation can't tell.

## Tracker extract

`file-tracker-request` reads this JSON. In Claude Code write it to `extract.json`; in a chat, put it in the reply.

```json
{
	"release": { "id": "…", "title": "…", "artist": "…", "date": "…", "barcode": "…", "label": "…", "catalogue": "…" },
	"media": 14,
	"tracks": 152,
	"distinct_artists": 40,
	"by_role": { "1": 30, "4": 8, "5": 2 },
	"dual_credit_review": ["Name"],
	"conductor_review": ["Name"],
	"artists": [
		{
			"name": "…",
			"role": 1,
			"type": "Person, Orchestra, … or null",
			"id": "MusicBrainz or Discogs id, else the name"
		}
	],
	"works": [{ "cd": 1, "mb_title": "the disc's title, or null", "works": [{ "composer": "…", "work": "…" }] }]
}
```

- `release` takes the first label and its number, the first release date, and the artist credit with its joining words.
- `artists` is sorted by role, then name. An ensemble or a soloist has role 1.
- `works` groups the tracks: from a title, cut the last `: …` as long as what follows starts with a letter or a movement number (`Symphony No. 5: I. Allegro` gives `Symphony No. 5`), and cut noise like `(–12 dB)`. Neighbouring tracks with the same composer and work are one entry; a track alone keeps its full title.
- From Discogs, `type` and `mb_title` are null.

Done when the counts agree with the lists, both review lists are settled, and the composers agree with a retailer's contents list.

## Cast sheet

```
# <release title as the source prints it, errors included>

Source: <MusicBrainz, Discogs or AllMusic> — <release address>

Composers
<one bare name a line, in alphabetical order, each once>

Orchestras
…

Soloists
…
```

- **Composers:** persons credited as composer. **Orchestras:** every orchestra, choir, chorus and ensemble. **Soloists:** the persons who perform, without the conductors and the composers (an untidy entry credits the composer on the recording too), plus a person in the release's own credit who neither composed nor conducted. A conductor has no group here, but stands among the soloists for a credit as a player (Bernstein at the piano).
- A name stands alone: `Byron Janis`, never `Byron Janis piano`. Use the name as credited, without tails like `(2)` or `(pianist)`. An empty group reads `(none found)`.
- One sheet for each source, never a mix: Discogs under-credits, AllMusic leaves composers out, MusicBrainz has the booklet's credits. Read a second source and name what differs.
- Never edit a sheet by hand (owner's rule). Correct how you read the source, and make the sheet again.
- In Claude Code write `%USERPROFILE%\Desktop\md-library\<source>\<slug>.md`, where `<source>` is `musicbrainz`, `discogs` or `allmusic`, and the slug is the title in lower case with every other character as `-`, cut at 60. In a chat, put the sheet in the reply.

Done when every name traces to a credit line, and every performer credit is on the sheet or left out by a rule above.
