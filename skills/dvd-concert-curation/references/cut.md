# Cut a whole title into works

`firstcurate.py <manifest.json>` cuts, checks, publishes and deletes. You write the manifest. Keep it outside `<staging>`: its run log lands beside it and is the proof of the run.

## The disc's titles

MakeMKV leaves out titles below its minimum length without an error, so list the disc with the minimum at 0 and rip with the same value, because the numbering depends on it. `makemkvcon64` is in MakeMKV's own folder.

```powershell
makemkvcon64 -r --minlength=0 info "file:<folder with VIDEO_TS or BDMV>"
makemkvcon64 -r --minlength=0 mkv "file:<the same folder>" all "<staging>\<disc>"
```

For an image, the source is `iso:<file>`. In the `TINFO` lines, attribute 9 is the title's length and 27 the name of its MKV. The messages name the titles that MakeMKV skipped, and why.

- Rip to a new file. An existing rip or a partial one is never answered over: ask about it.
- A rip counts when its length is within 15 s of the title's and it decodes to its end: `ffmpeg -v error -i <rip> -map 0:v -map 0:a -f null -`. Its size proves nothing.
- Two files with one name and size but different times are the same only when their SHA-256 is.

## The manifest

```json
{
	"folder": "<staging>\\<disc>",
	"outputs": [
		{
			"name": "Brahms's Symphony No. 1 - Karl Böhm and Vienna Philharmonic (1975).mkv",
			"title": "Brahms's Symphony No. 1 - Karl Böhm and Vienna Philharmonic (1975)",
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
	"discSource": "<library>\\Raw\\<disc>",
	"discTitles": [
		{ "title": 1, "seconds": 5321, "files": ["A1_t00.mkv"] },
		{ "title": 2, "seconds": 12, "loss": "label logo, accepted by the user" }
	]
}
```

- `chapters` are the source's own, from 1, in one unbroken run per work. All works together cover the source from its first second to its last. A logo, a fade or credits go into the work beside them as a chapter of their own.
- `publishTo` is the library folder. The works and `tags.json` are copied there and compared by SHA-256 before anything is deleted, and the staging folder is emptied. Leave it out only when `folder` is already in the library.
- `discSource` is the original disc: its `VIDEO_TS` or `BDMV` folder, the folder that holds it, or an `.iso`. Only the disc goes; scans and covers beside it stay. It needs `discTitles`.
- `discTitles` has **every** title of the disc. `files` are the sources, or the finished works, that hold it, and their lengths must add up to `seconds`. `loss` says who accepted the loss.
- `deleteAfterVerify`: clips of the folder that go with the sources, by name. Show the user the list first.
- `moves`: `[["B1_t01.mkv", "<descriptive name>.mkv"]]` keeps a clip under a new name and stored title.
- `folderRename`: a new name for a folder that is already in the library.
- `preVerifiedNote`: who checked the works, when `outputs` is empty and only clips or the disc are left to go.

Read the chapters with `ffprobe -v error -show_chapters -of json <file>`, and compare each with `tags.json` by length before you trust the numbering.

**A source that lies beside its finished works:** list those works as `outputs` with their chapters. They are checked against the source, not cut again. What only the source holds becomes a work of its own first.

## Traps

- **A work under a minute** fails the size check, because a cut starts at the keyframe before its mark. Make it a chapter of the work beside it.
- **`no keyframe at/before 0.000s`:** the source begins between two keyframes, as broadcast captures do. What comes before the first keyframe is a loss that the user accepts, in seconds. Remux, read the first keyframe **in the remux** (a `.ts` counts from its own clock), and shift every track back by it:

  ```powershell
  mkvmerge -o whole.mkv <source>
  ffprobe -v error -select_streams v:0 -skip_frame nokey -show_entries frame=pts_time -read_intervals "%+2" -of csv=p=0 whole.mkv
  mkvmerge -o trimmed.mkv --sync 0:-<keyframe in ms> --sync 1:-<the same> whole.mkv
  ```

  Don't use `--split` for this: it throws away up to the next keyframe too. The video of both files must have the same number of packets.

- **A source without chapters** is never proven. Find the breaks (`ffmpeg -i <source> -map 0:a:0 -af silencedetect=n=-50dB:d=2 -f null -`), confirm them by picture or score, and write them into the source with `mkvpropedit <source> --chapters <xml>`. Write them last, because a remux with `--sync` or `--split` leaves the marks behind or moves them.
