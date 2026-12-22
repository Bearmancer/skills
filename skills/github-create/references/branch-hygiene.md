# Branch purge

Which branches of the account's forks are deleted, and which never are. `purge_branches.py` applies these rules without prompts; follow them too when you delete by hand. Name each target, never a wildcard, and confirm each deletion with a fresh listing.

## Deleted

A fork branch goes when it carries no unique commit, meaning that the compare with the upstream default branch shows `ahead_by == 0`, and one of these holds:

1. its PR was merged;
2. its PR was closed without merging, and no more work is planned on it (yours to judge: the script cannot tell);
3. it has no PR.

Compare every candidate first. A merged or closed PR alone proves nothing: a squash merge leaves the branch ahead of upstream, and then the branch stays. Prove a merge by the PR's state and its head SHA, because `git cherry` and `git merge-base --is-ancestor` can read squash-merged commits as unmerged.

## Never deleted

Any one of these keeps a branch, whatever the list above says:

1. it is a default branch: the fork's, the upstream's, or any named `main`, `master` or `dev`;
2. anyone has an open PR from it or onto it, because deleting a PR's branch closes the PR;
3. it has unique commits (`ahead_by > 0`);
4. it is checked out in a local worktree (`git worktree list`);
5. a check could not answer: the PR's head repo or the upstream is unknown, or the compare or the search for open PRs is inconclusive.

## How the script fails closed

It stops with a non-zero exit, and deletes nothing more, when the account, the fork list, the PR census or a branch list cannot be read, or when `--fork` names something that is not a fork of the account. A failed worktree scan also stops a real purge. The scan covers the clone you run it from, the current directory, `~/Dev` and the folders directly inside those two. Check every other clone by hand before a real purge.

A delete that GitHub refuses prints `[FAILED]` and its reason; the script goes on and exits 1 at the end.

## By hand

```powershell
gh api --paginate "repos/<user>/<fork>/branches" --jq '.[].name'
gh api "repos/<upstream owner>/<upstream repo>/compare/<default branch>...<user>:<branch>" --jq '{status: .status, ahead_by: .ahead_by}'
gh api -X GET "repos/<upstream owner>/<upstream repo>/pulls" -f state=open -f head=<user>:<branch> --jq length
gh api -X GET "repos/<user>/<fork>/pulls" -f state=open --jq '.[] | [.head.ref, .base.ref] | @tsv'
gh api -X DELETE "repos/<user>/<fork>/git/refs/heads/<branch>"
```

Percent-encode the branch name in these paths: `fix/a?b` becomes `fix%2Fa%3Fb`. `gh api` cuts a raw path at `#` and `?`, which would name another ref. The scripts encode it already.

In a local clone, `git branch -d <branch>` deletes a branch that is merged into its own upstream branch, or into HEAD when it has none. Use `-D` only when both hold:

- its PR is merged or closed;
- the branch's tip (`git rev-parse <branch>`) is that PR's last commit (`gh pr view <n> --repo <owner>/<repo> --json state,headRefOid`).

GitHub then still has every commit, under `refs/pull/<n>/head`. A tip that differs may hold commits that exist nowhere else, so the branch stays.
