# scripts

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Python tools the skill-creator workflow runs: benchmark aggregation, trigger evaluation, description optimization, validation and packaging.

## Key Files

| File                     | Description                                                                                                  |
| ------------------------ | ------------------------------------------------------------------------------------------------------------ |
| `__init__.py`            | Empty; makes `scripts` a package                                                                             |
| `utils.py`               | `parse_skill_md`: reads name and description from SKILL.md frontmatter                                       |
| `aggregate_benchmark.py` | Aggregates per-run `grading.json` files into `benchmark.json` and `benchmark.md` with mean, stddev and delta |
| `run_eval.py`            | Runs trigger queries through `claude -p` against a temporary command file and reports trigger rates          |
| `improve_description.py` | Asks `claude -p` for a better description from eval results                                                  |
| `run_loop.py`            | Loops `run_eval` and `improve_description` on a train/test split and returns the best description            |
| `generate_report.py`     | Renders `run_loop` output as an HTML report                                                                  |
| `quick_validate.py`      | Validates SKILL.md frontmatter                                                                               |
| `package_skill.py`       | Validates a skill folder and zips it into a `.skill` file                                                    |

## For AI Agents

- Run as modules from the skill-creator folder (`python -m scripts.<name>`): scripts import each other as `scripts.<module>`, so running a file directly breaks the imports.
- `package_skill.py` leaves out `evals/` at the skill root, `__pycache__`, `node_modules`, `*.pyc` and `.DS_Store`; evals never ship in a `.skill`.
- `run_loop.py` hides `test_` keys from the history it gives `improve_description`, and picks the best description by test score; keep both so the description is not tuned on the held-out queries.
- `aggregate_benchmark.py` reads both `eval-N/` directly under the benchmark folder and the older `runs/eval-N/` layout; keep both.

## Dependencies

- `claude` CLI, run as a subprocess by `run_eval.py` and `improve_description.py`
- `pyyaml`, imported by `quick_validate.py`

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
