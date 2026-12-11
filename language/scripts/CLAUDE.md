# scripts

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Fetches the raw material for a word study: synonym candidates, etymology entries, and attestation passages. The agent judges and orders the results.

## Key Files

| File          | Description                                                                                                                      |
| ------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `language.py` | Pulls Datamuse candidates, Etymonline entries (through Exa) or Wiktionary etymologies, and `--attest` passages from Open Library |

## For AI Agents

- `SKILL.md` quotes the script's output markers verbatim. Renaming one breaks the skill's failure handling, so change both together.
- Read failures exit 1 and print a `READ FAILED` line. Report what was not read, never "no entry".
- Failed reads are left out of the cache, so the next run retries them. The cache path in `SKILL.md` must match the `CACHE` constant.

## Dependencies

- `httpx`, the Datamuse word API, the Wiktionary API, and Open Library. Exa is optional and enabled by the `EXA_API_KEY` environment variable.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
