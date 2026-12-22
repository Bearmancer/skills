# Housekeeping mode

An account-wide sweep of third-party repos and the account's own forks: audit, triage, fix and purge. [Fix and test](method.md#fix-and-test), the [closure table](method.md#closure-table) and the [banner](triage.md#banner) apply here unchanged.

## Run until exhausted

Repeat census, act, census again until one full pass finds zero actions. An action is any permitted mutation or fix.

- **Decide, never ask.** The user has granted this mode's permissions up front: no question tool, no pause. Choose within the invariants, keep the intent of a PR that was already approved, record the choice under Decisions, and go on.
- **Failures are work.** Diagnose, then retry differently. After three distinct attempts at one item, mark it `BLOCKED` and move on. An action without primary-source proof is skipped for that item alone.
- **Finish in this turn.** Poll CI and [long commands](method.md#long-commands) here; never hand work to a later session.
- **The end:** every remaining item waits on someone else or is forbidden by an invariant. Print the [report](#5-report) and stop.

## Invariants

1. **Personal repos are excluded.** Read the identity live with `gh api user --jq .login`, and test each repo with `gh repo view <owner>/<repo> --json owner,isFork`. When the owner is that user and `isFork` is false, never touch its issues, PRs or branches. Third-party upstreams and the user's own forks are swept.
2. **The census is complete:** every authored PR, every authored or assigned issue, every review request, every fork branch.
3. **Look before changing.** Any PR or issue that needs code evaluated, rebased or changed is first checked against the upstream default branch's HEAD ([step 2](#2-workspace-per-repo)).
4. **[The executed-fix gate](method.md#the-executed-fix-gate)** decides what counts as an update: no push, rebase or reply on one of the account's own PRs without a fix that passed it, except the comment that closes a superseded PR. An item that fails it stays in the ledger as not done.
5. **Ship without asking, within limits.** A push to the account's own PRs needs no yes; mark a draft ready. Squash-merge one of them only where `viewerPermission` is WRITE or above, `reviewDecision` is `APPROVED`, the checks pass, and one approving review is both on the head commit (`gh pr view <n> --repo <owner>/<repo> --json headRefOid,reviewDecision,reviews`, where each review names its commit) and from an account with write access (`gh api repos/<owner>/<repo>/collaborators/<login>/permission --jq .permission`), because an approval can outlive a later push. Merge with `gh pr merge <n> --repo <owner>/<repo> --squash --match-head-commit <headRefOid>` and never `--admin`. An empty `reviewDecision` is no approval.
6. **One isolated branch and worktree per item,** in a temporary [workspace](method.md#workspace).
7. **Clean teardown.** Delete each workspace on completion with the [guarded delete](method.md#delete-the-run-directory). One that holds unpushed commits or a dirty tree is resolved first: commit, rebase and push, all under invariant 4. If three attempts fail, or it holds an unposted draft, keep it, and list its path and the reason as `BLOCKED`.

## 1. Census

1. Run `sweep.py --json`. It covers authored PRs, authored issues and forks.
2. Add what it does not cover: `gh search prs --review-requested "@me" --state open --limit 1000` and `gh search issues --assignee "@me" --state open --limit 1000`, the open review comments on each authored PR, and the fork branches with `purge_branches.py --dry-run --verbose`.
3. **Gate.** Print the triage table and end when every open PR is awaiting its maintainer as [step 3](#3-triage-each-of-the-accounts-open-prs) defines it, no review comment is unanswered, and the purge's dry run lists no candidate. Otherwise go on. Either way, the review requests and issues that step 3 only reports go in the report.

A truncation or failure warning, or a non-zero exit, means that the census is incomplete. A PR with no checks counts as green only in a repo that runs none on PRs, and a run that waits for a maintainer's approval does not show in the counts: look for one as in [CI](create-path.md#11-ci).

_Done when:_ the census is in hand, invariant 1 has kept or excluded each repo, and either the gate has ended the run or the repos for step 2 are named.

## 2. Workspace per repo

1. Once per housekeeping run, before any clone: `preflight latest`. Any non-zero exit ends the whole run; report each `STALE:` line with its `repair:` command.
2. Make a [workspace](method.md#workspace) for the repos that need work: `workspace open` and `workspace index` take several and work on them side by side. Take up to three repos at a time through step 3, with pushes and posts one at a time.
3. Ask the index three things before any edit: has upstream already absorbed or refactored the mechanism, what are its callers and blast radius, and do the tests and fixtures match the current contract?

_Done when:_ `preflight latest` exited 0 once in this run, and each repo has a fresh clone with its index, or a `NO INDEX` line that the report will repeat.

## 3. Triage each of the account's open PRs

- **Needs update:** an unanswered maintainer review, failing CI on new code, or a merge conflict with the base.
  1. In `$d/repo`: `git remote add fork <fork-url>` and `git fetch fork <branch>`. Then `workspace tree $d pr-<n> --branch fix-<n> --from fork/<branch>`, and work in `$d/pr-<n>`. A local name of its own avoids a clash when the PR comes from a branch named like the default one. `$d/repo` stays the base that the gate compares with.
  2. Make the fix under [the executed-fix gate](method.md#the-executed-fix-gate). Resolve conflicts so that the approved intent survives, and rerun any generator the repo requires.
  3. Finish the rebase, the code, any regenerated assets and the test pass before you push, with [the lease](method.md#the-executed-fix-gate).
  4. Post one resolution comment with the new SHA, the maintainer's points it addresses, and the local test command with its result. Post no interim updates.

  _Done when:_ the update passed the gate, the fix is pushed and the one comment is posted.
- **Awaiting maintainer:** mergeable, clean, CI green or red only where the base commit is too, and every review point answered under the executed-fix gate. Leave it as it is and record it.
- **Superseded:** the mechanism has landed upstream, or the maintainer closed the underlying issue. Close the PR and cite the upstream commit or PR, then purge its branch in step 4.

For every issue and PR on one mechanism, [link the issue to its PR](method.md#link-the-issue-to-its-pr).

Two kinds of item only go in the report: no post, push, label, approval, merge or close, and on someone else's thread no link comment either:

- **A review request** waits on the user: give its link, author and age.
- **An assigned issue,** or an authored one with a question nobody has answered, gets a category, a state and a verdict from [triage.md](triage.md). A fix or a comment for it is a [create run](create-path.md) that the user asks for.

## 4. Purge branches

Run `purge_branches.py --dry-run --verbose`, then `purge_branches.py`. [branch-hygiene.md](branch-hygiene.md) decides what goes and what stays.

_Done when:_ a new `--dry-run --verbose` lists no candidate on any fork, and every kept branch meets a [preservation rule](branch-hygiene.md#never-deleted).

## 5. Report

Run step 1 again. With any action left, start the next pass. After one full pass with zero actions, print the ledger and the totals.

| Repository       | Item            | Status     | What was done                                                                                    |
| ---------------- | --------------- | ---------- | ------------------------------------------------------------------------------------------------ |
| `<owner>/<repo>` | PR #`<n>`       | `UPDATED`  | Fix executed in `<sha>`; build and tests green (`<run counts>`); rebased to land it; one comment |
| `<owner>/<repo>` | PR #`<n>`       | `AWAITING` | Mergeable and green; left as it was                                                              |
| `<owner>/<repo>` | Issue #`<n>`    | `LINKED`   | Body names `Linked PR #<n>`, or a comment does                                                   |
| `<user>/<fork>`  | Branch `<name>` | `PURGED`   | Merged in PR #`<n>`; ref deleted                                                                 |
| `<owner>/<repo>` | PR or issue     | `YOURS`    | Review request, or an assigned issue with its verdict                                            |
| `<owner>/<repo>` | PR #`<n>`       | `BLOCKED`  | The three attempts, the reason, the kept workspace                                               |

Totals: third-party PRs audited, PRs updated with an executed fix, review points turned into tests, PRs awaiting a maintainer, review requests and assigned issues waiting on the user, issues linked to their PRs, fork branches purged, items blocked, personal repos excluded.

## Scripts

These do the mechanical work; use them instead of writing a new one in chat.

- **`sweep.py`:** the census. It stops at GitHub's search ceiling of 1000 results and warns when it hits it. A read that fails, of a list or of one PR, is a warning in the report and a non-zero exit.
- **`purge_branches.py`:** [the purge](branch-hygiene.md).
- **`rebase.py <owner>/<repo> <pr>`:** clones to a scratch directory and rebases the PR's branch. On conflicts it also indexes the base, in a worktree of its own. It never pushes: it prints the workspace's path, where you run the tests and the rebase gate, and the push command with the lease. Exit 3 means conflicts: resolve them in that workspace and finish the rebase before anything else. Exit 1 means that a step failed or nothing was left to rebase, and the workspace is gone. Delete the workspace with the [guarded delete](method.md#delete-the-run-directory).
- **`ci_status.py <owner>/<repo> <pr>`:** a PR's failed and pending checks, external commit statuses included. It exits 0 whatever they say, so read its output.
