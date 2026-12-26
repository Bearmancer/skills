# Domain docs

Single-context: `GLOSSARY.md` at the repo root holds the terms, `docs/adr/` the decisions.

Before changing an area, read `GLOSSARY.md` and the ADRs that touch it. A missing one needs no action: it is written when a term or decision is settled.

A skill's own glossary or design record, reached from its `SKILL.md` or references, is read before working in that skill.

- Name things, in issues, proposals, code and tests, as `GLOSSARY.md` does, and avoid the words it lists under Avoid. It wins any conflict of terms.
- When your work contradicts an ADR, tell the owner instead of overriding it.
