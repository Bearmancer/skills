# Forks: build

## Build: one after another, side by side, or a team?

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| `execute`, unit by unit | One agent builds a unit, checks it, takes the next | Units share files, or each one teaches the next. Also when unsure | Every step is checked before the next one leans on it. Time |
| `execute` with several `oh-my-claudecode:executor` agents in one message; each brief names its own files and says `verification: parent`, and you run the full tests once | Builds independent units at the same time in one checkout | A handful of units, no file in common, none waiting on another | Speed without a lead. One context per unit; a fault between units shows only at the end |
| `team N:executor "<task>"` ⛔, needs `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` | A lead hands out a task list with dependencies, then verifies and has it fixed | Many units, some waiting on others, or dozens of the same kind | Somebody tracks who waits for whom, and fix rounds are built in. A context per worker and the lead |
| `omc teleport <name>` per part, or `project-session-manager`, which opens a session too | Gives each part its own worktree | Parts that become separate PRs, or a checkout that is in use | Nothing shared, not even a build folder. The user follows several sessions; `project-session-manager` needs `tmux` to open them, `omc teleport` doesn't |

## Keep going: who owns the loop?

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No driver | You walk the route | The user is here, or has to check between steps | Triggers can go between any two steps. Attention |
| `/goal <condition>` ⌨; `goal-draft` ⌨ writes the condition | Claude Code itself keeps the session going until the condition holds | One session, and one condition that a command's output can show | No agents, no files. Its judge runs nothing and reads only the conversation, so there is no review |
| `ralph` ⛔; `--critic=critic` for a harsher reviewer | Splits the task into stories and repeats until each is proven | One scoped task that must end proven, with nobody watching | A reviewer has to agree with the criteria. Rounds, until it does |
| `omc ralph afk "<task>" --verify "<command>"` ⛔ | Starts `ralph` in a separate session without a window; it may edit files, read git and run only the commands you list | The same, nobody can answer a permission prompt, and an uncommitted result to review in the morning is enough | A short allow list instead of open permissions. It returns at once and can't commit, clean up or load another OMC skill, so no playbook and no trail: review, commit and `verify` wait until it has ended. It writes `.claude/skills/ralph` into the repo |
| `team ralph "<task>"` ⛔ | The same loop around a team | That, and the work splits as the `team` row above says | Both prices |
| `autopilot` ⛔ | Writes spec and plan too, builds, tests, reviews | There is only an idea, or an approved `ralplan` plan to build whole | Idea to code with hardly a question. The most agents, and its guesses to read afterwards |
| `ultragoal` ⛔ | Keeps an ordered list of goals and their evidence on disk | Several goals in order, over several sessions | Survives a new session. The user types the `/goal` line that it prints; until then other tools are blocked |

A loop around one number is the fork [Move a number](#move-a-number). What each driver contains and trips over: [folds.md](folds.md).

## Too large for one PR

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| `omc-plan --playbook multi-phase-plan` ⛔ | Cuts the work into PRs with their order and checks | Reviewable PRs are all that is needed | One approval, no tracker. You walk each PR |
| `launch` ⌨ | Spec and tickets in the tracker, `team` builds, user signs | The user wants tickets and sign-offs | A record of each decision. Five sign-offs, and a clean `drydock` |

Goals that go one after another over several sessions are the `ultragoal` row above. How the PRs land, one by one or as a stack: [forks-land.md](forks-land.md#how-should-the-prs-land).

## Move a number

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| `debug --playbook perf-issue` | Measures, repairs one cause, measures again | One thing is slow | It stops at the first repair that is enough |
| `hillclimb --playbook hillclimb`, ⛔ if the target or the number of attempts is open | One idea per round; keeps a win as a commit, reverts a loss | A target that takes several rounds | Each gain has its own commit and measurement. One idea at a time |
| `autoresearch` | One change per iteration, judged by a script; goes on until the deadline | Time is the limit, and mission and `evaluator.json` already stand in `.omc/autoresearch/` | No interview, and cron can rerun it. One mission at a time |
| `deep-interview --autoresearch` ⛔ | Sets up a mission and a script that judges, then loops | The same loop, and that script doesn't exist yet | Runs unattended up to its deadline. The user has to agree on the script first |
| `self-improve` ⛔ | Several plans per round compete on a benchmark | A long search, and one idea at a time is too slow | Ideas compete. The most agents, and settle `auto_push` first |

## Improve the shape of code

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| `ai-slop-cleaner` | Deletes and merges within the shape that is there | It is bloated, and the shape can stay | Small steps under tests. It won't redesign |
| `execute --playbook refactoring` | Pins the behaviour, then moves to the new shape | You can name the new shape | Proof that nothing changed. The pin has to be written first |
| `architecture-survey` ⌨ | Ranks the places where change is hard | Nobody can name the new shape | A target, with evidence. It changes nothing itself |
| `pathfinder` ⌨ | Charts every feature and what they do twice | The same concern stands in several places | A plan prompt per merged system. A fleet of readers, and an approval |

## Which rules hold while writing code?

These load beside the leg that writes, and have no result of their own. TypeScript takes its own row and the default. For prose: [Write for people or for agents](forks-words.md#write-for-people-or-for-agents).

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: the repo's own standards, linter and types | They judge the text on every run | An edit or two with an obvious check | Free, and it holds without anybody remembering. It doesn't see a helper written twice |
| `minimal-code-discipline` | Asks whether the code must exist, then looks for a helper, the standard library, an installed dependency | Any new code. The default | Bloat never gets written, so `ai-slop-cleaner` finds less. Not for a build that the user wants broad |
| `typescript-best-practices` | Schemas at the boundary, derived types, unions that must be exhausted | The code is TypeScript | Wrong states stop compiling. One more reference to read; too much for one obvious function |
| `principles` | Lists engineering principles and which agent holds which | A brief for other agents, or a second fix that failed | The worker gets its rules along with the task. Long: pass on only that agent's rows |
| `correct` | Turns a repeated mistake into a type, a lint rule or a test | The same slip came back although the rule was written down | Nobody has to remember it any more. A change of its own, proved on a past mistake |

## A test first, or after?

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No new test: run what exists | The suite that is there, or the command itself | Wording, config, or behaviour that a test already covers | Nothing to maintain. A gap in the suite stays open |
| `execute` | Builds a unit, checks it, takes the next | The behaviour is only clear once it runs. The default | No agreement needed. A test written afterwards tends to repeat what the code does |
| `tdd` ⛔ | One failing test, the smallest code that passes it, again | The behaviour can be stated beforehand, at a boundary that exists | Proof that the test can fail. The user agrees to each boundary first; where none fits, it stops |
| `debug --playbook bug-fix` | Reproduces the fault, then fixes it, with `tdd` where a cheap test exists | Something that worked is broken | The failure itself becomes the test. Slower than patching the line you suspect |
| `execute --playbook refactoring` | Pins what the code does today, then moves it | Only the shape changes | The pin shows that nothing else moved. It pins the bugs too |
| `oh-my-claudecode:test-engineer` agent, after the build | Finds untested risks and writes tests for them; hardens flaky ones | The code exists, and its tests are missing or unreliable | A plan for the whole area. One agent; it leaves faulty code to you |

## No skill fits, or the steps must be fixed

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| `execute` | Plans, builds and checks in this session | It happens once, and one session can finish it. The default | No setup. Nothing is left for the next time |
| No skill: a script, or a CI workflow | Runs the same commands every time | Every step is a command, and starting over is cheap | Runs without an agent. It knows no approval and no resume unless you write them |
| `graph` on a JSON file; with an approval step in it the user types `! omc graph run <file>` | Runs commands and agents in order of dependency, and journals each step | Fixed steps that must survive a crash, or wait for a yes in the middle | Steps in the journal don't rerun, but one that was cut off can run twice: a deploy or publish step must bear that. Its agents only read, and nothing gets replanned |
| `skillify` | Drafts a skill from what this session did | It just worked here, and will come back | The proof is already there. One session's view; when in doubt it writes none |
| `skill --playbook authoring-a-skill` | Writes or edits a skill, then checks its links and behaviour | You know the steps, and want to call them by name | A skill that was reviewed. Nothing has run it on a real case unless you do |
| `figure-it-out` | Designs a playbook with a check and a failure branch per step, and runs it once on the real task | Nobody has the steps yet, and it recurs or the stakes are high | A playbook that stays. The most work before a result, and an OMC update can break its anchors |

## Who sees what a long run decided?

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No file: commit messages and the last reply | Says the reason where the change is | The user is here, or the run is short | Stays in git for good. Rejected paths are lost |
| `notepad_write_working`, a tool of OMC | Keeps a note in `.omc/notepad.md` | This session must still know it after its context is compacted | One call. For the agent, not for an audit |
| `show-me-your-work` | Adds a row per decision: what was chosen, what lost and why, the evidence | Nobody watches, and somebody will check afterwards | Rows are never rewritten, and a later session can go on from them. Stays out of git; quote the rows that matter in the PR |
| `ultragoal` ⛔ | Logs start, checkpoint, blocker and failure of each goal by itself | That driver runs anyway | No separate habit. It records progress, not the paths you dropped |
| `handoff` ⌨ | Writes `HANDOFF.md`: goal, state, decisions, next step | Another session takes over now | One page to start from. A snapshot, written at the end |

## What may the session not do?

These add up. Take every row whose fact holds.

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| Claude Code's plan mode ⌨ | Reads and plans, edits nothing until the user agrees | Nothing should change yet | Built in. No use once work has to be done |
| Deny rules in Claude Code's own permissions | Refuse the tools and commands you list | You can name what must never run | Need no OMC and last beyond the session. They know only the patterns you wrote |
| `omc lookout scan --brief "<task>"` | Reads the brief and the worktree for dangers | Before any unattended start | Finds a dirty tree or a forced step while you can still fix it. It only reports |
| `OMC_GIT_GUARDRAILS=1` | A hook refuses every push, hard reset, forced clean and branch deletion | You keep the pushes. Already on during `ralph`, `autopilot`, `team`, `ultragoal` | Nobody has to answer. It covers git only, and an agent that may push can't |
| `git worktree add`, and the run works in there | Keeps your checkout out of its reach | You go on working here meanwhile | A bad run is one folder to drop. Its own dependencies, and paths outside stay reachable |
| `guard <dir>` ⌨, needs `OMC_SESSION_GUARD=1` before the session starts | Refuses edits outside one folder; asks before a destructive command | One folder is the whole job, and the user can answer | Also catches `rm -rf` and SQL drops. Alone overnight it waits at the question; Bash can still write elsewhere |

## A place for work beside this checkout

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No worktree: a branch here | Switches this checkout | Nothing else runs here, and the tree is clean | Dependencies are already installed. One thing at a time |
| `git worktree add ../<name> -b <branch>` | A second folder on its own branch | You choose the path, or have no `omc` command | Plain git. You fetch, name and remove it yourself |
| `omc teleport '#123'`, quotes included, or a name | Makes the worktree for an issue, PR or feature | It starts from a number, and you open the session yourself | Finds the ref for you. It starts nothing, branches from main unless told, and you remove it yourself with `omc teleport remove <path>` |
| `project-session-manager fix #123`, or review or feature in place of fix | Worktree, `tmux` session and a Claude started with the issue in its prompt | Several sessions at once, other repos, or Jira tickets | Lists, attaches, and removes merged reviews and closed fixes. Needs the gh command; without `tmux` only the worktree is made |

## A queue of PRs

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| `execute`, then the next | One PR at a time in this session | The user is here and reviews each | Each review teaches the next PR. As slow as the reviewer |
| `project-session-manager` per PR | A session per PR, steered by the user | A few unrelated PRs, each needing answers | Side by side without a controller. The user follows them all |
| `autopilot --playbook autopilot-full` ⛔ | One owner per PR, each off the main branch, with separate review and live check | Overnight, and no PR needs another | It stops at ready to merge. Grants for the mode and for pushes up front, and still a hook refuses every push while `autopilot` runs, unless the user starts the session with `OMC_GIT_GUARDRAILS=0` |
| `stacked-delivery --playbook autopilot-stack` ⛔ | The same rules, each PR on top of its parent | Overnight, and each PR needs the one below | Dependent work goes on before the first merge. The same hook refuses its pushes. A change below voids the checks above, and restacking waits for the user |

## A page that triggers a bot

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No page: the provider's own run button | Starts the routine where it lives | Only people with an account there start it | Nothing to build or guard |
| No page: a workflow with `workflow_dispatch` | GitHub's button sends the call, the key in the repo's secrets | The callers may already write to the repo | Access and a log for free. Slow to start, and only on GitHub |
| `bot-webhook-ui` ⌨ ⛔ | Builds a local page with one button that sends one confirmed action through its own server | Callers without either login, and one fixed action | The key stays on the server, and a timeout is reported as unknown. Provider, routine and callers must be named first; loopback only |
| `execute --playbook feature` | Builds it into an app with its own login | Several actions, or users that you must tell apart | Real accounts and history. A feature, with everything that takes |

## A video

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: ffmpeg | Cuts, joins, converts | The footage exists | Seconds. It makes no pictures |
| `ketchup-video` | A short silent film of slides with subtitles | It should show the user what this session did | From the work's own diffs and screenshots. That one subject only |
| `execute` | One session writes and renders it as code | One continuous piece that needs no specialists. The default | One hand, one look. The renderer has to be there |
| `video-pipeline` ⌨ ⛔ | A brief, then a team per phase: script, clips, edit | Script, pictures, sound and cut each need their own worker | Clips render side by side. An approval, four to seven workers, `tmux`, your own tools and keys; its body says that the phases were never run end to end |
