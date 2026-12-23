# DVD research: tags.json

Each concert-video disc folder has a `tags.json` with what is known of each chapter. It comes before file names and before the web: read it first, and research only what is missing or weak. In a chat, the user uploads it with the scans. Merging, naming and checking are the `dvd-concert-curation` skill's.

## Shape

```json
{
	"titles": [
		{
			"title_file": "title 01.mkv",
			"chapters": [
				{
					"chapter": 2,
					"kind": "music",
					"composer": "Ludwig van Beethoven",
					"composer_display": "Ludwig van Beethoven",
					"work": "Piano Concerto No. 5 in E-flat major, Op. 73 \"Emperor\"",
					"movement_number": 1,
					"movement": "Allegro",
					"conductor": "Antoni Wit",
					"orchestra": "Bilkent Symphony Orchestra",
					"soloists": ["Idil Biret"],
					"choir": null,
					"performance_year": 2008,
					"performance_date": null,
					"venue": null,
					"seconds": 1087.5,
					"confidence": "high",
					"evidence": ["https://…"],
					"release": { "label": "Arthaus", "catalogue": "100 148", "urls": ["https://…"] }
				}
			]
		}
	],
	"flags": [{ "key": "…", "chapters": [2], "detail": "…" }]
}
```

- `kind` is `music`, `applause`, `encore`, `talk`, `interview`, `documentary`, `rehearsal`, `intro` (a title card or credits too) or `trailer`. The curation tool takes an empty one as `music`, so always fill it.
- `composer_display` is the name that the curation tool puts in the file name, first name first.
- `seconds` is the chapter's length, and the key for matching by duration. Older files call it `duration_seconds`.
- `confidence` is `high`, `medium` or `low`; `evidence` has the addresses or scans that show the value. A low one is flagged for the user, never guessed.

**Which chapter a file is:** `T<tt>-<cc> - …` is chapter `cc` of `title <tt>.mkv`. A bare `NN - …` is chapter NN of the one title that has such a chapter; when several have one, that is a mismatch. The curation tool reports a mismatch between file name and tags. Never settle one silently.

## Method

1. **List the gaps:** what `tags.json` lacks, or holds with low confidence.
2. **Read the scans** in the folder (cover, booklet, often in `Scans\`). They confirm the performers and add venue, date and number.
3. **Search each gap** by the row for concert-video chapters in [routing.md](routing.md), without the banned labels of [exclusions.md](exclusions.md).
4. **Match by duration** what has no name: compare the chapters' seconds with a known track list, trying the factors 1000/1001, 25/24 and 24/25 for a change between film, PAL and NTSC. Once each section has a name, confirm it with a second source.
5. **Leave an incomplete film incomplete.** When it holds only some movements, checked against a second source, record that. Never invent the rest, and never drop the work without the user's word.

The research fills what is empty in `tags.json`. A value that stands there is not overwritten by hand: a correction goes to the curation tool as a `--research` file, keyed `"<title_file>|<chapter>"`. It wins only with its citation, and a flag records the old value, the new one and the source.

Done when every chapter has a value with `confidence` and `evidence`, or a flag for the user.
