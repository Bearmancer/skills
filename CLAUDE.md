# Skills

Agent skills, one folder per skill. Each skill's `SKILL.md` frontmatter says what it is and when it loads; read that, not a list kept here.

## Writing docs in this repo

Every doc here is written to survive change. A doc that copies a fact goes stale the day the fact moves; a doc that points to the fact does not.

- **Point, don't copy.** Each fact has one home: the code, a config file, a schema, `--help` output, the tracker, or one doc. Everything else names that home and stops. A copied fact is a cache; keep one only when the lookup is genuinely expensive, and say what it caches.
- **Say nothing that is enforced elsewhere.** If a hook, a workflow, a test, a schema, a generated-file header or the folder layout already enforces or states a rule, the doc leaves it out entirely. The enforcer is the source of truth.
- **Say nothing that can be looked up live.** No counts, lists or inventories of things a query returns: skills, issues, Projects, labels, branches, versions. Name the query instead.
- **Write what no lookup reveals.** The unwritten convention, the reason behind a choice, the gotcha no config confesses. Record a hard-to-reverse decision and its reason as an ADR in `docs/adr/`.
- **No environment ties.** No absolute or machine-specific paths, user names, drive letters or install locations. Paths are relative to the file's own folder or resolved at run time. A skill reaches another skill by its name, never by a relative path.
- **Brief.** Cut every sentence that changes nothing versus the default. One meaning, one place.

Writing a skill, `SKILL.md`, or this file: use the `writing-for-agents` skill.

## Conventions

- A test or script that runs nested `git` commands unsets the inherited `GIT_*` variables. Why: a nested git test inherited them, hit the real repo and set `core.bare=true`.
- A commit or PR trailer names the model that the session's attribution reminder gives. Why: owner ruling 2026-12-13.
- After any `bunx skills` operation, check that every pin in the skill lock file resolves with `git cat-file -e`, and run long `bunx skills` jobs only on a quiet host. Why: interrupted runs wrote pins from a transient clone, leaving most pins at unreachable commits.

## Agent skills

### Issue tracker

Issues live in Fibery as `Dev/Issue` rows under the Skills repo's topic Projects, not in GitHub Issues. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default triage labels plus `bug` and `enhancement`, in Fibery's `Dev/Labels`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root, created when first needed. See `docs/agents/domain.md`.
