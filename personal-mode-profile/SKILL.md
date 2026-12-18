---
name: personal-mode-profile
description: "The owner's standing work profile: one topic per chat, agent roles, done on a real file, stop means stop, agent briefs. Use when starting work, switching topic, dispatching an agent, claiming a step done, or on a mid-chat request outside the chat's topic."
---

# Personal-mode profile

The owner's cross-project working habits. Each rule is checkable.

## One topic per chat

When a request starts a new topic, say so, file a Fibery `Dev/Issue` handoff for it, and give the owner a one-line prompt to open a new chat with, instead of doing it here.

- A topic is one concern, usually one repo. A request that touches a second repo with no link to the chat's first is a new topic.
- A request prefixed `same topic:` is by the owner's word the same topic: do it here.
- File the handoff as a sub-issue under the repo's container issue; the one-line prompt names the issue.

## Roles

The main session orchestrates only: it plans, dispatches, relays and checks.

- Sonnet executor agents write and run all code and scripts.
- Haiku agents do low-level lookups.
- Opus agents review or plan.
- At most 2 subagents run at once.
- Why: the owner said it three times on 2026-12-16 ("Use Sonnet for executor. You're orchestrator. Haiku for low level."; "Ebsure tgeyre Sonnet"; "Utilize Sonnet for execution, you are orchestrator"), and the main session still wrote 22 scripts.

## Done means a real file passed

A step is done when it ran on a real input and wrote a passing result to disk. Show that result's path and check before saying done.

- Proof is the output file read back from disk after a run on real input.
- A synthetic-input test, a leftover `.partial` or log file, and an agent's report each show only that something ran.
- Why: on 2026-12-16 61 PCM tests passed while the first real AAC cut overshot by 5.4 s; a move script passed every test and crashed on its first real run; a `.partial` file was taken as proof of a window that did not exist (owner: "There is no window").

## Stop means stop

When the owner says stop or hard stop, end all work, start nothing, and resume only on the owner's word.

- Why: 2026-12-16 "hard stop" and "stop everythin". The Stop hook was removed that day (`~/.claude` PR #32) after it kept blocking.

## Retired tools stay retired

A tool or route the owner retires is not proposed again in any later brief, plan or option list. Example: Google Drive and gsync for the Rattle work.

- Why: "Gsync isn't for you. You can just re download original" (2026-12-16), said after three proposals.

## Agent briefs

Every agent brief requires:

- A resume note as the agent's first write: the next step and the path it writes to.
- A write after each item.
- Progress messages to the lead.

The lead checks an agent claim that contradicts the disk (`fd`, `ls`) before relaying it.

- Why: five agents and a question were lost to session ends and usage caps on 2026-12-16; an agent claimed lock files that `fd` showed deleted. Owner: "Ensure 412 agent auto writes after each video".

## Evidence

Owner ruling 2026-12-15 (session 7e212743): a chat that began as hook work grew to torrents, the site, Discogs, box tagging and Daily-Sync; the owner asked to be forced or nudged back on course. It reverses the #356 "no new rule" close.

## Layering

This profile layers under project rules: a repo's `CLAUDE.md` or skill wins where it conflicts.
