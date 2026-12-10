# Naming and chapters

## Library filing

Finished works file under `<library>/Classical/` (classical repertoire,
concert works) or `<library>/Pop/` (pop/rock song programmes), as the music
fits (`<library>` is per-machine; see SKILL.md). The library root holds no
loose works. Talks and extras file beside the works of their disc, under the
same genre folder. Raw discs awaiting a split (whole-disc or whole-title
rips, descriptively named on arrival) file under `<library>/Raw/`; nothing in
`Raw/` is a finished work and nothing awaiting a split files anywhere else.

## Output naming

One file per musical work, possessive-surname style:

```
Surname's Work - Performers (Year).mkv
```

- The composer is the surname in possessive form (`Surname's`), never
  `First Last - Work`. First names drop from the name.
- Performer enumeration: exactly two performers join with `and`; three or more join
  with `, ` (commas). Roles stay curated (soloists, conductor, orchestra).
- No track numbering anywhere in the name.
- Soloists/conductor/orchestra are curated per folder from tags.json (the research pass),
  not parsed from filenames — filename performer strings are often incomplete or wrong
  (a curated pass once wrongly added the soloist to purely orchestral works).
- Year is the performance year from tags.json, never the release year. When genuinely
  unknown, leave the year out and flag it (`missingYear`) rather than guess.
- Accented names stay accented end-to-end (diacritics survive tags, filename and MKV
  title).
- Filenames carry no key and no nickname: `Mahler's Symphony No. 2`, never `in C minor` or
  `Resurrection`. Renaming a file to meet this is a plain rename: its MKV title and chapters
  are not edited, so a renamed file's stored title may keep the key (owner 2026-12-05;
  reverses the earlier rule that the segment title and TITLE tag equal the filename).

## Songs (pop/rock video)

Non-classical song files (the BD pop/rock folders) use:

```
Song name - Artist (Year).mkv
```

No possessive, no composer/work split — the song title leads, then the performing artist.

## Talks and interviews

Standalone talk/interview extras use the song-parallel form, subject leading and the
generic kind keyword dropped: `<Subject> interview - <Person> (<Year>).mkv`. The
manifest generator emits these via the standalone naming path (no possessive).

## Disc folder names

Folder names are coherent descriptive disc titles, never default/incoherent strings
(underscore catalogue-style names like `Composer_Work_Conductor`, bracketed
`Work {Duo-Name}`, `???`). Name the disc by its content in the same possessive spirit
(e.g. `<Composer>'s <Work> (<Conductor>)`); a multi-composer disc gets a descriptive
title covering its composers. A `/` join seen in one owner example was illustrative,
not a mandated join. Folder renames are owner-gated through the title-survey review.

## Filename sanitization (Windows)

Tags-derived titles can contain characters NTFS forbids in filenames. Substitution rule
(owner-approved "Option A"): ASCII `"` → paired curly quotes `“ ”`, `:` → U+A789 modifier
letter colon `꞉`. Appearance and the name==title invariant survive; chapter names inside
the MKV are metadata and keep the original characters.

Systematic assertions the manifest must pass (hard-fail on any residue):

- no `<>:"/\|?*`, control characters, trailing dot/space, reserved device names
  (CON, PRN, AUX, NUL, COM1–9, LPT1–9) in any outputName, standalone name or mkvTitle;
- one chapter name per chapter, and every name legal on NTFS, checked before the first long
  decode;
- name == mkvTitle + `.mkv` for every newly cut file (a later key/nickname rename may diverge, see above); names unique;
- every full path ≤ 240 chars, everywhere (owner reaffirmed 2026-12-05; no raised budget). When a name overflows, drop opus/catalogue detail first
  (D3 shortening), record `nameShortened`, never truncate mid-word.

## Chapter naming

- Every merged output carries one chapter per movement, named from tags.json with the
  movement number verbatim (`1. Allegro con brio`), so gaps in the original numbering
  stay visible inside the file.
- Folded extras keep their kind label (`Applause`, `Encore 1 (unidentified)`).
- Chapter boundaries come from the source rips' own chapter marks (mkvextract →
  rewrite → mkvpropedit), never re-derived from durations.

## Extras classification

Per tags.json `kind` and the chapter role:

- **music** → part of a work (movement).
- **intro / title card / bumper / credits** → never ripped per-movement; not movements,
  so never listed as missing movements of adjacent works.
- **applause / encore** → folded into the work as chapters (owner ruling).
- **talk / interview** → standalone output, renamed with the same naming rules.
- **trailer** → dropped entirely (owner ruling).

## missingChapters

For each output, compare against the work's complete movement set in tags.json (all
music chapters of that work on the title, ripped or not). Record per missing entry:
`{number, name, seconds, reason}` with reason ∈ {never ripped, intro/title card,
not on film, merged into adjacent chapter}. Surface the list in the review doc and a
count in every runlog row. Documented example shape: a suite whose short opening
chapter was never ripped and whose final chapter merges two sections —
one `never ripped` entry, one `merged into adjacent chapter` entry, nothing else.
