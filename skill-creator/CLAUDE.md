# skill-creator

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

The skill for creating, evaluating and improving other skills. It bundles the grading, comparison and analysis subagent prompts, the review viewer, the benchmark and description-optimization scripts, and the packager.

## Key Files

| File          | Description                                                                             |
| ------------- | --------------------------------------------------------------------------------------- |
| `SKILL.md`    | Entry point: create, test, review and improve loop, description optimization, packaging |
| `LICENSE.txt` | Apache License 2.0 text                                                                 |

## Subdirectories

| Directory      | Purpose                                                                                                                              |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| `agents/`      | Prompts for the grader, blind comparator and analyzer subagents (see `agents/CLAUDE.md`)                                             |
| `assets/`      | `eval_review.html`, the template for reviewing trigger eval queries (see `assets/CLAUDE.md`)                                         |
| `eval-viewer/` | `generate_review.py` and `viewer.html`: the review page for iteration outputs and benchmark (see `eval-viewer/CLAUDE.md`)            |
| `references/`  | `schemas.md`: JSON shapes for evals, grading, benchmark and related files (see `references/CLAUDE.md`)                               |
| `scripts/`     | Python tools for benchmarking, description optimization, validation and packaging; see `scripts/CLAUDE.md` (see `scripts/CLAUDE.md`) |

## For AI Agents

- Keep the `grading.json` expectation fields `text`, `passed`, `evidence` identical in `agents/grader.md`, `references/schemas.md` and `eval-viewer/viewer.html`; the viewer reads those exact names.
- `agents/analyzer.md` holds two prompts: the post-hoc analyzer and "Analyzing Benchmark Results". `SKILL.md` points to the second by heading, so do not rename it.
- `assets/eval_review.html` is filled by replacing `__EVAL_DATA_PLACEHOLDER__`, `__SKILL_NAME_PLACEHOLDER__` and `__SKILL_DESCRIPTION_PLACEHOLDER__`; keep all three.
- `eval-viewer/generate_review.py` skips run directories named `skill` or `inputs` and hides `transcript.md`, `user_notes.md` and `metrics.json` from output listings; do not give real outputs those names.
- SKILL.md frontmatter must pass `scripts/quick_validate.py`: only `name`, `description`, `license`, `allowed-tools`, `metadata`, `compatibility`; description under 1024 characters with no angle brackets. Packaging fails otherwise.

## Dependencies

- `claude` CLI, called by `scripts/run_eval.py` and `scripts/improve_description.py`
- `pyyaml`, imported by `scripts/quick_validate.py`
- `lsof`, optional, used by `eval-viewer/generate_review.py` to free its port
- Google Fonts and the SheetJS CDN, loaded by `eval-viewer/viewer.html`; fonts also by `assets/eval_review.html`

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
