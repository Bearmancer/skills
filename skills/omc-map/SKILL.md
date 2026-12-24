---
name: omc-map
description: "Picks the oh-my-claudecode (OMC) skills and agents for a task, in order. Use for a task of more than one step or one that delivers a new document or other deliverable file, when the user wants OMC for a task and names no skill, asks what OMC has for a job or which of two OMC skills to use, wants this map updated to a new OMC, or when a [MAGIC KEYWORD] block appears. Not for other simple questions. Needs the OMC plugin."
---

# omc-map

Finds the oh-my-claudecode (OMC) skill that a task needs, or its **route**: a chain of skills run one after another. A **fork** is a question that has several valid paths. Many requests need one skill or none, so start with [one question](#one-question-one-skill).

## Look things up in the installed copy

```
uv run --no-project "<skill dir>/scripts/omc.py" skills [word ...]
uv run --no-project "<skill dir>/scripts/omc.py" path <skill>
uv run --no-project "<skill dir>/scripts/omc.py" forks [skill | "words copied from a question" ...]
```

`skills` lists each skill by the name to call it with, manual ones apart; your own skill list hides those. Give it words: without any it prints every description. `path` prints where a full body is, because `omc setup` leaves only stubs in `skills/`. `forks` alone lists every question that has several valid paths, with the skills among them; with a skill or other words, it prints each table that has a row for it or holds it in its heading or text: what each path does, when, why and at what price. A body wins over this map and over OMC's docs.

If `skills` says that OMC has **changed since this map was checked**, and the installed version is the newer one, read the body of each changed skill you are about to use, before you rely on a row here. Then have a background agent follow [UPDATE.md](UPDATE.md), so that the task isn't held up, and tell the user in one line. It ends in a PR on the user's own repository of this skill, which is what this skill is set up to do. When the installed OMC is the older one, tell the user to update OMC and leave the map alone; after an update, `whats-new` ⌨ asks about the switches that wait. At the same version, somebody edited OMC here: read the changed bodies and leave the map alone.

## One question, one skill

A request that wants an answer or a single action has no route, only a fork: find its question with `forks`, and pick the row by the rules in [forks.md](references/forks.md), which also explains the ⛔ and ⌨ marks. Asked what OMC has for a job, name the skill, or the route from [routes.md](references/routes.md), its slash command and what it needs, and start nothing; a route there is the minimum, and [triggers.md](references/triggers.md) adds to it. Asked which of two to use, answer with the row's what, when, why and price. A fix that one edit finishes needs no OMC skill at all: make it and check it.

To run a skill, read its body for what it needs and when not to use it, call it by its listed name with the `oh-my-claudecode:` prefix, and follow it to its end state.

Where your standing instructions set agent, model and effort by kind of work, they decide, over any agent or model that this map or a skill body names.

## Work of more than one step

When one answer, one skill or one edit can't finish the task, read [charting.md](references/charting.md) and follow it before you search, plan or edit. It holds the triggers and the order that no single skill knows.

## Where a run stops for the user

- **⌨, a skill that only the user can start.** Print its slash command on a line of its own, do what doesn't wait for it, and say where the route goes on. If it stands in the middle, use its stand-in from [folds.md](references/folds.md#stand-ins) and offer the command as the stronger choice.
- **A plan.** `omc-plan`, `ralplan` and `deep-interview` end at `pending approval`, with these exceptions, which start work: approval in `ralplan --interactive` or `omc-plan --consensus --interactive`; `autopilot`, `ralph` or `team` picked from the closing menu of `deep-interview`; and `deep-interview --autoresearch`, which starts `autoresearch` itself. "Just do it" ends the planning; the build still needs its own yes.
- **Consent of its own:** `team`, `arena`, `self-improve`, a persistent mode, `release`, paid providers, and every push or PR on the route. A user has given it by naming that skill, or by asking for that run, push, PR or release.
- **The merge.** It is always the user's.

## When OMC's hook starts something

A `[MAGIC KEYWORD: …]` or `[MAGIC KEYWORDS DETECTED: …]` block means that a pattern matched words in the prompt. "Make me a script" is enough to start `autopilot`.

- **Meant:** if the named skill finishes the request by itself, run it. Otherwise it **drives** the work, holding it in a loop of its own: chart around it by [charting.md](references/charting.md), **scouting** first (finding out which piece of work to take) if the task leaves that open.
- **Not meant:** say so in one line and do what was asked. If it names `ralph`, `autopilot`, `ultragoal` or `ralplan`, run `cancel` first, because the match has armed that mode and the first three can later keep the session from stopping.

[engine.md](references/engine.md) covers the rest of OMC: agents, command line, tools, hooks, saved state, Windows. When no skill fits the job, look there for an agent before you say that nothing fits.
