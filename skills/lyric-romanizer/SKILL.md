---
name: lyric-romanizer
description: "Turn non-English song lyrics (Urdu, Hindi, Punjabi, Persian, Arabic, Japanese, Korean, Mandarin, Russian and others) into a study sheet: romanized, translated, repeats removed, uncommon Urdu and Hindi words glossed."
---

# Lyric romanizer

The sheet holds each different line of the song once, in the order sung: romanized, in its native script, in English, and with its uncommon Hindustani (Urdu and Hindi) words glossed.

`<skill dir>` is the folder that holds this file.

## Steps

1. **Dedupe.** Save one song's lyrics as pasted to a UTF-8 file in the session scratchpad (`%TEMP%` when there is none) and run

   ```
   uv run "<skill dir>/scripts/dedupe_lyrics.py" "<absolute path of the file>"
   ```

   It prints each line once and names on stderr every line it dropped on a judgment; put back any that is a lyric of its own. From what it printed, drop the credits (singer, writer, album) and any section label it left. Songs are deduped apart: a line that two songs share belongs in both. Done when every line left is a lyric.

2. **Romanize** each line by its language's section of [`references/romanization.md`](references/romanization.md), and that section only. A line already in Latin script goes by the last section there.
3. **Dedupe by ear.** Where two romanized lines now say the same words, in another spelling or accent, drop the later one.
4. **Translate** each line into natural English, one line for one: idioms by their sense, poetic images kept, the register matched. English words in the lyric stay as they are.
5. **Gloss** the uncommon words of a Hindustani song, as [below](#glosses). Another language gets glosses only when asked.
6. **Write** the sheet in the format below, then delete the file from step 1. Done when every line from step 3 has its block.

## Sheet format

```
*Shaam-e-firaaq mein dil akela hai*<br>
<span style="color:#b45309">شامِ فراق میں دل اکیلا ہے</span><br>
In the evening of separation, the heart is alone.
**firaaq** - separation, parting from a loved one
Etym: Arabic firaaq, from root f-r-q "to separate".

*Dasht mein pyaasa hoon, saaqi kahaan hai*<br>
<span style="color:#b45309">دشت میں پیاسا ہوں، ساقی کہاں ہے</span><br>
I am thirsty in the wilderness - where is the cup-bearer?
**dasht** - wilderness, desert, open plain
Etym: Persian dasht "plain, wilderness".
**saaqi** - cup-bearer, the one who serves wine
Etym: Arabic saaqi, "one who gives drink", from root s-q-y.
```

One block per line, with a blank line between blocks. The romanized line starts with a capital. The sheet is Markdown that renders, with no code fence round it, and holds the blocks alone: no title, heading, comment or recap.

The native line is in the song's own script: Devanagari for Hindi, Urdu script for Urdu. A song pasted in Latin script gets one too:

- Hindustani: Devanagari.
- Another language: its script, when that is known; otherwise the block has no native line.

Take that script from a published text of the song, found as [`references/lookups.md`](references/lookups.md#native-script) says.

## Glosses

**The chai test:** gloss a word that a casual speaker would not use over chai: literary, poetic, or heavy Persian or Arabic (firaaq, wasl, hijr, saaqi, dasht, sabaa). A Persian or Arabic origin alone does not make a word uncommon: dil, ishq, zindagi, khwaab, yaad, waqt, intezaar, mohabbat, jaan, dost and duniya all pass unglossed.

- About 25 words a song, fewer when the song is plain.
- Each word once, where it first appears. An izafat compound (shab-e-hijr) is one entry that covers its parts.
- The definition gives the sense this song uses, not the dictionary's list.
- The etymology comes from a dictionary **read** in this run, never from memory, and `(unverified)` marks what was not confirmed. Shortlist the whole song's words first, then look them all up in one parallel batch, as [`references/lookups.md`](references/lookups.md#etymologies) says.
