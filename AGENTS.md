# Skills

Agent skills, one folder each in `skills/`. The repo root is also the Claude plugin and its marketplace, both defined in `.claude-plugin/`.

## Work

- Run `git config core.hooksPath .githooks` once per clone, before the first commit.
- Run a skill's selfcheck in full, never a subset.
- After any `bunx skills` operation, check every pin in the lock file it writes with `git cat-file -e`, and run long `bunx skills` jobs only when nothing will interrupt them: an interrupted run writes pins from a transient clone.

## Where things go

- A skill's rules live in its `SKILL.md`, a reference it points to or a script header. A skill folder holds no `CLAUDE.md`: a nested one is never loaded with the skill.
- A skill keeps its files in its own folder and reaches another skill by name.
- These instructions stay in this file, which `.claude/CLAUDE.md` imports: the strict plugin check fails on a `CLAUDE.md` at the root.

## Docs

Every doc stays true when the code, the tracker or the world moves.

- Point to where a fact is defined or enforced; never copy it.
- Leave out what a hook, test, schema, generated-file header or the folder layout already states, and any count or list a lookup returns: name the lookup.
- Rewrite a changed fact in its one home, with no amendments, history or dates.
- Paths are relative to the file's folder or resolved at run time.

Each doc takes the format of its kind: agent instructions (`CLAUDE.md`, `AGENTS.md`, a skill folder), reader docs (`README.md`, docs pages), agent setup (`docs/agents/`) or domain model (`GLOSSARY.md`, `docs/adr/`). A doc that fits no kind is deleted. Plans, specs, research notes and status live in the tracker, not the repo.

## Agent skills

### Issue tracker

Fibery, for issues, plans and specs. See `docs/agents/issue-tracker.md`.

### Triage labels

Default triage label names, in Fibery's `Dev/Labels`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/`. See `docs/agents/domain.md`.
