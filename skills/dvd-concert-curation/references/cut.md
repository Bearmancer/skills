# Cut a whole title into works

`firstcurate.py <manifest.json>` cuts, checks, publishes and deletes.

## The disc's titles

`uv run scripts/disc.py '<disc>'` prints a row for each title that a DVD, its `.iso` or a Blu-ray folder has in its own table, and names what needs no row. Two titles of one length: look at both, because a rip is told from another only by its length and tracks. The run compares your list with the same table. It can't read the `.iso` of a Blu-ray: point `disc.py` at the drive that `Mount-DiskImage` gives, show the user the list, and accept the image by its name in `acceptedFaults`.

Rip with MakeMKV. Without an error it leaves out titles below its minimum length, and sound tracks that its selection rule passes over, such as the stereo track beside a surround one. So keep the minimum at 0 in both commands, because the numbering depends on it, and have the rule set once to `+sel:all` (Preferences: expert mode on the General tab opens the Advanced tab, with the default selection rule). `makemkvcon64` is in MakeMKV's own folder.

```powershell
makemkvcon64 -r --minlength=0 info 'file:<folder with VIDEO_TS or BDMV>'
makemkvcon64 -r --minlength=0 mkv 'file:<the same folder>' all '<staging>\<disc>'
```

For an image, the source is `iso:<file>`. In the `TINFO` lines, attribute 9 is the title's length and 27 the name of its MKV: match the MKVs to the disc's titles by length. The number after `TINFO:` in place of `all` rips that title alone. The messages name the titles that MakeMKV skipped, and why.

- Rip to a new file. An existing rip or a partial one is never answered over: ask about it.
- Two files with one name and size but different times are the same only when their SHA-256 is.
- To see what an unknown title is: `ffmpeg -ss 5 -i <rip> -frames:v 1 frame.png`.

## The manifest

```json
{
	"folder": "<staging>\\<disc>",
	"outputs": [
		{
			"name": "Brahms's Symphony No. 1, Op. 68 - Karl Böhm and Vienna Philharmonic (1975).mkv",
			"source": "A1_t00.mkv",
			"chapters": [2, 3, 4, 5],
			"chapterNames": [
				"1. Un poco sostenuto",
				"2. Andante sostenuto",
				"3. Un poco allegretto e grazioso",
				"4. Adagio"
			]
		}
	],
	"publishTo": "<library>\\Classical\\1975 - <disc title>",
	"bonuses": [
		{
			"file": "B1_t01.mkv",
			"name": "Karl Böhm interview - Karl Böhm (1975).mkv",
			"to": "<spoken>\\Extras\\Karl Böhm"
		}
	],
	"clips": [{ "file": "C1_t02.mkv", "seconds": 12, "why": "label logo; accepted by the user" }],
	"discSource": "<library>\\Raw\\<disc>",
	"discTitles": [
		{ "title": 1, "seconds": 5321, "files": ["A1_t00.mkv"] },
		{ "title": 2, "seconds": 12, "loss": "label logo; accepted by the user" },
		{ "title": 3, "seconds": 1290, "files": ["B1_t01.mkv"] }
	]
}
```

What it names without a path lies in `folder`: move clips and `tags.json` there first.

- `chapters` are the source's own, from 1, in one unbroken run per work. All works together cover the source from its first packet to its last. A logo, a fade or credits go into the work beside them as a chapter of their own, and so does anything under a minute.
- `to` in an output sends that one elsewhere than `publishTo`, such as a talk to `<spoken>`.
- `publishTo` is the disc's library folder, for the works and `tags.json`. Leave it out only when `folder` is already in the library.
- `bonuses` go as they are, under a new name and stored title. A title under a minute that belongs to no work, such as an encore, goes the same way, with the library folder as `to`.
- `clips` go with the sources. Show the user the list first: a clip can be the only copy of a bonus. The title of a clip that goes is a `loss`.
- `discSource` is the original disc: its `VIDEO_TS` or `BDMV` folder, the folder that holds it, or an `.iso`. Scans and covers beside it stay; its menus go with it.
- `discTitles` has every title that `disc.py` prints, each with one of two:
  - `files`: the sources, bonuses or finished works that hold it, a file elsewhere by its full path. All its angles count, each a rip of its own. When they hold less than the disc says, in length or in sound tracks, `short` says why and who accepted it. MakeMKV's messages name what it left out as empty: a sound track, or cells at the end. Fewer subtitles than the disc has are only printed, because it skips the ones that are the same; none at all needs `short`.
  - `loss`: what it is, and who accepted it. A film that is on the disc twice is a loss the second time.
- `losses`: `[{"source": "A1_t00.mkv", "from": 5300, "to": 5321, "chapters": [6], "why": "<what it is; who accepted it>"}]` gives up a part of a source, in seconds, with the chapters that start in it.
- `acceptedFaults`: `{"A1_t00.mkv": "<what the run found; who accepted it>"}` lets a rip through that is damaged, has a gap or ends early. Under the disc's name it does so for a table that can't be read, or for what the disc holds beside its titles.
- `preVerifiedNote`: who checked what stays, when `outputs` is empty.

`short` and `acceptedFaults` cover only what a run has already shown: the first run that finds something always stops, whatever the manifest says.

Read the chapters with `ffprobe -v error -show_chapters -of json <file>`, and compare each with `tags.json` by length before you trust the numbering.

## Finished works

When works are there already, `folder` is their folder, without `publishTo`:

- **Their source lies beside them:** list the works as `outputs`, with their chapters in the source and the chapter names that they have. They are compared with the source, not cut again. What only the source holds becomes a work of its own in the same manifest.
- **Only the disc is left, or clips:** `outputs` is empty, `preVerifiedNote` says who checked the works, and `discTitles` names the works as `files`, or the clips stand in `clips`.

## Traps

- **A rip that stopped early** is ripped again. A remux writes a header that fits the shorter film, and hides it.
- **One MKV that holds several titles** can stand for none of them. Prove it in a run without `discSource`, then the disc in a second one, as a disc that is left beside finished works.
- **A source that isn't an MKV** is remuxed first, `mkvmerge -o whole.mkv <source>`. A broadcast capture begins between two keyframes, and the run then names that second as a part in no work: a loss for the user to accept.
- **A source without chapters** is never proven. Find the breaks (`ffmpeg -i <source> -map 0:a:0 -af silencedetect=n=-50dB:d=2 -f null -`), confirm them by picture or score, and write them into the source with `mkvpropedit <source> --chapters <xml>`, the last step before the run.
