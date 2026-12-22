# Filing audit

```
uv run scripts/filings.py [<library> [<spoken>]]
```

Roots come from `DVD_LIBRARY`/`DVD_SPOKEN`. It reports six gaps, each an exit 1: a
standalone non-music file filed inside the concert library (its `tags.json` title is
majority `talk`, or its name is spoken-word shaped with no record); the same programme
filed in both libraries (equal ffprobe duration and stream signature); a folder holding
media with no `tags.json`; a `tags.json` title whose file sits in either library under
another name — a relocation without a flag (key and nickname ignored, so a plain
rename never reports); a `tags.json` title whose file exists
nowhere, unless a `lossAccepted` flag names it; and a `lossAccepted` flag whose file exists. Source-shaped names (`title NN.mkv`, `A1_t00.mkv`, `*_tNN`, `VTS_NN_N`),
`(title rip)` variants and a title named after the folder's own `disc` field (the
whole-disc file, deleted in the run that split it) are inputs, not outputs, and are
skipped. Reads only.

Probe with the right tool: `mkvmerge -J` gives duration and segment title but reports
chapters as `{"num_entries": N}` only, and needs a Windows-style path (a Git-bash
`/g/...` path fails with `open file error`). Chapter names come from
`mkvextract chapters`; duration plus stream signature from `ffprobe -show_format
-show_streams`. `.incomplete` and `_rips` hold raw staged discs, not filings: both are
skipped.
