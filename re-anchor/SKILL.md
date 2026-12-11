---
name: re-anchor
description: "Re-anchors a folder of git repos to one truth: consolidates scattered handoff docs into one per repo checked against git, cancels stale OMC runs, reconciles tracker docs (Fibery, Linear, Notion or similar) with repo docs, migrates every repo to the drydock harness with CLAUDE.md-only docs, prunes every branch and worktree so only master exists and equals origin/master, then plans the remaining work and hands it to autopilot. Haiku and Sonnet only. Use whenever the user says re-anchor, consolidate or prune handoffs, clean up doc drift or sprawl, prune branches or worktrees across repos, sync the tracker with the repos, migrate repos to drydock, or wants to know which of several handoff docs is still true."
---

# Re-anchor

Admin cleanup across every repo under `$DEV`. It ends with one handoff per repo, docs that match the code, a tracker that matches the docs, `master` as the only branch, and a plan running under autopilot.

## Scope ceiling

- Use it for cleanup and re-planning across repos. A single doc edit in one repo goes through `oh-my-claudecode:execute`. Why: phase 1 alone reads every agent doc in every repo.
- It writes only these files: the consolidated handoffs, drydock faces, rewritten `CLAUDE.md` and ADRs, and tracker docs. Code changes go into the plan in phase 8. Why: cleanup that also changes code cannot be reviewed as cleanup.

## Roots

Resolve these before phase 1, from the user's request first, then from their `CLAUDE.md`. Ask once, with AskUserQuestion, for any root still unknown. Why: a guessed root reads or deletes in the wrong place.

| Name       | Meaning                                                              | Default when unnamed                                        |
| ---------- | -------------------------------------------------------------------- | ----------------------------------------------------------- |
| `$DEV`     | the folder whose subfolders are the repos                            | none: ask                                                   |
| `$DESKTOP` | where handoffs live                                                  | the user's Desktop                                          |
| `$TEMP`    | a second place stray handoffs land                                   | the OS temp folder                                          |
| `$OMC`     | OMC home with `state/`                                               | `~/.omc`                                                    |
| tracker    | the work tracker, its spaces, its gotchas doc and its invariant gate | as named in the user's `CLAUDE.md`; none means skip phase 4 |
| `$AUDIT`   | `scripts/shipyard-audit.mjs` under the highest OMC plugin version    | found under `~/.claude/plugins/cache/omc/oh-my-claudecode/` |

`$W` is `$OMC/re-anchor/`, where every file a run writes goes; never the session scratchpad, which can be cleared mid-run. `$SKILL` is this skill's folder, and `$SID` is the current session id.

## Model rules

Every Agent call passes `model` explicitly. Opus is never used. Why: this is admin work, and Opus would spend a large share of the user's allowance on it.

| Work                                                           | Model                        |
| -------------------------------------------------------------- | ---------------------------- |
| Inventory, gate, git listing                                   | none: `scripts/inventory.py` |
| Full-read digests, claim checks, read-only lookups             | haiku                        |
| Per-repo reconcile, tracker verdicts, doc rewrite, plan, build | sonnet                       |

Every haiku agent runs with `effort: xhigh`. Why: a full read at low effort drifts into skimming, and haiku at xhigh still costs less than sonnet.

Delegation starts at the per-repo steps (phase 3.4 onward). Inventory, gate and git listing stay in the main loop as scripts. Why: per-repo work is where docs multiply past what the main loop can hold. A per-repo step that cannot settle a question from the docs and git (which handoff is right, where a doc belongs, whether a branch is finished) adds it to `$W/ambiguities.json` with its evidence and moves on. Before each phase's user question, spawn one sonnet agent with `effort: medium` on the whole list. It settles what the evidence supports; only the rest goes to the user. Why: one batched agent costs less than one per question, and the user is asked once. Do not use `oh-my-claudecode:ask`: it starts a separate CLI with no model flag, so it can run Opus.

Before dispatching agents in parallel, check that no two own the same files or the same step, and that each brief names one owner. Why: overlapping ownership merged three briefs into one.

OMC skills that launch Opus by default (`plan`, `ralplan`, `autopilot`, `drydock`) run with every agent they launch set by this table. If a skill cannot take the override, use the next lighter skill: `ralplan` falls back to `plan`.

## Reading rules

- Every doc is read in full. Skimming, sampling and reading the first screen are not allowed. Why: a handoff's last line is often the open item.
- In batched mode, the main loop never reads a raw doc. Haiku readers return digests (`references/briefs.md` § Reader). Why: the digest is about a tenth of the doc's size.
- A digest counts only when its `lines_read` is within one of the inventory's `lines` for that file. Why: Read counts a trailing newline as an extra line.
- Save each digest as `$OMC/re-anchor/digests/<sha256>.json`. A doc marked `unchanged` reuses its saved digest. Why: a rerun then reads only what changed.

## Scale

Phase 1 decides how the rest runs:

- **Inline** when `read_chars` is at most 60000 and at most two repos are in scope. The main loop reads each doc with Read, checks claims itself, and rewrites docs itself, following the output rules of the matching brief in `references/briefs.md`. It spawns no agents. Why: one spawned agent costs more tokens before it starts than these docs cost to read.
- **Batched** otherwise, as the procedure below describes.

A request that names only some of the work runs phase 1, then only the phases it names. The close lists the phases skipped. Why: a branch cleanup does not need the tracker read.

## Current state only

Every doc this skill writes states what is true now and why: the decision, its reason, and the rule that follows. It carries no dates in its name, headings, frontmatter or body, and no history of what it replaced. Why: when something happened is in `git log`, and a dated or historical line reads as still binding after it stops being true.

The check for this, used in phases 3, 5 and 7, is the case-insensitive pattern `\b20\d\d[-/.]\d\d?([-/.]\d\d?)?\b|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2},? 20\d\d\b|\b(deprecated|superseded|addendum|amended|as of|previously|formerly|no longer)\b`. It must match nothing in the written docs.

## Failure rule

A done check that fails twice stops that phase. Report what failed, why, and the next step, then continue with phases that do not depend on it. Why: retrying a failing step a third time rarely changes the result and burns the budget.

## Procedure

1. **Inventory.** Run `uv run $SKILL/scripts/inventory.py --dev $DEV --extra $DESKTOP --extra $TEMP --omc-home $OMC --session $SID --out $W/inventory.json`. Pass `--prev` with the last run's file to skip unchanged docs. Done when: exit 0 and the summary prints `repos=` greater than 0. The printed per-repo table is enough to plan the run; open `inventory.json` only for the fields a phase needs. Why: the JSON lists every doc and costs more to read than the table. On failure, report the stderr line and stop.
   - If `read_chars` is above 600000, stop and ask with AskUserQuestion before spawning readers. Why: past that size the run stops being cheap.
2. **Stale runs.** For each `active_state` entry, find its session with `search_session_transcripts` on the session id. Ask the user once, with AskUserQuestion, which runs to cancel. Clear each approved run with `oh-my-claudecode:cancel` from that session's project path. Done when: every entry is either cleared or marked kept by the user. If a cancel leaves the state file active, report its path and leave it for the user. Never cancel an unapproved run: a parked prompt may be waiting on the user.
3. **Handoffs.**
   1. Spawn one haiku reader per batch: the repo batches, plus `loose_batches` for `$DESKTOP`, `$TEMP` and `$DEV`-root docs. Use the § Reader brief. Done when: every doc in a batch has a digest whose `lines_read` matches. On a mismatch, rerun that batch once with the doc on its own.
   2. Find each handoff's source chat: `search_session_transcripts` on the handoff's filename. Add the session id to the digest, or `none found`.
   3. Map each loose handoff to a repo from its claims (paths, branches, repo names). Unmapped handoffs go into the phase 3.6 question. Done when: every loose handoff has a repo or is in that question.
   4. Spawn one haiku checker per repo with the § Checker brief. It sets each `pending` and `done` claim to confirmed, stale or contradicted from `git log`, the branches and the files. Done when: every claim has a verdict. A claim the checker cannot settle goes to the reconciler as contradicted, with "unverified" as its evidence.
   5. Spawn one sonnet reconciler per repo that has at least one live claim (§ Reconciler). It writes `$DESKTOP/<repo>-handoff.md` and lists the handoffs it supersedes. Done when: the file exists, every live claim appears in it once, and the § Current state only pattern matches nothing in it.
   6. Ask the user once, for all repos together, to approve deleting the superseded handoffs. Delete the approved ones. Done when: the phase 7 gate prints no `handoff` failure, apart from the ones the user kept.
4. **Doc cleanup.** With no tracker named, run it on local docs alone. First read the tracker's gotchas doc in full.
   1. For each repo in turn, run the read-only audit in `references/doc-audit.md`, steps 1 to 6. It cleans the repo's docs and the linked tracker docs as one pool. Done when: each repo has a findings list and a `doc-audit.tsv` row.
   2. Turn each finding the audit's verify step marked `correct` into one row of keep, merge-into, move-to, retype, rewrite or delete, placed by `references/placement.md`. Done when: every finding has a row or is marked keep.
   3. Show the verdict table and ask the user once with AskUserQuestion. Apply only the approved rows.
   4. Done when: the tracker's invariant gate exits 0, or, with no gate, a fresh listing shows every approved row applied. On a failure, fix the rows it names and rerun once.
5. **Drydock and docs.** Spawn one sonnet executor per primary repo, all in one message, with the § Rewriter brief.
   - It runs `oh-my-claudecode:drydock` with document language `en`, or `--check` when `CLAUDE.md` and `GLOSSARY.md` already exist.
   - It folds every `AGENTS.md` and `GEMINI.md` into the `CLAUDE.md` of the same folder and deletes them, overriding drydock's pointer-file step. Why: one agent-doc name everywhere means one place to edit.
   - It rewrites `CLAUDE.md`, `GLOSSARY.md` and `docs/adr/*` in place under `oh-my-claudecode:agent-doc-discipline` and `oh-my-claudecode:technical-writing`.
   - Done when: in that repo `node $AUDIT <repo>` exits 0, and the Grep tool on the changed docs for the § Current state only pattern prints `0 matches`.
   - After the user approves the diff summaries, commit each repo with `git commit -m "docs(<repo>): re-anchor docs" -- <paths>`, ending the message with the session's attribution trailer. Name only the paths the executor changed. Why: an unrelated uncommitted edit must stay out of this commit.
6. **Branches and worktrees.**
   1. Rerun phase 1. For every extra local branch, remote branch and worktree, list four things: whether it is merged into the default branch, its unpushed commit count, whether any live handoff claim references it, its open PR from `gh pr list --head <branch>`, and the chats that name it from `search_session_transcripts` on the branch name. Why: a branch another chat is still working on looks abandoned from git alone.
   2. Propose one action for each, and include the final push in the same question:
      - delete, if it is merged;
      - merge then delete, if it is unmerged and its work is finished: no live handoff claim says it still needs work;
      - keep, if a live claim or open PR needs it. Unfinished work stays on its branch even though the gate then fails. Why: merging a stub to reach one branch ships broken code to `master`; a kept branch is reported, not hidden.
        Propose renaming the default branch to `master` where it is not, and creating an origin where a repo has none. Ask the user once.
   3. Apply the approved actions.
      - Delete: `git worktree remove <path>`, then `git branch -d <branch>`, then `git push origin --delete <branch>`.
      - Merge then delete: `git switch master && git merge --ff-only <branch>`. If that is not a fast-forward, report the branch and ask the user.
      - Rename: `git branch -m <old> master && git push -u origin master`, then `gh repo edit --default-branch master`, then `git push origin --delete <old>`.
      - Finally: `git pull --rebase`, then `git push`.
   - Use `-D` or a force push only when the user names the branch. Why: unmerged work is gone once deleted.
   - Done when: every branch the user chose to delete is gone, and `master` is 0 ahead and 0 behind origin.
7. **Gate.** Rerun the phase 1 command with `--gate` added, then for each repo rerun the phase 4 pool with `uv run $SKILL/scripts/doc_corpus.py --repo <repo> --tracker-inventory $W/audit/<repo>/tracker-inventory.txt --out $W/audit/<repo>/corpus.json --gate`. Done when: both exit 0. The pool gate fails on any near-duplicate pair, any tracker doc that mirrors a repo file, and any dated name, and history wording in an agent doc or ADR (a reference or skill file may use words such as deprecated for its subject). Why: rerun at any time, it is the check that stops docs multiplying again. On exit 1, each `GATE FAIL` line names the phase to rerun. A failure the user chose to keep goes into the report as kept, with the user's reason.
8. **Plan.** Collect the live claims from the consolidated handoffs and the kept tracker issues into one to-do list per repo. Invoke `oh-my-claudecode:plan` with the planner on sonnet. Use `oh-my-claudecode:ralplan` instead when the plan spans three or more repos or has more than 15 items. Done when: the plan file exists under `.omc/plans/` and the user has approved it. If the user rejects it, revise once with their notes, then ask again.
9. **Autopilot.** Invoke `oh-my-claudecode:autopilot` on the approved plan, with agents set by § Model rules. Done when: its state file exists with `active: true`. If it does not start, report its error and leave the plan path for the user.

## Tuning

The 60000-character `--budget` per haiku batch is a starting value. At the end of each batched run, add a row per batch to `$SKILL/references/tuning.tsv` with four columns: `budget`, `chars`, whether `lines_read` matched, and how many claims came back. That file is the metric for `oh-my-claudecode:autoresearch` on the budget.

## Close

Report phase by phase: what was done, what was skipped, what the user kept and why, the gate's exit code, and the path to the running autopilot plan. End with the one action the user takes next.
