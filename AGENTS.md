# Skills

Agent skills, one folder per skill in `skills/`. The repo root is also a Claude plugin and its marketplace, both defined in `.claude-plugin/`.

## Docs

Every repo doc is anti-brittle: it stays true when the code, the tracker or the world moves, because it holds nothing that can go stale on its own.

- **Pointers, not copies.** Point to where a fact is defined or enforced; never repeat it.
- **Brief.** Nothing a hook, workflow, test, schema, generated-file header or the folder layout already enforces or states. No counts or lists a lookup returns; name the lookup.
- **Rewrite, never amend.** Rewrite a changed fact in place in its one home. No amendment notes, superseding bullets or history; git keeps history.
- **No dates.** No ruling dates, read dates or other timestamps.
- **No environment ties.** Paths are relative to the file's folder or resolved at run time; a skill keeps its files in its own folder and reaches another skill by name. The one exception is the owner's Fibery guide, `~/.claude/fibery.md`.

Each doc takes a format from the Matt Pocock skill pack; a doc that fits none is deleted.

| Doc                        | Format from              |
| -------------------------- | ------------------------ |
| `CLAUDE.md`, `AGENTS.md`   | writing-for-agents       |
| `README.md`, docs pages    | perfect-docs             |
| `docs/agents/*.md`         | setup-matt-pocock-skills |
| `GLOSSARY.md`, `docs/adr/` | domain-modeling          |
| A skill's folder           | writing-for-agents       |

Plans, specs, research notes and status files live in the issue tracker that `docs/agents/issue-tracker.md` names, not the repo.

## Conventions

- Run every selfcheck in full, never a subset.
- Run `dprint fmt` before every push. Why: master requires the `format` check, which fixes nothing itself.
- Raise the last part of the plugin version for an edit to a skill, and the middle part when a skill is added or removed.
- A selfcheck runs only when the `changes` job in `.github/workflows/checks.yml` matches a changed path: rename a watched folder and its pattern in the same change. Why: a stale pattern skips the check without failing.
- Agent instructions stay in this file, with `.claude/CLAUDE.md` importing it. Why: the strict plugin check fails on a `CLAUDE.md` at the root.
- A skill's rules live in its `SKILL.md`, a reference it points to, or a script header; a skill folder holds no `CLAUDE.md`. Why: a nested `CLAUDE.md` is never loaded with the skill.
- After any `bunx skills` operation, check that every pin in the lock file it writes resolves with `git cat-file -e`, and run long `bunx skills` jobs only when nothing will interrupt them. Why: an interrupted run writes pins from a transient clone.

## Agent skills

### Issue tracker

Fibery, for issues, plans and specs. See `docs/agents/issue-tracker.md`.

### Triage labels

Default triage label strings, in Fibery's `Dev/Labels`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context. See `docs/agents/domain.md`.
