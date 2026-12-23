# Forks: landing, release and upkeep

From a finished diff to what users have, and the care of a repo, its backlog and its docs. Merging is the user's in every row. How to read the marks and pick between ties: [forks.md](forks.md).

## Open the PR

| How                            | What it does                                                                     | When                                                           | Why, and the price                                                                                        |
| ------------------------------ | -------------------------------------------------------------------------------- | -------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| No skill: `gh pr create` ⛔     | Opens it with the text that you type                                             | One sentence tells a reviewer everything                       | Seconds. Nobody cleans the diff or reads the PR back                                                      |
| `pr`                           | Writes the body only: a small visual, before and after, how to undo it           | The user opens it, or it is open and its text is stale         | A body from evidence that exists. Opens nothing; without a `verify` before it, the evidence part is empty |
| `pr --playbook opening-a-pr` ⛔ | Cleans the diff, writes the body, opens the PR, reads it back                    | The default                                                    | Right branch and base, confirmed. It creates nothing until you know whether ready or draft is meant       |
| `launch` ⌨                     | Opens a draft PR while its team builds, and marks it ready once the user accepts | Nothing is built yet, and the user wants tickets and sign-offs | One PR tied to spec and tickets. Useless for a diff that already exists                                   |

## How should the PRs land?

What decides is whether a part needs the code of another part.

| How                                                        | What it does                                                            | When                                                                                | Why, and the price                                                                                     |
| ---------------------------------------------------------- | ----------------------------------------------------------------------- | ----------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| One PR: `pr --playbook opening-a-pr` ⛔                     | Everything lands or is reverted together                                | One reviewer can hold the diff in one sitting. Also when unsure                     | One review, one check run. A stuck part holds up the rest                                              |
| Several PRs, each cut from trunk: the same recipe ⛔ per PR | They land in any order                                                  | Too much for one sitting, and no part needs another's code                          | None waits for another. Each needs its own review and `verify`                                         |
| `stacked-delivery` ⛔                                       | Each PR targets the one below, with a proof for its exact base and head | Too much for one sitting, later parts need earlier ones, and the user chose a stack | Review starts before the base is merged. A change below voids the proofs above; restacking needs a yes |

## Is it ready to merge?

| How                                    | What it does                                                      | When                                                  | Why, and the price                                                                      |
| -------------------------------------- | ----------------------------------------------------------------- | ----------------------------------------------------- | --------------------------------------------------------------------------------------- |
| No skill: `gh pr checks <number>`      | Prints the state of the checks                                    | Only the checks are in question                       | One command. Blind to conflicts, open threads and missing approvals                     |
| `babysit --playbook babysit`           | Reads conflicts, threads, checks and approvals once, for one head | One PR, and somebody has already seen the change work | Every gate in one look, nothing edited. Green gates don't prove that the change works   |
| `verify` on the PR's head              | Runs the change and records what happened                         | One PR, and nobody has run this head                  | Proof instead of green lights. It says nothing about threads or approvals               |
| `stacked-delivery --playbook shipping` | A verifier who didn't write it checks each PR, from the lowest up | A stack or a queue of PRs                             | Tells how far up it is safe to merge. A live run per PR, and new ones when a base moves |

## A PR is red, commented or in conflict

| How                                    | What it does                                                                 | When                                                         | Why, and the price                                                                            |
| -------------------------------------- | ---------------------------------------------------------------------------- | ------------------------------------------------------------ | --------------------------------------------------------------------------------------------- |
| No skill: `gh run rerun <id> --failed` | Runs the failed jobs again                                                   | The log names a dead runner or an outage                     | No edit. If it turns green with neither in the log, that is a flaky test: `fix-ci`            |
| `get-pr-comments`                      | Sorts each open thread into fix, dismiss or ask                              | The user wants to see or decide what to answer first         | No thread is missed, and bots get a sceptical read. It edits nothing                          |
| `fix-ci`                               | Reads the logs, tells a real fault from a flaky one, repairs and pushes ⛔    | Checks are red, and nothing else is wrong                    | Never weakens a test to get green. It doesn't look at threads or conflicts                    |
| `fix-merge-conflicts` | Merges the base in, reads why each side changed, keeps both where they fit, runs the checks | A conflict and nothing else, or a branch without a PR | Where both can't stand, the base wins, and it says so. Only on a branch that is yours; say "merge, no rebase", or a repo that rebases gets a force-push |
| `babysit` | Reads every gate, then calls those three one at a time, conflicts first, and pushes the repairs ⛔ | The default: several of these, or you don't know what blocks | Ends at ready to merge. One look per call, no watching, and it needs the GitHub CLI signed in |

## Publish a version

| How                                            | What it does                                                                                             | When                                                                         | Why, and the price                                                                          |
| ---------------------------------------------- | -------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| No skill: the repo's own command or workflow ⛔ | Bumps, tags and publishes as the team set it up                                                          | The docs or CI name one step, and it writes the notes too                    | What the team trusts. Nobody asks whether the tests are green                               |
| `release` ⛔                                    | Reads versions, trigger, tests and registry from the repo, then takes you through a checklist to the tag | The default, and always for a first release                                  | Finds every file that holds the version, and drafts notes. It leaves `.omc/RELEASE_RULE.md` |
| `release --refresh` ⛔                          | The same, with the saved rules built anew                                                                | Version files, registry or release script changed since the rules were saved | By itself it only notices changed CI files. One more analysis                               |

## Watch what was published

| How                                      | What it does                                             | When                                                 | Why, and the price                                                                                                               |
| ---------------------------------------- | -------------------------------------------------------- | ---------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| The last step of `release`               | Looks at CI, registry and GitHub Release once            | Few people install it, and the next version is cheap | It is already paid for. Blind to a fault that shows up an hour later                                                             |
| `release-watch start --repo … --tag …` ⌨ | Sweeps CI, npm, new issues and your own probes for a day | Strangers install it from a tag on GitHub            | Never calls a missed check clean. Sweeps stop with the session, though a later one can resume; the only registry it knows is npm |
| `/loop` ⌨ with your own smoke command    | Repeats one check                                        | There is no GitHub tag: a hosted service             | Fits anything with a command. No history, no count of missed checks, and it ends with the session                                |

## Put a build live, or take it back

| How                                                  | What it does                                                                               | When                                                        | Why, and the price                                                                                                                         |
| ---------------------------------------------------- | ------------------------------------------------------------------------------------------ | ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| No skill: the project's deploy command or workflow ⛔ | Replaces the running version                                                               | The project has one, but not with two colours               | Nothing to set up. Whether there is a gap or a quick way back is up to the platform                                                        |
| `blue-green-deploy` ⌨                                | Checks git and migrations, prints the swap for the operator, then reads the health address | The project's own script keeps two colours                  | Catches a migration that the old version can't live with. Deny rules first; the agent never runs the swap, and without a script it refuses |
| `blue-green-deploy --rollback` ⌨                     | Prints the command that brings the old colour back                                         | The new colour is bad, and its migrations only added things | The quickest way back. Rows that the new build wrote stay                                                                                  |
| `git revert` in a PR ⛔, then deploy                  | Takes the change out of the code                                                           | It is live, bad, and there is no old colour                 | Works everywhere. As slow as a deploy, and it doesn't undo a migration                                                                     |

## Bring the docs back in line

| How                                | What it does                                                           | When                                                                 | Why, and the price                                                                                                                               |
| ---------------------------------- | ---------------------------------------------------------------------- | -------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `execute` with `technical-writing` | Rewrites the passages that you name                                    | You know which passages are wrong                                    | The only row that fixes meaning, such as a changed flag or behaviour. It misses the page nobody thought of                                       |
| `doc-sync` ⌨                       | Scans the Markdown for paths and versions that the diff made stale     | A file was moved or a version bumped, and the mentions are scattered | Finds what you forgot. It leaves narrative to the user, reads top folders only, and on the main branch compares one commit unless given `--base` |
| `ai-slop-cleaner --agent-docs`     | Checks each claim in files such as `CLAUDE.md`                         | What is stale instructs agents                                       | Drops rules that a check already enforces. Not for pages that people read                                                                        |
| `reflect`                          | Three readers mine the session for lessons and propose edits to skills | The docs are right, and the agent still went wrong                   | Fixes the instruction instead of the page. Three agents; noise after a routine session, and edits wait for the user                              |

## A backlog of issues and PRs

| How                                                    | What it does                                                                | When                                                                     | Why, and the price                                                                                  |
| ------------------------------------------------------ | --------------------------------------------------------------------------- | ------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------- |
| No skill: `gh issue list`, then each issue's own route | You read them and take them one by one                                      | Fewer than about fifteen, or no shared cause, and all from your own team | No ceremony. Duplicates get fixed twice                                                             |
| `plan-clusters` ⌨; `--prs` for PRs                     | Reads the whole backlog and groups it by the defect underneath              | Twenty or more, many of them symptoms of the same few faults             | One fix closes many. A long read first; the draft stays local until the user approves each cluster  |
| `plan-clusters triage #N` ⌨                            | Tests one new bug against the plans that exist                              | The backlog is clustered already, and a bug came in                      | Keeps the clusters whole. It only drafts a comment                                                  |
| `harbor` ⌨                                             | Checks every claim and leaves the maintainer one question per open decision | Outsiders sent them, and each needs an answer or a verdict               | Nothing is believed unchecked. It writes labels and comments on GitHub, and must be the only writer |

`plan-clusters` asks what is broken underneath, `harbor` asks what to answer. For a large backlog from outsiders, cluster first.

## How are the repo and your PRs doing?

| How                                    | What it does                                                                 | When                                                 | Why, and the price                                                                                |
| -------------------------------------- | ---------------------------------------------------------------------------- | ---------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| No skill: `gh pr status`               | Lists your PRs and the reviews asked of you                                  | One repo, as it stands now                           | Instant. No history                                                                               |
| `what-did-i-get-done`                  | Groups an author's commits by outcome and names what is unfinished           | You owe somebody an account of the past days         | Evidence per line, churn kept apart. Work without a commit doesn't show                           |
| `pr-program` ⌨ `--id <name> --repos …` | Compares PRs in several repos with the last run and prints only what changed | PRs in more than one repo, looked at again and again | Silence when nothing moved. The first run lists everything, and `.omc/` has to be in `.gitignore` |
| `repo-health` ⌨                        | Adds a row of numbers per day, then tests rival causes of the worst trend    | The question is whether it gets worse, and why       | A cause and who is blocking. No trend before the third row, so start collecting early             |

## Branches that overlap

| How                                                         | What it does                                                           | When                                               | Why, and the price                                                              |
| ----------------------------------------------------------- | ---------------------------------------------------------------------- | -------------------------------------------------- | ------------------------------------------------------------------------------- |
| No skill: `git diff --stat <base>...<branch>` for each      | Shows which files they share                                           | They probably don't touch the same files           | Seconds. Same files don't mean conflict, and different files don't mean peace   |
| `fix-merge-conflicts` | Brings the base into one branch and keeps both intents where they fit | It is settled which branch goes in first | Solves it at once. It doesn't decide the order; where two versions can't both stand, the base wins without asking, so settle that first |
| `standup` ⌨ → `execute`, or `ultragoal` ⛔ for several steps | An agent per branch or PR; they talk until target and order are agreed | Nobody knows what goes first or which version wins | One plan that covers them all. Agents for several rounds, and it merges nothing |

## Old worktrees

| How                                                     | What it does                                                                               | When                                                  | Why, and the price                                                                                      |
| ------------------------------------------------------- | ------------------------------------------------------------------------------------------ | ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| No skill: `git worktree remove <path>` ⛔                | Removes one, and refuses if it holds unsaved work                                          | You know which one, and `omc teleport` didn't make it | The safest. One at a time                                                                               |
| `omc teleport remove <path>` ⛔, the path as `omc teleport list` shows it | The same, for a worktree under its own folder | `omc teleport` made it | Refuses unsaved work too. It knows no other worktrees |
| `project-session-manager cleanup` ⛔ | Closes its sessions and removes their worktrees where the PR is merged or the issue closed | It made them, and there are many | All at once. It asks nothing per item and removes with `--force`, so look at `git status` in each first. Feature sessions stay: end those with its kill command |
| `project-session-manager --playbook worktree-cleanup` ⛔ | Audits size, age, edits, PR and running processes, then asks for the exact list            | Nobody remembers what made them, or the disk is full  | Each one kept has a reason, and nothing goes without a yes. Slow                                        |
