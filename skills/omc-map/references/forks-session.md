# Forks: session, memory and habits

## Lost the thread of this conversation

You are still in the session. Where the conversation itself is gone, take [the next table](#pick-up-work-after-a-crash-or-in-a-new-session).

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: ask "what are we doing, and what do you need from me?" | An answer from the context | The talk is short and nothing ran while you were away | Free. Nothing is checked, so an old status can pass for a current one |
| `session-flow short` ⌨ | Names the goal, the stage and what waits on the user | One look must do | Takes both from the conversation. No pivots, no outcomes |
| `session-flow` ⌨ | Maps the talk in up to eight stages, pivots and dropped paths included, each with evidence | The aim shifted on the way, or the context was compacted | The only one that covers the whole talk. It writes the stages into the task list; `session-flow reset` removes them |
| `ketchup` | Reads what happened since the user's last message, checks PRs, CI and workers now, and lists every open decision with a recommendation | The default after stepping away | Current status, and older decisions aren't dropped. It starts none of the work left |
| `ketchup-video` | The same, with a silent subtitled video of up to ten slides for what happened | The user asks for a video, or pictures show the change better | Easier to take in than prose. A render to make and check; if it fails, only the decisions come |

## Pick up work after a crash or in a new session

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: `claude --continue`, or `--resume` to choose | Claude Code reopens the old conversation | The transcript is on this machine and its context had room left | Everything said is back. It doesn't check what changed since |
| No skill: tell the new session to read `HANDOFF.md` | It starts from goal, state, decisions and next step | The last session ended with `handoff` | One short file. As true as when it was written |
| `recall` | Reads mode state, notepad, ledger, trails and transcript in order of trust, then names the next step | The default: a crash, or nobody wrote a handover | Works from what was saved, and marks what was only said. Nothing saved, little found |
| `recall --playbook session-pickup` | The same, then compares branch and head with the old plan and checks inherited claims again | The work goes on now, and its proof may be stale | You don't build on an old "done". Extra checks; it stops where the next skill takes over |
| `beads` ⌨ | Lists the tasks in progress and their notes with the bd tracker | The repo has `.beads/` | Notes and blockers outlast every session. Only what somebody wrote there |

A loop that was cancelled differs: `autopilot` and `ultragoal` keep what they need to resume, `ralph` doesn't.

## Look up what happened

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: `git log --author=<you> --since=<date>` | Lists commits | One repo, a few commits | Free. No themes, no merged PRs, nothing unfinished |
| `what-did-i-get-done` | Groups commits and merged PRs by outcome, sets lockfiles and renames apart, names unfinished branches | A standup or a week's report | Each theme links its commits, and a revert pair counts as zero. It sees no work without a commit |
| No skill: read the `decision-trail-*.tsv` files under `.omc/` | Shows what was chosen, what lost and why | The question is why a run did it, and the run kept a trail | Reasons that no commit holds. Rows are notes, so check their evidence |
| No skill: `omc session search "<words>"`, with `--since 7d` or `--project all` | Searches the transcripts of earlier sessions | It was said in an earlier session, and no trail or commit holds it | Finds the exact words, only in what is stored on this machine. `--project all` reads other projects: ask first |
| `screenpipe` ⌨ | Searches recorded screen text or audio in a time window, by default the last hour | It was seen or heard outside the session, and Screenpipe was recording then | The only record of other apps. Node.js 20, a running service, and the text goes to the AI provider |

Work that several repos track as one program: `pr-program`.

## Stop, or hand over

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: Esc, or just end | Interrupts the turn | No mode is active and no edit is half done | Free. An active mode sends the session back to work |
| `/goal clear` ⌨ | Ends Claude Code's own goal | No OMC mode is active, only a goal | Immediate. It leaves OMC's modes alone |
| `cancel` | Finds the active mode and ends it for this session | A mode is finished, blocked, or was never meant | Clears the state that stops the session from ending. `ralph` can't resume afterwards |
| `cancel --playbook pause-safely` | Ends at a clean step and writes a resume note into the trail | Work is half done and goes on later | A next session knows where to start. It commits only if the user allowed that, and cancels no mode unless asked |
| `cancel --force` | Skips the waits for teammates | Teammates don't answer, and their work may be cut off | Quick. Same session and same locks; it repairs no stuck state |
| `cancel --all` ⛔ | Ends the modes of every known session, then old shared state | Leftovers of dead sessions block new work | The only way across sessions. It also stops one that is still working |

## The context is full, the work isn't done

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| `/compact <what to keep>` ⌨, after the essentials went into the notepad | Claude Code summarizes the talk and goes on; OMC puts notepad and project memory back | The same work goes on, and its history still matters | No new session. The summary decides what else survives |
| `/clear` ⌨ | Starts empty | The next task has nothing to do with this one | Free and clean. What wasn't in a file is gone |
| `handoff` ⌨ → `/clear` ⌨ | Writes `HANDOFF.md` with goal, state, decisions and next step | The work goes on, and the old talk is only ballast | A clean context that knows the reasons. Loads by itself only with `OMC_HANDOFF=1` in the same process; else tell the session to read it |
| No skill: write goal, state, decisions and next step into `HANDOFF.md` yourself | The same page, by the agent | You need a handover now, and the user can't type | The work can go on. Nothing loads it by itself: the next session has to be told to read it |

## Keep track of the work

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| Claude Code's own task list | Holds steps and what blocks them | The default: one session, more than two steps | Free. `recall` doesn't read it, so put the route in the notepad too |
| `task-list` | Shows and edits that list by number or text; export and import go through `TODO.md` | The user wants to see, change or carry over the list | A list that people can edit in a file. Without `OMC_TASK_LIST=1` there is no export or import |
| `ultragoal` ⛔ | Keeps ordered goals, checkpoints and evidence in a ledger, and drives them | Goals in sequence, and an agent should work through them | Tracks and pushes, with a review at the end. The user types a `/goal` line first |
| `beads` ⌨ | A dependency graph of tasks with claims and notes, in the bd tracker | Work spans sessions or machines, its tasks block each other, and `.beads/` exists | You'd still need it in two weeks. bd installed, and `bd init` run once by a human |
| No skill: `gh issue create` ⛔ | A ticket on the repo's tracker | People outside this checkout must see, discuss or assign it | Everybody finds it. Public in a public repo, and an agent has to look there |

## Keep a fact

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: the notepad tool `notepad_write_working`, or `notepad_write_priority` | A note that survives compaction | It matters for this task only | Instant. Working notes go after a week; the priority part should stay under 500 characters |
| `remember` | Sorts findings, picks one store for each, flags duplicates and conflicts | The default for a fact that outlives the session, or when you don't know where it belongs | Keeps dead ends and one-off errors out. One store per fact; it doesn't enforce any |
| No skill: a line in `CLAUDE.md`, written with `agent-doc-discipline` | Loads in every session | Every session needs it, and it can't be looked up | Always seen, and the team gets it. Each line costs context forever |
| `wiki` | Adds tagged, linked pages in `.omc/wiki/`, with search and a health check | The topic grows: a subsystem, a chain of decisions | Pages that later sessions add to. Keyword search only, git-ignored, and by default sessions write pages there themselves |
| `deepinit` | Writes an `AGENTS.md` for each folder and updates it later | What agents lack is where things are, across a large repo | A map near the code. Many files to keep true; the nested ones load only through OMC's hooks |

## Make a mistake not come back

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| `remember` | Notes the mistake and what is wanted instead | It happened once | Cheap, and a count makes the second time visible. Nothing stops it |
| `correct` | Finds the strongest barrier: structure, types, a check, prose last; shows it catching the real case | The same mistake happened twice, and you can name it | The check fires without anyone reading a rule. Code and CI change; it edits no `CLAUDE.md` unasked |
| `reflect`, ⛔ before it edits | Three reviewers read this transcript and propose changes to skills | One long or bad session, and the lesson isn't clear yet | Finds what you didn't notice, with citations. Three readers; what a script could enforce is only listed |
| `refit` ⌨ | Reads OMC's traces, friction reports and logs, and ranks fixes by who owns them | The trouble is in the setup, over several sessions: slow checks, missing logs, stalls | Finds tooling faults that no transcript names. Nothing without approval, and little to read where OMC recorded nothing |

## Keep a way of working

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: a line in `CLAUDE.md` | One rule that always applies | It fits in a sentence and holds for the whole repo | Never missed. Useless for a procedure |
| No skill: a script or a CI job | Runs the steps | The steps never need judgement | Can't be misread or skipped in CI. Someone maintains it |
| `personal-mode` ⛔ | Drafts a profile of the user's habits from repeated moments in transcripts | It's how the user works, not how the repo works | Backed by evidence and confirmed line by line. Reads this workspace only, unless the user names other projects |
| `skillify` | Turns what this session did into a skill, or updates one that covers it | The workflow just worked here, and took effort to find | Quick, and it refuses what a search would find. A draft that nobody tested |
| `skill add` ⛔ | A wizard asks for name, triggers and scope, then writes a template | The steps are in the user's head, not in this session | A skeleton in the right folder. The content is yours to write |
| `skill --playbook authoring-a-skill` | Names the decision the skill should change, writes, checks links and frontmatter, tries cases | Others will rely on it, or an existing skill changes shape | The only one that tries cases, and only when the skill's structure changes. Slower; review and proof stay separate legs |

## Look after the skills you have

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: open the file and edit it | A plain edit | You know which skill and what is wrong | Free. For a bundled one, an update of OMC overwrites it |
| `skill list`, `skill search <word>`, `skill info <name>` | Reads bundled, personal and project skills in one go | You don't know what exists or where it lies | Shows scope and triggers. It leaves out skills outside OMC's own folders |
| `skill edit <name>` ⛔, `skill remove <name>` ⛔ | Changes one field, or deletes after a yes | The user wants to decide it step by step | Finds the file itself. Bundled skills are read-only |
| `skill sync` ⛔ | Compares personal and project skills, copies the ones you pick | A skill should reach the team, or all your repos | Shows differences before it overwrites. A project copy reaches others only once committed |
