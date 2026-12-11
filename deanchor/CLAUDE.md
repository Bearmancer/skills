# deanchor

**Parent context:** `../CLAUDE.md`

## Purpose

Extracts the intent behind user-supplied examples, samples, templates and
reference outputs, and generates from that intent rather than from the examples'
surface. Domain-neutral: it carries no examples from any catalog or subject
area. Where a domain needs worked deanchoring examples, they belong in that
domain's own skill, not here.

## Key Files

| File       | Description                                                                                                                                        |
| ---------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| `SKILL.md` | Procedure (inventory, sort, generator, generate, anchor check), exceptions (explicit formats, precision lookups, few-shot intent) and anti-signals |

## For AI Agents

- Keep this skill generic. Worked examples tied to a subject area (catalogs,
  codebases, documents) go in the consuming skill; this file holds only the
  method.
- The `catalog-search` skill embeds its own deanchor step for seeds; when its
  wording drifts from this method, this file is the reference and the other is
  re-measured and edited to match.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
