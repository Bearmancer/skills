# assets

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

The single-page decision form that the form server returns.

## Key Files

| File        | Description                                                                                         |
| ----------- | --------------------------------------------------------------------------------------------------- |
| `form.html` | Form page: loads `form.json`, posts answers to `submit`, and keeps unsent drafts in browser storage |

## For AI Agents

- `form.html` fetches `form.json` and `submit` by relative URL. The routes in `scripts/form.py` must stay in step with them.
- The classic script must not declare certain top-level names. The rule and its reason are in `../CLAUDE.md`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
