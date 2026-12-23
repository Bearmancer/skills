---
name: omc-map
description: "oh-my-claudecode (OMC): choose which of its skills a task needs, put them in order and run them. Use when the user wants OMC for a task and names no skill, or several could fit. Also answers what OMC can do, and what a [MAGIC KEYWORD] block means. Needs the OMC plugin."
---

# omc-map

Takes a task to the oh-my-claudecode skills that it needs, and runs them as one **chain**. It holds what the skills don't say about each other: which of two look-alikes to take, what a driver already contains, what refuses to start, and the order. How a skill works stands in its own body.

## The installed copy decides

Names and behaviour change between OMC releases, so look them up in the copy on this machine:

```
uv run --no-project "<skill dir>/scripts/omc.py" skills [word ...]
uv run --no-project "<skill dir>/scripts/omc.py" path <skill>
uv run --no-project "<skill dir>/scripts/omc.py" check
```

- `skills` lists every skill by the name to call it with, the manual ones apart. Your own skill list hides the manual ones, so a job can look unowned when it isn't.
- `path` prints where the full body is. `omc setup` cuts `skills/<name>/SKILL.md` down to a stub and moves the body.
- `omc.py check` is for [upkeep](#upkeep).
- When a body disagrees with one of OMC's docs, or with this skill, the body wins: the rest trails it.

Without `uv`, take `installPath` from `plugins/installed_plugins.json` in the Claude config folder. The body is then `skill-bodies/<name>/SKILL.md`, or `skills/<name>/SKILL.md` where that is missing.

## Build the chain

1. **State the task**: its goal, its scope, and the check that proves it done. Look in the repo for what is missing. If one is still unknown, the chain starts at Intake. Done when all three are written down, or an Intake skill stands first.
2. **List candidates.** Read the phases that the task touches in [look-alikes.md](references/look-alikes.md), which places every skill beside the ones it is mistaken for. Then search `skills` with one or two distinctive words of the task, for what OMC added since. Done when each candidate has the words of the task that call for it. One that the task only hints at is marked unconfirmed.
3. **Cut.** Keep one skill per look-alike group and at most one [driver](#drivers), and drop whatever that driver contains. A task that one focused pass would finish gets no driver unless the user names one. Done when no two skills left would do the same work.
4. **Read each survivor's body** for when not to use it and what it needs first. Fix a missing prerequisite the way the body says, or tell the user what is missing. Done when every skill left is confirmed by its body and can start.
5. **Order** by phase: Intake, Plan, Build, Check, Ship, Close. A skill from Any phase or While writing goes with the step that uses it. Done when each skill comes after the ones whose output it reads.
6. **Settle what is open** with AskUserQuestion: two look-alikes that both still fit, or a candidate still unconfirmed. Then show the chain on one line, with its stop points. Done when nothing is unconfirmed and the user has seen the chain.

If no skill fits, look for an [agent](references/beyond-skills.md#agents): a security audit, for one, belongs to `oh-my-claudecode:security-reviewer`. If no agent fits either, say so and stop: the nearest-sounding skill would run a whole workflow on the wrong job. A recurring or high-stakes job without an owner goes to `figure-it-out`.

If the user only asked what OMC has for a job, answer with the skill, its slash command and what it needs first, and run nothing.

## Run the chain

Done when every step has reached its end state, or stands on the line that the user can pick up, or when the chain has halted and the user knows what would unblock it.

- **One skill at a time.** Say which skill and why in one line, call it, and follow it to its end state. Then look at the rest of the chain again: its result can add a skill or make one pointless.
- **Call it by its listed name**, with the `oh-my-claudecode:` prefix. Bare names collide with other skills. Two folders differ from their names: `plan` is listed as `omc-plan`, `review` as `omc-review`.
- **A manual skill is the user's to type.** Print its slash command on a line of its own, do the steps that don't need its output, and end with the rest of the chain on one line, so that the user can pick it up.
- **Stop for approval** after `omc-plan`, `ralplan` and `deep-interview` (except with `--autoresearch`): they end at `pending approval`, and "just do it" ends the planning without approving a build. Ask which Build skill takes over.
- **Named by the user only**: `team`, `arena`, `external-context`, `self-improve` and `release`. If one of them is the only fit, ask. A pick in that question counts as naming.
- **Merging is the user's step.** `babysit` and `harbor` stop at merge-ready, `standup` at a merge plan.
- **Halt when a skill reports blocked**, and say what would unblock it.
- **Between phases**, the body of `launch` says under "Context hygiene" whether to go on, read again from disk, hand off or compact.

## Drivers

A driver runs other skills' work inside itself. Two of them in one session, or one beside Claude Code's `/goal`, fight over who keeps it going. The exceptions are `team ralph`, which links the two, and `ultragoal`, which is built on `/goal`.

| Driver           | For                                                      | Contains                                                                   | Watch for                                                                                                                                                              |
| ---------------- | -------------------------------------------------------- | -------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `autopilot`      | An idea to working code, hands off                       | Spec, plan, build, test cycles, architecture, security and code review     | Any `.omc/specs/deep-interview-*.md` stands in for the spec, any `.omc/plans/ralplan-*.md` or `consensus-*.md` for spec and plan. Move one left from another task away |
| `ralph`          | One task that must not end half done                     | Stories with criteria, build, review, `ai-slop-cleaner`, regression checks | Stops at once if it can't run the [OMC command line](references/beyond-skills.md#command-line)                                                                         |
| `team`           | Parts that can be built side by side                     | Plan, requirements, build, verify and fix rounds                           | Needs `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`                                                                                                                         |
| `ultragoal`      | Several ordered goals, over several sessions             | A ledger, then `ai-slop-cleaner`, verification and review at the end       | The user types the `/goal` line that it prints. Until then a hook blocks other tool calls                                                                              |
| `launch`, manual | A feature in several tickets, with sign-offs by the user | Interview, spec, tickets, `loft`, `team`, `tdd`, review, `verify`, PR body | Refuses without a clean `drydock --check`. Its spec and tickets are issues in the repo's tracker                                                                       |
| `self-improve`   | A benchmark to raise by a tournament                     | Research, plans, reviews, builds                                           | Merges the winners into a branch of its own, and pushes it only with `auto_push`. Refuses beside `autopilot` or `ralph`                                                |
| `autoresearch`   | One mission that an evaluator judges                     | Its own rounds                                                             | Takes its mission and evaluator from `deep-interview --autoresearch`, which starts it without an approval stop. Not beside `autopilot`                                 |

After a driver, add `verify` only for what its own gate did not exercise. `autopilot` and `ralph` also draft the PR when publishing was authorised. `launch` opens a draft PR after its first merge.

## Usual chains

`pr` only writes the text. Open the PR once the user has authorised it: `babysit` needs its number.

- **App bug:** `debug --playbook bug-fix`, whose recipe already goes through `execute`, `omc-review` and `verify` → `pr` → `babysit`
- **App bug with several competing causes:** `trace` → `execute` → `omc-review` → `verify` → `pr` → `babysit`
- **Clear feature:** `omc-plan` → approval → `execute`, or `ralph` when it must persist → `omc-review` → `verify` → `pr` → `babysit`
- **Vague feature:** `deep-interview` → approval → `ralplan` → approval → a driver → `interrogate` if it is risky
- **Governed feature:** `drydock` if `CLAUDE.md` or `GLOSSARY.md` is missing, or `drydock --check` has findings → `launch`
- **Destination unknown:** `ask-navigator` → `launch`
- **Red CI on your PR:** `fix-ci` → `verify` → `babysit`

## When OMC's hook starts something

A `[MAGIC KEYWORD: …]` or `[MAGIC KEYWORDS DETECTED: …]` block means that a pattern matched words in the prompt, and the match can be an accident: "make me a script" starts `autopilot`, and the word "wiki" starts `wiki`.

- **The user meant it:** the named skills are chain members. Call each one once, in phase order.
- **The user didn't:** say so in one line and do what they asked. If the block names `ralph`, `autopilot`, `ultragoal` or `ralplan`, run `cancel` first: the match has already armed that mode, and minutes later the first three keep the session from stopping.

[beyond-skills.md](references/beyond-skills.md) covers the rest of OMC: how to switch a keyword off, its agents, command line, tools, hooks and saved state, and what differs on Windows.

## Upkeep

After an OMC update, run `omc.py check`. It lists the installed skills that these files don't place yet, and the names here that OMC has dropped. In these files a lowercase word alone in backticks is always the name of an OMC skill, because that is what the check reads.
