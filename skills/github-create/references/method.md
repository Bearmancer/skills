# Method

## Workspace

Each run, or each repo of a housekeeping run, gets a fresh clone in a run directory `$d` of its own, so every clone, write and delete touches that directory only. A cached clone is stale by definition.

```powershell
workspace open <owner>/<repo>    # prints $d; only the files that can hold a rule
workspace index $d               # every file, the history and the index
workspace tree $d <name>         # for one item: a worktree with its own branch and index
```

`index` comes before any read or search of the code, so that every later trace and subagent brief runs on the index. It prints the SHA that every citation pins to.

**Drafts:** write each issue body, PR body and comment as an `.md` file directly in `$d`, and delete that file once its text is on GitHub. An `.md` file that is still there is an unposted draft.

### Delete the run directory

Commit whatever you mean to keep and discard the rest, except an unposted draft. Then leave the folder and delete it by its explicit path, never by a wildcard:

```powershell
Set-Location $HOME
workspace close $d
```

A folder that holds work not yet on GitHub stays, and `close` prints what that is. It may be the only copy: list the path and what it holds as `BLOCKED`. Emptying it is no reason for a push or a post that its own step would not make. The ledgers move to your profile, at the path it prints.

### Time limits

Every command gets a time limit, so that one that waits for input cannot stall the run: the shell tool's own timeout, 60 seconds unless the command is known to need more. Installs, builds and test suites get a limit well above their usual time. A command stopped by its limit gave no answer: it counts as failed, never as passed. When it was still printing progress, run it again once with a longer limit. A stopped push, post or edit may have gone through all the same: look on GitHub before you run it again.

### Long commands

A command that may run for 60 seconds or more runs detached: start it with `Start-Process pwsh -WindowStyle Hidden -PassThru`, send its output to a log that ends in a `DONE` line, and read the log with `Get-Content`. Its time limit is yours to keep: past it, stop the process and its children with `taskkill /PID <id> /T /F`.

## Delegation

The main loop judges; subagents gather and build. Choose a subagent's model by the tier's role, never by a pinned name.

| Tier      | Work                                                                                                                                                                |
| --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Light     | Thread and prior-art sweeps, contract-file reads, source tracing, the URL audit, running the repo's checks and tests, checking the clean-up, re-opening cited lines |
| Medium    | The PR's fix and regression test, drafted from the confirmed cause                                                                                                  |
| Heavy     | One whole-diff review of a PR before filing: at most once per filing, never for an issue                                                                            |
| Main loop | The triage verdict, ranking hypotheses, the root-cause conclusion, the fix design, drafting, settling a mismatch, any decision to stop                              |

A brief names the one question, the clone path and SHA, the output shape (verbatim quotes as `path:line@SHA`, facts only, no conclusions), a size cap, and "do the work yourself: invoke no skill, spawn no agent". Long findings go to `$d/notes/<name>.md`, and the subagent returns that path with a five-line gist. Send independent briefs in one parallel batch.

Each brief also names a scratch folder for that subagent alone, `$d/scratch/<name>`, made before it starts. Every temporary file and probe goes there, never into the shared temp folder, where subagents side by side overwrite each other's files.

A subagent's report is a hypothesis: re-open every cited line before it enters the draft.

## Read in full, primary sources only

- **The whole thing:** read the whole file, function or thread (every comment, the timeline, linked PRs and commits) before saying what it does. A list view leaves comments out or cuts them short, so open each thread.
- **The source that owns the claim:** upstream code at the indexed SHA, a spec, official docs, or the thread itself. READMEs, docs, changelogs, search snippets, list views and reports tell you where to look and are never evidence. With only a secondary write-up in reach, find the primary or drop the claim.
- **Spot check:** open three random citations from the draft. Each must land on the thing itself.

## Upstream records and the feature bar

Read the decision records that touch the area, and name things in titles and bodies with the upstream's own words (its glossary and ADRs). A change that contradicts a recorded decision says so: "contradicts <record>, but worth reopening because ...".

A feature request clears the bar only with an observed failure: what was run, what happened, what was expected. [Verify it](triage.md#verify-before-judging) before the verdict.

## Codegraph

The index is the map, not the evidence. Start from the symptom, not a guessed filename: `codegraph explore "<symptom> <symbol>"` returns the relevant symbols with their source and call paths. It matches words, not meaning, so use names from the code. `codegraph --help` lists the narrower queries (callers, callees, impact, affected tests).

Record each candidate as `path:line@SHA`, then open the file and quote the line before it enters the draft; never cite the index's own output. An empty result is a finding: fall back to `codegraph files` and a text search, and say that the index did not resolve it.

The index knows the files as they were at the last sync, and most queries do not say when that is out of date. Run `codegraph sync` after every edit, checkout and rebase, before the next query. Query each worktree from inside it.

After `NO INDEX`, trace callers with a text search for the name, and claim no more than the search shows. When the case rests on a complete list of callers, give it more time instead: `workspace index $d --seconds <n>`.

### Who changed a line

The clone leaves out old file versions, and `git blame`, `git log -L` and `git log -S` on a file then download its versions one at a time. Fetch them all in one go first:

```powershell
preflight history "$d/repo" <path>...
```

It only downloads, so the commands after it answer the same as without it. When it refuses, they still work, slowly: give them a longer [time limit](#time-limits).

## Permission

`gh repo view <owner>/<repo> --json viewerPermission` gives your role in a repo. Edit rights on a thread mean that you wrote it or have WRITE or above.

- **Edit rights:** `gh issue edit` or `gh pr edit` with `--body-file`. Labels need TRIAGE or above, even on your own thread.
- **TRIAGE:** can label, assign and close, but only comments on another author's body.
- **No edit rights:** comment; do not edit. A comment needs no role. Where GitHub refuses it, as on a locked thread or under an interaction limit, report that and try no other way.
- **Your own PR branch:** push commits; after a rebase, with [the lease](#the-executed-fix-gate).
- **Another author's PR:** comment the missing evidence; never push to its branch.

## Existing thread

A thread is **thin** when any of these holds: no minimal repro, no mechanism or code path, no verbatim evidence, no environment, blank template fields, or stale against the current base. Otherwise it is **sound**.

Decide with the closure table, then record the verdict (new, comment, update #n or refile), the category and state, the thread's number and the reason under Decisions.

### Closure table

In create mode, [step 0](create-path.md#0-existing-thread-first) ends the run on a sound open thread before this table is read. The rows for sound threads apply to one that the request itself names, to one that only the repo's files or clone point to later, and to housekeeping.

Pull the state and the timeline first:

```powershell
gh issue view <n> --repo <owner>/<repo> --json state,stateReason
gh api --paginate "repos/<owner>/<repo>/issues/<n>/timeline" --jq '.[] | [.event, .actor.login, .created_at] | @tsv' | Select-String '^(closed|cross-referenced|marked_as_duplicate)\t'
```

For an issue closed as `DUPLICATE`, ask which one it duplicates, because a close from the menu leaves no comment:

```powershell
gh api graphql -f query='query($o:String!,$r:String!,$n:Int!){repository(owner:$o,name:$r){issue(number:$n){duplicateOf{url}}}}' -f o=<owner> -f r=<repo> -F n=<n> --jq .data.repository.issue.duplicateOf.url
```

A `not_planned` that a bot applied is the stale default, not a rejection: read who closed it in the timeline, never the label.

| Thread                                                                                            | Action                                                                                                                             |
| ------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| Open issue, same mechanism, sound                                                                 | Adopt it; comment only with new evidence; no duplicate                                                                             |
| Open PR, same mechanism, sound                                                                    | Comment new evidence or update that PR; ends the issue pipeline; no duplicate                                                      |
| Open issue or PR, same mechanism, thin                                                            | Update its body and title in place, and push the missing commits if the branch is yours; no duplicate                              |
| Open PR by another author, thin                                                                   | Comment the missing evidence, or open a competing PR only with a materially stronger case                                          |
| Open issue, no PR, fix confirmed                                                                  | File the PR and link it; update the issue only if the fix direction is missing                                                     |
| Closed as a duplicate: `stateReason` is `DUPLICATE`, or a "Duplicate of #<n>" comment closes a PR | Judge the thread that it duplicates; when none is named, read the row on a close by a human                                        |
| Closed `not_planned` by `github-actions[bot]`                                                     | Stale close: new post citing the old number                                                                                        |
| Closed `completed`, or a merged PR, and it still reproduces                                       | Regression: new post citing the old issue and PR                                                                                   |
| Closed `not_planned` or unmerged by a human, or a matching record in `.out-of-scope/`             | Refile only with a materially stronger case: new impact, new mechanism, narrower diff, working PR, fresh repro on the current base |
| CONTRIBUTING says issue-only or proposals-only                                                    | Issue only; say why                                                                                                                |
| CONTRIBUTING says PR-only                                                                         | Skip the issue, file the PR, record the exception                                                                                  |

[Permission](#permission) decides between an edit and a comment in every row.

### Link the issue to its PR

An issue names every existing PR on its mechanism in its body: `Linked PR #<n>` on its own line, or the template's own PR field. With no fitting heading, it goes under `## Update (<date>)`. Without edit rights, post a comment that carries the link and the [banner](triage.md#banner).

This holds in both modes, for a PR filed in this run and for one that was already there, and even when the run files nothing else: an issue that hides its PR is a defect. A feature issue also gets a comment with the link to a PR filed in this run.

## Root cause

The issue pipeline uses steps 1 and 2 to make the repro credible. The PR pipeline runs all five before the fix.

1. **Loop.** One command, already run, its output captured and redacted, that goes red on the reported symptom and not a neighbour of it. It gives the same verdict every run, takes seconds and runs unattended. Prefer, in order: a failing test at the seam, the CLI on a fixture diffed against known-good output, an HTTP script, a replayed capture, a throwaway harness, fuzzing, `git bisect run`, an old-versus-new differential. Flaky: raise the reproduction rate first. No loop: file nothing, offer no theory, and report what was tried.
2. **Minimise.** Cut inputs, config and steps one at a time until every remaining element is load-bearing.
3. **Hypotheses.** Rank three to five, each falsifiable: "if X is the cause, changing Y makes it vanish". Include the rivals: user config, version (reproduce on the default branch's HEAD and on the latest release; fixed there means stop), documented behaviour, environment, a known issue, another tool path. Run each one. Every run, failures included, is a row in the [ledger](bodies.md#counterfactual-ledger). To find the change that brought a line in, [fetch its history first](#who-changed-a-line).
4. **Instrument.** Change one variable at a time, and prefer a debugger to logs. Tag every probe `[DEBUG-xxxx]` and search until none is left before the commit. For performance, measure a baseline first, then bisect.
5. **Mutations.** When a red comes from an edit to code, a fixture or a stash, `diff` against a pristine copy to prove that the edit landed.

## Fix and test

- **Smallest diff:** one hunk per mechanism, at the existing seam and in the existing idiom. No new abstraction for one caller, no drive-by refactor, no format churn.
- **Regression test** at the seam where the real bug occurs, through the public interface, mocking only system boundaries. Expected values are independent literals, never computed the way the code computes them. When only a too-shallow seam exists, say so in the body instead of adding a test that proves nothing.
- **Red before green:** watch the test fail on base, then pass with the fix. The output shows the test's name and a run count. A skipped test is unverified, and gitignored fixtures skip silently.
- **Falsifiable claims:** each acceptance item and claim names the observation that would show it false, and that observation fails at base.
- **The repo's own checks** run on the changed paths (the build, lint, type and test commands in the workflow files that `contract` names, which it prints cut short, and the package scripts), never with `--no-verify`. Commits match the style of `git log`, with `-s` when `contract` flags a DCO or a CLA. A sign-off answers a DCO; a CLA is signed separately, by a human.
- **Self-review once,** in a fresh context, on two axes. _Standards:_ the upstream's documented rules, then baseline smells as judgement calls (Duplicated Code, Speculative Generality, Shotgun Surgery, Mysterious Name, Message Chains, Middle Man), where the repo's rules win. _Spec:_ the linked issue's lines, with anything beyond them counted as scope creep. Every finding cites a rule, a hunk or a spec line.

### The repo's own CI

A first-time contributor's workflows wait for a maintainer, so find out before the PR what they would say:

- **On this machine:** `local_ci "$d/repo"` runs the Linux jobs of the pull-request workflows in Docker. Run it as a [long command](#long-commands). Before you blame the change for a failed job, run that job on the base too, in `workspace tree $d base`. It needs `act` and Docker, and downloads a large image the first time. Install neither for this: when it prints `NOT RUN`, go on and say so in the report.
- **In the fork:** a branch pushed there runs the workflows that react to a push, once the user has switched Actions on in the fork's Actions tab. The branch is public.

Both are hints: a post names a job as green only from the repo's own CI.

### The executed-fix gate

This gate covers every change to one of the account's own open PRs, in both modes.

- **An update is an executed fix.** The build and the repo's full test suite ran green in the clone, with the before and after captured verbatim. Where the base commit fails tests of its own, run the suite there too. The update passes only when the suite runs to its end both times and every test that fails with the update also fails on base, by name; the resolution comment lists them. A push, a rebase or a reply without that is forbidden and does not count as an update.
- **One review point, one new test.** Each point of a maintainer's review gets a test that is red at the pre-fix head and green after, run and captured before any push. A point that no test can observe (wording, a code comment, docs, the name of something private) gets the change itself with the repo's own checks green, and the resolution comment says why it has no test. A point answered in prose alone stays open.
- **Rebase only to land a fix.** A rebase onto the latest upstream happens only inside the push that lands an executed fix, and only where the fix needs it to land; a rebase for freshness alone does not exist. Resolving a merge conflict counts as the fix only when the update passes the first rule here before the push. Retest after the rebase, run `rebase-gate check-rebase <clone> <base ref> --allow <file>` with one `--allow` per file the PR changes, then push with the lease below.
- **The lease names a commit.** `git push --force-with-lease=<branch>:<sha> <remote> <local branch>:refs/heads/<branch>`, where the SHA is the commit that your work started from, read with `git rev-parse <remote>/<branch>` right after that first fetch. Never push `HEAD`: in the middle of a rebase it holds only part of the PR. Without the SHA, any fetch since then lets the push overwrite commits you never saw. Never use a bare `--force`.
- **Look again before you push or comment.** When the PR has a commit that this run did not push, or a new comment from a person, start the item again from the new state. Another run may be working on it.

## Redact

Credentials, usernames, hostnames and home paths become `<REDACTED>` or `<user>` before output enters a body. Keep the credential in the environment, and quote only the lines that carry the signal. `preflight check` and `check-comment` block on the credentials and home paths they recognise; hostnames and bare usernames are yours to catch.

## Corrections

Edit your own body or title (`gh issue edit` or `gh pr edit`), or delete a bad comment (`gh api -X DELETE "repos/<owner>/<repo>/issues/comments/<id>"`). Never post a correction on top or open a second PR.
