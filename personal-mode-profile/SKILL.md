---
name: personal-mode-profile
description: "The owner's standing work profile: one topic per chat, agent roles, done on a real file, stop means stop, agent briefs, owner-started lanes. Use when starting work, switching topic, dispatching an agent, claiming a step done, launching a run over 10 minutes, or on a mid-chat request outside the chat's topic."
---

# Personal-mode profile

The owner's cross-project working habits. Each rule is checkable.

## One topic per chat

When a request starts a new topic, say so, file a Fibery `Dev/Issue` handoff for it, and give the owner a one-line prompt to open a new chat with, instead of doing it here.

- A topic is one concern, usually one repo. A request that touches a second repo with no link to the chat's first is a new topic.
- A request prefixed `same topic:` is by the owner's word the same topic: do it here.
- File the handoff as a sub-issue under the repo's container issue (see `fibery-mcp.md` in `~/.agents/references`); the one-line prompt names the issue.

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

## Long runs are owner-started lanes

Claude never starts a run longer than about 10 minutes (downloads, splits, feature extraction, remux, sweeps). It writes a ps-wizard script at `~/.local/share/scripts/lanes/<job>.ps1` that calls `Start-Lane` from `~/.local/share/scripts/lane/Lane.psm1`. Then it gives the owner one command for an elevated shell to start that script, and the owner runs it:

`pwsh -NoProfile -File "$HOME/.agents/skills/ps-wizard/scripts/open-wizard.ps1" "<wizard>"`

- The launcher shows the window on the owner's desktop even from a background session, and fails loudly when no window appears. Nothing needs a key press: the wizard calls `Start-WizardRun -Unattended` and its window closes itself when the lane ends.
- Logging is maximal by default: the wizard transcript and `wizard.log`, plus `env.log` in `~/.local/state/lanes/<name>/` with the full pwsh environment record (`Get-WizardEnvironmentRecord`, secret-named values masked) and the job's command line, `out.log`, `err.log` and `exit.json` (exit, reason, duration).
- The lane's worker runs detached and writes `heartbeat.log` every 30 s, with %, done/total and ETA.
- A stuck lane exits by itself: no progress or output for its stall limit (`Start-Lane -StallMinutes`, default 30) kills the job tree and records exit 124.
- The job reports progress by rewriting the file named in `$LANE_PROGRESS` as `{"done": n, "total": m, "item": "..."}`.
- Probes and samples under 10 minutes may run inline.
- Why: TaskStop kills a background task's whole process tree. On 2026-12-16 a plain `Start-Process` child died with its launcher, while the double-spawned lane worker outlived its launcher's TaskStop. On this machine `Win32_Process.Create` returns 8. The owner asked for the one-line command, unattended runs, auto-logging, auto-exit when stuck and maximal environment logging on 2026-12-16 ("generate 1 liner cmd 4 me to run"; "Auto start as admin ... no key press. Auto log. Auto exit ps1 if they get stuck"; "Default to maximal logging always. All environment level info too for pwsh").

## Enforcement

- The one-topic rule is enforced by `~/.claude/hooks/topic-guard.mjs`: a nudge at 2 repos written, prompts blocked at 3; a `same topic:` prefix passes.
- The 2-subagent cap is enforced by `~/.claude/hooks/subagent-cap.mjs`.

## Evidence

Owner ruling 2026-12-15 (session 7e212743): a chat that began as hook work grew to torrents, the site, Discogs, box tagging and Daily-Sync; the owner asked to be forced or nudged back on course. It reverses the #356 "no new rule" close.

## Layering

This profile layers under project rules: a repo's `CLAUDE.md` or skill wins where it conflicts.
