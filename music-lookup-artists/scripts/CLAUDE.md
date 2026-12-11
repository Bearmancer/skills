# scripts

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

One MusicBrainz helper that turns Lucene queries into CSV rows of recordings.

## Key Files

| File            | Description                                                                                                                                                                              |
| --------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `mb_release.py` | Prints one CSV row per recording for each MusicBrainz Lucene query given as an argument; columns are release, release date, label and catalogue number, recording, begin, end, and place |

## For AI Agents

- The script sets its own User-Agent to `music-lookup-artists` and paces its requests. Keep both.
- `SKILL.md` routes MusicBrainz lookups through `toolbox audio lookup`. Use this script only where `SKILL.md` names it.

## Dependencies

- `musicbrainzngs`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
