# Cut a whole title into works

`firstcurate.py <manifest.json>` cuts, checks, publishes and deletes. You write the manifest, in `<records>\<disc>\`.

## The disc's titles

**A DVD** lists itself: `uv run scripts/disc.py '<disc>'` prints a row for each title from its own table. The run compares your list with that table. For an `.iso`, `Mount-DiskImage` gives a drive to point it at.

**A Blu-ray** is listed with MakeMKV, and nothing checks that list later, so show it to the user.

Rip with MakeMKV. It leaves out titles below its minimum length without an error, so keep the minimum at 0, in both commands, because the numbering depends on it. `makemkvcon64` is in MakeMKV's own folder.

```powershell
makemkvcon64 -r --minlength=0 info 'file:<folder with VIDEO_TS or BDMV>'
makemkvcon64 -r --minlength=0 mkv 'file:<the same folder>' all '<staging>\<disc>'
```

For an image, the source is `iso:<file>`. In the `TINFO` lines, attribute 9 is the title's length and 27 the name of its MKV: match the MKVs to the disc's titles by length. The messages name the titles that MakeMKV skipped, and why.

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
	"discSource": "<library>\\Raw\\<disc>",
	"discTitles": [
		{ "title": 1, "seconds": 5321, "files": ["A1_t00.mkv"] },
		{ "title": 2, "seconds": 12, "loss": "label logo, accepted by the user" },
		{ "title": 3, "seconds": 1290, "files": ["B1_t01.mkv"] }
	]
}
```

- `chapters` are the source's own, from 1, in one unbroken run per work. All works together cover the source from its first packet to its last. A logo, a fade or credits go into the work beside them as a chapter of their own, and so does anything under a minute.
- `to` in an output sends that one elsewhere than `publishTo`, such as a talk to `<spoken>`.
- `publishTo` is the disc's library folder. The works and `tags.json` are copied there and compared by SHA-256 before anything is deleted, and what was copied leaves the staging folder. Leave it out only when `folder` is already in the library.
- `bonuses` go as they are, under a new name and stored title.
- `discSource` is the original disc: its `VIDEO_TS` or `BDMV` folder, the folder that holds it, or an `.iso`. Only the disc goes; scans and covers beside it stay. It needs `discTitles`.
- `discTitles` has **every** title of the disc, and each row one of three: `files`, the sources, bonuses or finished works that hold it, whose lengths add up to `seconds` (a file elsewhere by its full path); `loss`, with who accepted it; or `same`, the number of the title that it repeats.
- `losses`: `[{"source": "A1_t00.mkv", "from": 5300, "to": 5321, "why": "<what it is; who accepted it>"}]` names a part of a source that no work holds.
- `acceptedFaults`: `{"A1_t00.mkv": "<why; who accepted it>"}` lets a rip through that is damaged or ends early.
- `deleteAfterVerify`: clips of the folder that go with the sources, by name. Show the user the list first: a clip can be the only copy of a bonus. The title of a clip that goes is a `loss`.
- `preVerifiedNote`: who checked what stays, when `outputs` is empty.

Read the chapters with `ffprobe -v error -show_chapters -of json <file>`, and compare each with `tags.json` by length before you trust the numbering.

## Finished works

When works are there already, `folder` is their folder, without `publishTo`:

- **Their source lies beside them:** list the works as `outputs` with their chapters. They are compared with the source, not cut again. What only the source holds becomes a work of its own in the same manifest.
- **Only the disc is left, or clips:** `outputs` is empty, `preVerifiedNote` says who checked the works, and `discTitles` names the works as `files`, or the clips stand in `deleteAfterVerify`.

## Traps

- **A source that isn't an MKV**, or one whose header and packets disagree: remux it first, `mkvmerge -o whole.mkv <source>`. A broadcast capture begins between two keyframes, and the run then names that second as a part in no work: a loss for the user to accept.
- **A source without chapters** is never proven. Find the breaks (`ffmpeg -i <source> -map 0:a:0 -af silencedetect=n=-50dB:d=2 -f null -`), confirm them by picture or score, and write them into the source with `mkvpropedit <source> --chapters <xml>`, the last step before the run.
