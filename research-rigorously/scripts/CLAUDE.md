# scripts

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Python modules behind the `rr` command. They are imported as the `scripts` package, so keep them in this folder.

## Subdirectories

| Directory | Purpose                                                                  |
| --------- | ------------------------------------------------------------------------ |
| `phases/` | The research phases, run in order by the driver (see `phases/CLAUDE.md`) |
| `post/`   | Vendor POST helpers, run as `rr vendor <name>` (see `post/CLAUDE.md`)    |

## Key Files

| File                   | Description                                                                                         |
| ---------------------- | --------------------------------------------------------------------------------------------------- |
| `cli.py`               | The `rr` command: `start`, `resume`, `remove`, and the tool subcommands; `rr --help` lists them     |
| `driver.py`            | Phase order, retries, asks through the hand runner, and gates                                       |
| `infer_mode.py`        | Mode routing table; the first phase, registered in `phases/__init__.py`                             |
| `asks.py`              | Ask state in `run/asks.jsonl`, and `rr asks`                                                        |
| `workspace.py`         | Layout, Config, Ledger and Context classes; `topic_slug` and state paths                            |
| `ledger.py`            | Ledger store and publish gate: violations, text normalization and claim hashes                      |
| `publish.py`           | Commits and pushes in place into the site clone; reverts when a live check fails                    |
| `remove.py`            | Topic removal                                                                                       |
| `render.py`            | Renders pages and the page meta record; slug and anchor helpers                                     |
| `lesson.py`            | Loads, dumps and walks lesson documents                                                             |
| `registry.py`          | Loads `registry.yaml` into surfaces; raises `RegistryError` on a bad file                           |
| `gen_routing_table.py` | Writes `references/routing.md` from the registry (`rr gen-routing`)                                 |
| `selfcheck.py`         | The single check bar, `rr selfcheck`; run the full suite, never a subset                            |
| `urlaudit.py`          | Audits every cited URL before a page publishes; each must resolve to real content                   |
| `agents.py`            | Subagent reply handling: `AgentReplyError`, `Unanswerable` and `unanswerable()`                     |
| `domains.py`           | Picks the domain for a mode and prompt, and builds the prompt block from the domain references      |
| `fetch.py`             | HTTP fetch with retries and waits (`http_fetch`, `FetchResult`)                                     |
| `footnotes.py`         | Footnote notes and escaping helpers (`Notes`, `esc`, `safe_url`)                                    |
| `keys.py`              | Reads API keys for the skill; prints fingerprints only, per `../references/mcp-client-libraries.md` |
| `log_attempt.py`       | Appends one attempt record to `attempts.jsonl`; `failed_tries` and `build_record`                   |
| `media.py`             | Duration and clock helpers for media asks and ingest                                                |
| `site.py`              | Writes into the site clone and syncs the shared assets                                              |
| `__init__.py`          | Package marker                                                                                      |

## For AI Agents

- Every new Python dependency is installed with `uv pip install` and named in `SKILL.md`. The rule and its ADR are in `../CLAUDE.md`.
- A filter that drops input must report each rejection and its count. Do not drop input silently.
- Build no path from raw text. Route a topic through `workspace.topic_slug`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
