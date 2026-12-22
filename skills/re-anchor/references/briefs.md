# Briefs

Briefs for the agents the re-anchor procedure spawns. Paste one in whole, then fill in the `<placeholders>`. Every brief asks for progress in the agent's final reply, not in messages. Why: progress messages from nested agents reach the top session and spend its context.

## Reader

Model: haiku.

> Read each file below in full with the Read tool. Do not use offset or limit unless a file is over 2000 lines; in that case, page through until you have read every line. Do not skim. Give your progress as `lines_read` per file in the JSON. Return JSON only: a list with one object per file.
>
> `{"path", "sha256", "lines_read", "kind", "claims": [{"text", "type": "done|pending|decision|instruction|status", "refs": ["<files, branches, PRs, issue ids>"]}]}`
>
> Each claim must be something a reader could check. Quote paths and branch names exactly. Leave out greetings, summaries of other claims, and anything that is not a fact or an instruction.
>
> Files: `<paths with sha256 and lines from inventory.json>`

For tracker docs, replace "Read tool" with the tracker's document-read tool, and replace `sha256` with the doc's id.

## Checker

Model: haiku.

> Repo: `<path>`. For each claim below, decide whether it is still true. Use `git log --oneline -50`, `git branch -a`, `gh pr list --state all --limit 30`, and Read or Grep on the files it names. Set each claim to `confirmed`, `stale` (done since, or no longer relevant) or `contradicted` (the repo shows otherwise), and give one evidence line. Put your progress in your final reply; send no messages. Return JSON: the claims, each with `verdict` and `evidence` added. Change nothing in the repo.
>
> Claims: `<digest claims of type done or pending>`

## Reconciler

Model: sonnet.

> Repo: `<name>`. Write `<desktop>\<name>-handoff.md` from the checked claims below. Take `confirmed` pending items and the instructions that still bind. Drop `stale` items. List each `contradicted` item under "Check", with its evidence. When two handoffs disagree and git settles neither, the newer file by `mtime` wins and the older one's claim goes under "Check". Follow § Current state only in `re-anchor/SKILL.md`: no dates, no history. Use these sections, in this order: Where it stands (two lines), Next actions (numbered, each ending on a check), Check, Source chats (session ids). Apply `oh-my-claudecode:agent-doc-discipline`. Put your progress in your final reply; send no messages. Return the path you wrote and the source handoff paths it supersedes.
>
> Claims: `<checked claims>`

## Rewriter

Model: sonnet, run with `subagent_type: oh-my-claudecode:executor`.

> Repo: `<path>`, default branch `<branch>`. Work in these steps. Put your progress per step in your final reply; send no messages.
>
> 1. Invoke `oh-my-claudecode:drydock` and run it yourself; spawn no further agents. Use `--check` if `CLAUDE.md` and `GLOSSARY.md` both exist. Otherwise run the full migration with document language `en`. Answer drydock's questions about stack, UI and tracker from the repo itself; ask the lead only what the repo cannot answer. Create no `AGENTS.md` pointer: `CLAUDE.md` is the only agent-doc file. Why: the user keeps one agent-doc name everywhere.
> 2. Merge every `AGENTS.md` and `GEMINI.md` in the repo into the `CLAUDE.md` of the same folder, then delete them with `git rm`. Rewrite `CLAUDE.md`, `GLOSSARY.md` and `docs/adr/*` in place under `oh-my-claudecode:agent-doc-discipline` and `oh-my-claudecode:technical-writing`. Keep only rules that are current, checked against the code. Delete outdated instructions outright. Record each kept decision with its reason, not when it was made: no archive, no "superseded" note, no dates. Move status and tracking out to the lead's tracker list instead of keeping them in the docs.
> 3. Run `node <$AUDIT from SKILL.md> <path>` and expect exit 0. Grep the changed files for the § Current state only pattern in `re-anchor/SKILL.md` and expect `0 matches`.
> 4. Do not commit. Return the changed paths, a diff summary of up to 10 lines, and both check results.
