# language

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Holds the language skill for synonyms, etymology, relatedness checks and literary attestation of words. `scripts/language.py` fetches the raw material; the agent does the judging and ordering.

## Key Files

| File       | Description                                                                                                      |
| ---------- | ---------------------------------------------------------------------------------------------------------------- |
| `SKILL.md` | Entry point: how to run the script, how to judge its output, anti-patterns, the `--attest` and origin-only flows |

## Subdirectories

| Directory  | Purpose                                                                                                                                         |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| `scripts/` | `language.py`: Datamuse candidates, Etymonline (through Exa) or Wiktionary etymologies, and `--attest` passage search (see `scripts/CLAUDE.md`) |

## For AI Agents

- `SKILL.md` quotes the script's output markers verbatim: `READ FAILED (<tag>)`, `DATAMUSE FAILED`, `no Etymonline entry`, the `WIKTIONARY:` line prefix, `Source: Wiktionary`, `No qualifying passage`. Renaming one in the script breaks the skill's failure handling; change both together.
- Any read failure exits 1. The skill tells the agent to report what was not read, never "no entry", so keep failures distinct from missing entries.
- `READ FAILED` rows are left out of the cache file, so a failed fetch is retried on the next run. Keep that.
- The cache path in `SKILL.md` and the `CACHE` constant in the script must match.
- The Wiktionary text is cut to a fixed length. `SKILL.md` tells the agent to read the full English Etymology section for origin-only questions; update that text if the cut changes.
- `SKILL.md` invokes the script by its installed path under the agent skills folder. Moving the script breaks that command.

## Dependencies

- `httpx` (installed with `uv pip install httpx`)
- Datamuse word API
- Exa contents API (to read Etymonline), enabled by the `EXA_API_KEY` environment variable, optional
- Wiktionary API (fallback, and the only source without a key)
- Open Library full-text search (for `--attest`)

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
