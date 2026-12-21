# Skills

Agent skills, one folder per skill.

## Writing docs in this repo

Every doc here follows the `writing-for-agents` skill: one home per fact, pointers instead of copies. On top of that:

- Leave out any rule that a hook, workflow, test, schema, generated-file header or the folder layout already enforces or states.
- Name the query for anything a lookup returns (skills, issues, Projects, labels, branches, versions). Never list or count it.
- Write paths relative to the file's folder or resolve them at run time. A skill reaches another skill by its name.

## Conventions

- A test or script that runs nested `git` commands unsets the inherited `GIT_*` variables. Why: a nested git test inherited them, hit the real repo and set `core.bare=true`.
- After any `bunx skills` operation, check that every pin in the lock file it writes resolves with `git cat-file -e`, and run long `bunx skills` jobs only when nothing will interrupt them. Why: interrupted runs wrote pins from a transient clone, leaving most pins at unreachable commits.

## Agent skills

### Issue tracker

Issues live in Fibery as `Dev/Issue` rows under the Skills repo's topic Projects, not in GitHub Issues. See `docs/agents/issue-tracker.md`.

### Triage labels

Default triage label strings, in Fibery's `Dev/Labels`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context. See `docs/agents/domain.md`.
