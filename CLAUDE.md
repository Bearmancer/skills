# Skills

Agent skills, one folder per skill.

## Docs

Every doc in this repo is anti-brittle: it stays true when the code, the tracker or the world moves, because it holds nothing that can go stale on its own.

- **Pointers, not copies.** Point to where a fact is defined or enforced; never repeat it.
- **Brief.** Nothing a hook, workflow, test, schema, generated-file header or the folder layout already enforces or states. No counts or lists a lookup returns; name the lookup.
- **Rewrite, never amend.** Rewrite a changed fact in place in its one home. No amendment notes, superseding bullets or history; git keeps history.
- **No dates.** No ruling dates, read dates or other timestamps.
- **No environment ties.** Paths are relative to the file's folder or resolved at run time; a skill reaches another skill by name.

Each doc takes a format from the Matt Pocock skill pack; a doc that fits none is deleted.

| Doc                        | Format from              |
| -------------------------- | ------------------------ |
| `CLAUDE.md`, `AGENTS.md`   | writing-for-agents       |
| `README.md`, docs pages    | perfect-docs             |
| `docs/agents/*.md`         | setup-matt-pocock-skills |
| `GLOSSARY.md`, `docs/adr/` | domain-modeling          |

Plans, specs, research notes and status files live in the issue tracker, not the repo.

## Conventions

- A test or script that runs nested `git` commands unsets the inherited `GIT_*` variables. Why: a nested git test inherited them, hit the real repo and set `core.bare=true`.
- After any `bunx skills` operation, check that every pin in the lock file it writes resolves with `git cat-file -e`, and run long `bunx skills` jobs only when nothing will interrupt them. Why: interrupted runs wrote pins from a transient clone, leaving most pins at unreachable commits.

## Agent skills

### Issue tracker

Fibery `Dev/Issue` rows, not GitHub Issues. See `docs/agents/issue-tracker.md`.

### Triage labels

Default triage label strings, in Fibery's `Dev/Labels`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context. See `docs/agents/domain.md`.
