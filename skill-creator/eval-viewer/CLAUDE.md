# eval-viewer

**Parent context:** `../CLAUDE.md`

## Purpose

Review page for eval results: iteration outputs and the benchmark.

## Key Files

| File                 | Description                                                        |
| -------------------- | ------------------------------------------------------------------ |
| `generate_review.py` | Discovers run directories with outputs, and serves the review page |
| `viewer.html`        | The review page that `generate_review.py` serves                   |

## For AI Agents

- `generate_review.py` skips run directories named `skill` or `inputs` and hides `transcript.md`, `user_notes.md` and `metrics.json` from output listings; never give real outputs those names.
- `viewer.html` reads the `grading.json` fields `text`, `passed`, `evidence` (rule: `../CLAUDE.md`).

## Dependencies

- See `../CLAUDE.md`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
