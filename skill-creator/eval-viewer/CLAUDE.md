# eval-viewer

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Review page for eval results: iteration outputs and the benchmark.

## Key Files

| File                 | Description                                                        |
| -------------------- | ------------------------------------------------------------------ |
| `generate_review.py` | Discovers run directories with outputs, and serves the review page |
| `viewer.html`        | The review page that `generate_review.py` serves                   |

## For AI Agents

- `generate_review.py` skips run directories named `skill` or `inputs`, and hides `transcript.md`, `user_notes.md` and `metrics.json` from output listings. Do not name real outputs with those names.
- `viewer.html` reads the `grading.json` field names `text`, `passed` and `evidence`. Keep them in step with `../agents/grader.md`.

## Dependencies

- `lsof`, optional, used by `generate_review.py` to free its port.
- Google Fonts and the SheetJS CDN, which `viewer.html` loads.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
