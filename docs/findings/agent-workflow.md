# Agent workflow, rulings and harness lessons

Archived verbatim from Fibery Findings (Dev/Issue Kind Finding) on 2026-12-11, then removed from Fibery. One section per lesson, ordered by Fibery issue number; "Issue N" is the former Fibery public id.

## task_status on a completed child re-dumped its full last output

Issue 422 · Specific · RCO 125 · verified 2026-12-03

tag 199. Recorded: never task_status a child already reported completed.

## Hosted MCP bills per bearer resolved once at app start; an env reference never follows a rotation

Issue 449 · Shared · Skills · verified 2026-12-03

Bearer from env ref (opencode.jsonc Bearer {env:FIRECRAWL_API_KEY}, .claude.json Bearer ${FIRECRAWL_API_KEY}). A long-lived app keeps the key it resolved at start; relaunch under an old shell re-inherits it. Rule: a keyed entry carries no env reference or bearer; it starts through `rotate.py run <vendor> --follow`, which picks the key itself. `state` lists any entry that still carries one.

## `state` checks a fixed list of apps; an unknown harness is skipped

The code lives in `mcp-key-rotation/rotation/core.py`.

Issue 452 · Shared · Skills · verified 2026-12-03

Limitation recorded in Not done.

## No new plugins; add one on-demand health test instead (no cost per tool call)

Issue 457 · Shared · OpenCode · verified 2026-12-03

Every installed skill has SKILL.md, every pin resolves against its own repo, the guard probe passes, harness copies match.

## Rule: done or absent needs proof read from disk, log or API; quote the search

Issue 458 · Shared · OpenCode · verified 2026-12-03

An empty, stub or error reply is not data. Proposed AGENTS.md line from repeated ledger rows.

## Rule: list or search before using a path, tool, field or parameter name; re-read after every external write

Issue 459 · Shared · OpenCode · verified 2026-12-03

Proposed AGENTS.md line from repeated ledger rows.

## Rule: a new ruling is written into the owning skill or guard in the same turn, not only into memory

Issue 460 · Shared · OpenCode · verified 2026-12-03

Proposed AGENTS.md line.

## Rule: before planning in a domain with live work, read its Fibery handoff or map issue

Issue 461 · Shared · OpenCode · verified 2026-12-03

Proposed AGENTS.md line.

## Rule: after an interrupt or restart, check processes, partial outputs and remote objects before resuming

Issue 462 · Shared · OpenCode · verified 2026-12-03

Before ending a turn, list approved but unfinished items. Proposed AGENTS.md line.

## research-rigorously: no new tickets

Issue 464 · Shared · OpenCode · verified 2026-12-03

Proposal item 5.

## /zzz-talk-too-much offers interview-me, which requires one question at a time; name grilling only

Issue 465 · Shared · OpenCode · verified 2026-12-03

Proposal item 6.

## Memory conflicts: 1049 (ES5) against 332 (ES2026); 1028 (region comments) against AGENTS.md (no comments)

Issue 466 · Shared · OpenCode · verified 2026-12-03

Proposal item 6.

## Council seats all run qwen3.8-flash, so agreement is not independent evidence

Issue 467 · Shared · OpenCode · verified 2026-12-03

Use different models or stop using it as a check.

## Skill list trim: denying the 12 firecrawl-* sub-skills removes 3,588 chars (19 percent), keeps firecrawl

Issue 468 · Shared · OpenCode · verified 2026-12-03

Every model step carries permitted skill descriptions.

## oh-my-opencode-slim.jsonc gives oracle a requesting-code-review skill that is not installed

Issue 469 · Shared · OpenCode · verified 2026-12-03

Config drift.

## State verb, scope, exclusions and end state in rulings

Issue 470 · Shared · OpenCode · verified 2026-12-03

"Delete all after ripping then" cost five sole copies (T17); "Ensure ripping always" grew into a library-wide migration (X58); "focus on ripping" was read as E: only.

## Give tool restrictions an end

Issue 471 · Shared · OpenCode · verified 2026-12-03

"Use Zenrows alone" left Exa unused for a whole log.

## Avoid config edits and plugin updates while lanes run: a reload kills in-flight work

Issue 472 · Shared · OpenCode · verified 2026-12-03

Lesson 8.

## Installed skills differ from the repo until you refresh them

Issue 473 · Shared · OpenCode · verified 2026-12-03

Lesson 8.

## Verification discipline: change one thing, rerun probe and health test, revert what does not move its number

Issue 474 · Shared · OpenCode · verified 2026-12-03

AGENTS.md lines have no direct metric: watch for new ledger rows of the same kind and remove lines that change nothing.

## Vivaldi location and its "Chrome" label: saved to memory

Issue 476 · Specific · RCO 125 · verified 2026-12-03

Session retro item 3.

## ~500 lines of "Let me read the file" with no tool call

Issue 477 · Specific · RCO 125 · verified 2026-12-03

Broken by "Finish brso LSO bpo" (L6125).

## Bulk context drop of 192 tags

Issue 486 · Specific · RCO 125 · verified 2026-12-03

Context loss risk.

## Retro given only in chat, not saved until asked

Issue 487 · Specific · RCO 125 · verified 2026-12-03

Saved to the tracker.

## Session preset generation retired (#xhigh): dispatch and follow-up fail

Issue 509 · Shared · OpenCode · verified 2026-12-03

Host retired the preset generation; sessions pinned to it cannot regenerate on follow-up. Rule: confirm variants with the models tool; dispatch fresh children on the plain model id and embed prior findings in the brief; do not rely on sessionID follow-ups for pre-retirement sessions. Merged from X126. Open.

## explorer subagents skimmed: grep, jumps, dropped context

Issue 510 · Shared · OpenCode · verified 2026-12-03

no coverage proof. Rule #904: contiguous read + coverage ledger; reject holes. fixed.

## subagents launched with overlapping ownership; brief merged R7/R8/R9

Issue 511 · Shared · OpenCode · verified 2026-12-03

no pre-dispatch check. Rule: check ownership and routing first. fixed.

## tests changed the host: scheduled task decision-form-8766 registered; ~80 leaked rr-selfcheck temp dirs

Issue 512 · Shared · OpenCode · verified 2026-12-03

no isolation. Rule: isolate; clean in teardown. open.

## created .bak-20261125 and zip backups

Issue 513 · Shared · OpenCode · verified 2026-12-03

backup instinct. Rule: no backup artifacts; recover from git. fixed.

## wrong conclusion from wrong test surface (guard claim via .ps1 wrapper; 403 read as bad URL; 'unused' dir not traced)

Issue 514 · Shared · OpenCode · verified 2026-12-03

untested surface. Rule: test the real surface; trace all readers and writers. recurring.

## garbled question-tool answers decoded into decisions

Issue 515 · Shared · OpenCode · verified 2026-12-03

no confirmation. Rule: mark provisional; re-ask. open.

## runtime estimate ~5 min from a 2-min probe; first full pass took 3:16, other six unseen

Issue 516 · Shared · OpenCode · verified 2026-12-03

extrapolated from a short probe. Rule: estimate from a representative full run. recorded.

## five Dudamel/Jarvi MKVs deleted after 'Delete all after ripping then' (sole copies)

Issue 518 · Shared · OpenCode · verified 2026-12-03

ambiguous wording read as approval to delete outputs. Rule: get an explicit yes naming the files and the consequence (memory #848). recorded.

## Mahler research agent returned web-only results, did not inspect the local documents it was told to read

Issue 519 · Shared · OpenCode · verified 2026-12-03

agent skipped the required evidence. Rule: disclose when a research agent did not read the required local evidence. recorded.

## Claimed no rules lost in skill rewrite; coverage found 39 missing tokens, facts lost ['3.13.18'], six catalog rows gone

Issue 521 · Shared · OpenCode · verified 2026-12-03

completeness asserted from prose review. Rule: diff against a baseline for tokens and facts before claiming; state what the check cannot see. fixed.

## AGENTS.md named ~/skills-lock.json as inventory and mandated mklink /J

Issue 524 · Shared · OpenCode · verified 2026-12-03

npx skills actually maintains \~/.agents/.skill-lock.json and creates junctions itself. Lock line fixed 2026-11-29 in AGENTS.md; junction-creation claim still open.

## fatal: not a git repository: Dev\AI-Config.git; Dev\wt empty (repo and lane vanished, cause unknown)

Issue 539 · Shared · OpenCode · verified 2026-12-03

unexplained deletion between turns. Rule: verify required repos and worktrees exist at lane start; report unexplained deletions as incidents. recorded.<br>Absorbed from Finding 317 (merged 2026-12-11): a lane removed by a merge also makes git -C fail on the assumed path. Rule: Test-Path before git -C; re-derive lanes after restarts. No .codegraph/ directory means the project is not indexed: check for it before calling codegraph; else Read/grep/git. Absorbed ref: X87.

## One recorded conflict blocked the whole T2 independence set

Issue 548 · Shared · OpenCode · verified 2026-12-03

A set-wide block came from a single recorded conflict. Rule: judge each conflict by its reporting chain, not the whole set. Fixed in PR b14eeaa7.

## mech.script-header no longer fails when declared deps drift from imports

Issue 579 · Shared · OpenCode · verified 2026-12-03

header-strip commit deleted the deps-equals-imports assert, nothing replaced it. Rule: diff review must name the invariant replacing any removed assert inside @check; compare against the rr.py docstring uv pip install line. open.

## monthly spend limit; 5-hour agent cap interrupted lanes

Issue 588 · Shared · OpenCode · verified 2026-12-03

provider quota. Rule: save partial state; check capacity before dispatch. recurring.

## Unknown tool 'opencode.session_status'

Issue 592 · Shared · OpenCode · verified 2026-12-03

API name guessed. Rule: search() first; read exact signature. recurring.

## Tool-call arguments missing required keys: shell command; question questions[].question and options[].description

Issue 594 · Shared · OpenCode · verified 2026-12-03

Option omitted a required field. Rule: validate every option against the schema. Fixed.<br>Required question field omitted (4 entries rejected). Rule: validate every question against the schema. Fixed.<br>read call routed to shell with no command. Rule: use the PowerShell range fallback. Recorded.<br>Absorbed refs: X57, X75.

## Ran unapproved scripted multi-file batch vs 5-min-per-input agent-tool API, reading secret from OpenCode DB

Issue 598 · Shared · OpenCode · verified 2026-12-03

read the doc as permission. Rule: follow the documented flow; do not pull credentials from the harness DB. recorded.

## Purge Dead Branches subagent chat transcripts not found under Chats or .claude/projects

Issue 613 · Shared · OpenCode · verified 2026-12-03

chat artifacts not retained locally. Rule: record the absolute session file path in Fibery before filing a chat-audit task. recorded.
