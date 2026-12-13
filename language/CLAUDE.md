# language

**Parent context:** `../CLAUDE.md`

## Purpose

Synonyms, etymology, relatedness checks and literary attestation: `scripts/language.py` fetches, the agent judges and orders.

## Key Files

| File       | Description                                                                                                      |
| ---------- | ---------------------------------------------------------------------------------------------------------------- |
| `SKILL.md` | Entry point: how to run the script, how to judge its output, anti-patterns, the `--attest` and origin-only flows |

## Subdirectories

| Directory  | Purpose                                                                                                                                         |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| `scripts/` | `language.py` (see `scripts/CLAUDE.md`) |

## For AI Agents

- `SKILL.md` quotes the script's output markers verbatim: `READ FAILED (<tag>)`, `DATAMUSE FAILED`, `no Etymonline entry`, the `WIKTIONARY:` line prefix, `Source: Wiktionary`, `No qualifying passage`. Change script and skill together, or failure handling breaks.
- Any read failure exits 1; keep failures distinct from missing entries (the agent reports what was not read, never "no entry").
- Keep `READ FAILED` rows out of the cache file, so the next run retries them.
- The cache path in `SKILL.md` and the `CACHE` constant in the script must match.
- The Wiktionary text is cut to a fixed length, and `SKILL.md` tells the agent to read the full English Etymology section for origin-only questions; update that text if the cut changes.
- `SKILL.md` invokes the script by its installed path under the agent skills folder; moving it breaks that command.

## Dependencies

- `httpx` (installed with `uv pip install httpx`)
- Datamuse word API
- Exa contents API (to read Etymonline), enabled by the `EXA_API_KEY` environment variable, optional
- Wiktionary API (fallback, and the only source without a key)
- Open Library full-text search (for `--attest`)

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
