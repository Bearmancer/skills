# Forks: prove

## Judge the result, once it is finished

`arena` and `interrogate` aren't rivals: `arena` works before the result exists and asks "which one?", `interrogate` attacks a finished one and asks "does it hold?". After an `arena`, attack only the winner.

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| `omc-review`, by an agent that didn't write it | Reads the diff for faults; a large one twice, against the standards and against the intent | Every diff | Catches most of what the author missed. One or two passes |
| `omc-review` + the `oh-my-claudecode:security-reviewer` agent, side by side | Adds a hunt for secrets, unsafe input, missing permission checks and bad dependencies | It handles outside input, secrets or dependencies, at ordinary stakes | A specialist for the price of one pass. It doesn't judge the logic |
| `omc-review` → `interrogate`, told "Claude agents in this session, no `omc team`" | Three reviewers try to break it; each finding needs a run that shows the fault. It fixes nothing | Auth, money, a migration, a contract that others read, or people dispute it. A design needs no review first | Failures that were run, not opinions. Three long passes that share one vendor's blind spots |
| `omc-review` → `ask codex --agent-prompt code-reviewer "<question>"` ⛔, or `ask gemini` | One other vendor answers one question, read-only. The remaining vendors refuse the role unless they may write | One doubt is left: the review is split, or the user wants another view | Other blind spots for one prompt. That vendor's CLI, and it sees the code |
| `omc-review` → `interrogate` ⛔ with mixed seats; `models` ⛔ sets who sits where | The three attackers come from three vendors | The same stakes, and three Claude agents agreeing wouldn't settle it | The widest net. Several CLIs or accounts, and `omc team`, which needs `tmux` ([on Windows](engine.md#on-windows)) |

## Another vendor, or Claude only?

A second vendor is an addition to a path, not a path of its own. Take one of these for one doubt; its answer is evidence to check, not a vote. All but the first need that vendor's CLI, installed and signed in, and send it the work.

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| A fresh Claude agent | Reads work that it didn't write | The default | Catches most faults at no extra account. It shares the author's blind spots |
| `ask codex --agent-prompt <role> "<question>"` ⛔, or `ask gemini` | One prompt in a role such as critic, read-only. The remaining vendors refuse the role unless they may write | One sharp question, on anything: a design, a cause, a diff | The cheapest second vendor, without `tmux`. One answer, no follow-up |
| `ralplan --critic codex` ⛔, `ralplan --architect codex` ⛔ | Codex takes that chair in each round | The doubt is about a plan that gets a panel anyway | The doubt is answered inside the loop. Without the CLI it falls back to Claude, so check who answered |
| `ralph --critic=codex` ⛔ | Codex signs off the run | Nobody will look before the run ends | An outside judge that also asks for a simpler way. A prompt per sign-off |
| `interrogate` ⛔ or `arena` ⛔ with mixed seats | Several vendors at once | That fork already chose three attackers, or several candidates | See those rows |

## Find a cause

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| `execute` with `tdd` ⛔ | A failing test, then the fix | The cause is proven already | No search. Useless if the cause is a guess |
| `debug --playbook bug-fix` | Reproduces, weighs the causes, fixes, proves | The default | One agent. It can fall in love with its first idea |
| `debug --playbook bug-fix` with `trace` in place of its second step | Three agents each argue one cause, then a rebuttal | The first look leaves rival causes, or two fixes failed | Causes compete on evidence. Three contexts, and Claude Code's team mode |
| `debug --playbook perf-issue` | Measures, repairs, measures again | The result is right, but slow | Every repair has a number behind it. No use for a wrong result |
| `trace --playbook trace-forensics` → the bug or slow recipe | Queries the capture you were given, down to file and line | Somebody handed over a profile, trace or heap dump | No rerun needed. Without a second capture it stays a hypothesis, and without symbols it has no line |
| `debug --playbook runtime-forensics` → the same | Takes a profile, heap snapshot or browser trace of the live process | It spins, leaks or glitches right now, and no capture exists | The real process, not a theory. It needs a profiler that is there already, and attaching may need consent |
| `statechart` ⛔ → the recipe | Checks every order of the states | It happens "sometimes", and depends on what comes first | Finds orders that nobody reproduces. A model to write, and an install the first time |

## Prove that it works

When several facts hold, take the lowest such row: a drive through the app beats a green suite when users touch the change.

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: run the tests that cover it | Existing checks, output shown | One small edit, and a test already fails without it | Seconds. It proves only what that test asserts |
| `verify` | Runs tests, build and direct commands, and logs each scenario with its output and commit | The default | Missing output counts as unproven, not passed. It needs a commit and a full run at the end; without a way to drive the app it ends inconclusive |
| `verify` + the `oh-my-claudecode:verifier` agent | The same, and a second agent reruns the checks and marks each criterion verified, partial or missing | Nobody else will check it, and a wrong "done" would cost | A judge without the author's assumptions, who can't edit. One more context |
| `create-verification-skill` → `verify` | Writes the repo its own verify skill: launch, drive, evidence, clean-up, then proves it on one feature | Users touch the change, and no written steps drive the app | Every later session can drive it. A long leg; it refuses a base that doesn't start and installs nothing |
| `maintain-verification-skill` → `verify` | Runs the old steps, checks them against the source, corrects them | The repo has such a skill, but a journey moved or its steps fail | Tells stale steps from a broken app. It drives every mapped feature live, and reports product bugs without fixing them |

## Prove a promise that tests rarely reach

For one promise about every order or every input: no double charge, no lost write, no deadlock.

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: generated inputs or a stress loop in the repo's own test suite | Runs the real code on many random cases | A failure would be annoying, not harmful | Cheap, and it runs with the other tests. Luck decides; a green run is no proof |
| `statechart` ⛔ | Checks a small TLA+ model in every order and draws the states | The rule is about order, and the design is open or one answer is enough | Finds the bad path before code exists. It judges the model, not the code; the first run installs a checker and Java |
| `create-formal-verification-skill` | Ties one promise to the code and proves that the check catches a deliberate break | The code exists, breaking the promise harms users, and the check must be repeatable | A check that others can rerun. It installs nothing and stops without its prover: for TLA+ absolute paths in `TLA2TOOLS` and `JAVA`, for Lean `LEAN_SYSROOT`, even after `statechart` installed its own. A language that has none gets generated tests |
| `maintain-formal-verification-skill` | Reruns the old check, diffs the covered code since the last sync, updates the mapping | Such a check exists, and code under it changed | A green run of a stale model proves nothing. The same prover and variables; it never edits product code |

## What could it break beyond the diff?

`co-change` asks what you forgot to edit, `blast-radius` what will fail although you edited everything. A change may need both.

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: search for the name, run the type check and the whole suite | Finds direct callers | Every user of it is in this repo and calls it by name | Minutes. Blind to stored data, other languages, dependencies and timing |
| `co-change` ⌨; the stand-in is to read `.omc/co-change.json` | Compares the diff with the repo's table of files that change together | The repo has that table | Exact and quick. It knows only the written rules, and skips uncommitted edits to tracked files |
| `blast-radius` | Names the facts that make the change safe, then tries to break each by running the real code | A contract, file format, stored data, dependency or timing changed | Follows bytes and libraries, not only names, and lists what stays unproven. A longer pass that fixes nothing |
| `trace` | Rival causes compete on evidence | Something broke already, and it isn't clear that this change did it | See [Find a cause](#find-a-cause) |

## Judge a screen

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: a screenshot, shown to the user ⛔ | The user looks | It looks finished, no reference exists, and only taste is left | The only judge of taste. Their time, once per round |
| The `oh-my-claudecode:designer` agent | Reworks type, colour, spacing and motion in the code | It looks generic, and it may be changed now without asking | Better at once, without an audit. It judges by its own taste, and it edits |
| `visual-verdict` | Scores a screenshot against a reference; under 90 it lists the next edits | A reference picture exists, and close is good enough | A list of edits per round. A model's judgement, so small shifts slip through |
| `visual-verdict --playbook visual-parity` | Compares images pixel by pixel, one component at a time | The code changes and the look must not | Any differing pixel fails. The baseline comes before the first edit, and it needs an image-diff tool that is there already |
| `design-audit` ⌨ | Scores ten design principles with evidence; a script says new, refine or redesign | A working screen, and the question is what is wrong or whether to start over | The script gives the verdict, not a mood. Four agents; it changes nothing and ends in a prompt for `omc-plan` |

## Trust a number

To change the number and not only to trust it: [Move a number](forks-build.md#move-a-number).

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: say that it wasn't measured | No number, no claim | Nothing depends on it | Free and honest. A guess with digits is worse |
| `benchmark-checklist`, told "a ballpark" | One run, with errors and outputs checked | The user asked for a rough figure, and no choice hangs on it | Quick. No spread; it refuses this for choosing between options |
| `benchmark-checklist` | Fixes claim and threshold first, then five or more runs per side in turn, and finds the limiter | The default: a number gets quoted, compared or acted on | Catches skipped work and noise. A quiet machine and time; "inconclusive" is a possible answer |
| `arena --playbook eval` ⛔ | Paired runs of two prompts or skills, blinded | The number scores an agent, not a program | Separates the effect from chance. Model runs for each cell, paid if external |

## Check scripts and workflows before the commit

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No skill: the linter for it, such as `actionlint .github/workflows/x.yml` | Finds syntax and expression errors | A version bump, a rename, one line | Seconds, if it is installed. Blind to permissions and to loops without an end |
| `omc-review` | Reads the diff for faults | The default for a script without secrets or outside input | It fits any code. It has no list for workflows |
| `omc-review` + the `oh-my-claudecode:security-reviewer` agent | Adds secrets, unsafe input and permissions | The workflow holds a secret or reads issues, comments or forks, and the user is away | Starts without the user. No checklist for spam, end states or pinned actions |
| `actions-audit` ⌨; `--report-only` changes nothing | Checks the staged diff against a list, fixes it there, approves or rejects | That, or a bot that acts on issues and PRs, and the user can start it | Made for this. It edits, so run it before the last review; it rejects two changes in one diff |
| A push to a branch ⛔, then watch its run | The real runner | Only the runner can show it: a matrix, a token, a cache | Real evidence. Minutes per try, visible to others |

## Clean the diff, or leave it?

| How | What it does | When | Why, and the price |
| --- | --- | --- | --- |
| No cleaner | The review alone reads it | A small diff, or behaviour too unclear to pin with a test | Nothing moves after the proof. Noise stays until the review names it |
| `minimal-code-discipline` while it is written | Looks for something to reuse or leave out before each addition | Code isn't written yet | The cheapest clean-up is none. No help for a diff that exists |
| `ai-slop-cleaner <files>` | Removes dead code, then duplicates, then bad names, with tests after each pass | The default after a larger build: wrappers, copies, leftovers | Deletes instead of adding, and lists swallowed errors. It edits, so it goes before review and `verify` |
| `ai-slop-cleaner <files> --review` | The same eye, read-only | Somebody else did the clean-up, or files must not change | A verdict on over-cleaning too. The fixes need another pass |
| `ai-slop-cleaner <files> --comments` | Audits comments alone | The code is fine, its comments aren't | Keeps legal, API and why comments. It never touches code |
| The `oh-my-claudecode:code-simplifier` agent | Rewrites recent code for clarity | Nothing to delete, but hard to read | Clarity over fewer lines. Its house style is TypeScript, and no test comes first |
| `ai-slop-cleaner <files> --agent-docs` | Audits each claim in files such as `AGENTS.md` | The bloat is in files that agents read | A rule leaves only after a check that enforces it passed, and failed on a real violation. Slow; judgement calls need a comparison that the user allows |
