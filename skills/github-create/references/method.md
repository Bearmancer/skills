# Method

## Workspace

Each run, or each repo of a housekeeping run, gets a fresh clone in a run directory of its own, so every clone, write and delete touches that directory only. A cached clone is stale by definition.

```powershell
$d = Join-Path ([IO.Path]::GetTempPath()) "gh-<repo-slug>-$([guid]::NewGuid().ToString('N').Substring(0, 8))"
New-Item -ItemType Directory -Path $d | Out-Null
gh repo clone <owner>/<repo> "$d/repo" -- --filter=blob:none
Set-Location "$d/repo" -ErrorAction Stop
codegraph init -y
if ((Get-Content .git/info/exclude -ErrorAction Ignore) -cnotcontains '.codegraph/') { Add-Content .git/info/exclude '.codegraph/' }
codegraph status
git rev-parse HEAD
```

A failed clone stops the block there, so nothing is written to the folder you came from. Index before any read, search, fork or branch, so that every later trace and subagent brief runs on the index. `git rev-parse HEAD` gives the SHA that every citation pins to. The exclude line keeps the index out of every diff.

### Delete the run directory

Leave the tree first, then delete it by its explicit path, never by a wildcard:

```powershell
Set-Location $HOME
if ([IO.Path]::GetFileName("$d") -clike 'gh-*') { Remove-Item -LiteralPath $d -Recurse -Force } else { Write-Error "refusing to delete '$d'" }
Test-Path -LiteralPath $d
```

The name guard refuses an unset `$d` and any folder whose name does not start with `gh-`. The last line must print `False`.

### Long commands

A command that may run for 60 seconds or more runs detached: start it with `Start-Process pwsh -WindowStyle Hidden -PassThru`, send its output to a log that ends in a `DONE` line, and read the log with `Get-Content`.

## Delegation

The main loop judges; subagents gather and build. Choose a subagent's model by the tier's role, never by a pinned name.

| Tier      | Work                                                                                                                                                                |
| --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Light     | Thread and prior-art sweeps, contract-file reads, source tracing, the URL audit, running the repo's checks and tests, checking the clean-up, re-opening cited lines |
| Medium    | The PR's fix and regression test, drafted from the confirmed cause                                                                                                  |
| Heavy     | One whole-diff review of a PR before filing: at most once per filing, never for an issue                                                                            |
| Main loop | The triage verdict, ranking hypotheses, the root-cause conclusion, the fix design, drafting, settling a mismatch, any decision to stop                              |

A brief names the one question, the clone path and SHA, the output shape (verbatim quotes as `path:line@SHA`, facts only, no conclusions), a size cap, and "do the work yourself: invoke no skill, spawn no agent". Long findings go to `$d/notes/<name>.md`, and the subagent returns that path with a five-line gist. Send independent briefs in one parallel batch.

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

## Permission

`gh repo view <owner>/<repo> --json viewerPermission` gives your role in a repo. Edit rights on a thread mean that you wrote it or have WRITE or above.

- **Edit rights:** `gh issue edit` or `gh pr edit` with `--body-file`. Labels need TRIAGE or above, even on your own thread.
- **TRIAGE:** can label, assign and close, but only comments on another author's body.
- **No edit rights:** comment; do not edit.
- **Your own PR branch:** push commits, with `--force-with-lease` after a rebase.
- **Another author's PR:** comment the missing evidence; never push to its branch.

## Existing thread

A thread is **thin** when any of these holds: no minimal repro, no mechanism or code path, no verbatim evidence, no environment, blank template fields, or stale against the current base. Otherwise it is **sound**.

Decide with the closure table, then record the verdict (new, comment, update #n or refile), the category and state, the thread's number and the reason under Decisions.

### Closure table

Pull the state and the timeline first:

```powershell
gh issue view <n> --repo <owner>/<repo> --json state,stateReason
gh api --paginate "repos/<owner>/<repo>/issues/<n>/timeline" --jq '.[] | [.event, .actor.login, .created_at] | @tsv' | Select-String '^(closed|cross-referenced)\t'
```

A `not_planned` that a bot applied is the stale default, not a rejection: read who closed it in the timeline, never the label.

| Thread                                                                                | Action                                                                                                                             |
| ------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| Open issue, same mechanism, sound                                                     | Adopt it; comment only with new evidence; no duplicate                                                                             |
| Open PR, same mechanism, sound                                                        | Comment new evidence or update that PR; ends the issue pipeline; no duplicate                                                      |
| Open issue or PR, same mechanism, thin                                                | Update its body and title in place, and push the missing commits if the branch is yours; no duplicate                              |
| Open PR by another author, thin                                                       | Comment the missing evidence, or open a competing PR only with a materially stronger case                                          |
| Open issue, no PR, fix confirmed                                                      | File the PR and link it; update the issue only if the fix direction is missing                                                     |
| Closed `not_planned` by `github-actions[bot]`                                         | Stale close: new post citing the old number                                                                                        |
| Closed `completed`, or a merged PR, and it still reproduces                           | Regression: new post citing the old issue and PR                                                                                   |
| Closed `not_planned` or unmerged by a human, or a matching record in `.out-of-scope/` | Refile only with a materially stronger case: new impact, new mechanism, narrower diff, working PR, fresh repro on the current base |
| CONTRIBUTING says issue-only or proposals-only                                        | Issue only; say why                                                                                                                |
| CONTRIBUTING says PR-only                                                             | Skip the issue, file the PR, record the exception                                                                                  |

[Permission](#permission) decides between an edit and a comment in every row.

### Link the issue to its PR

An issue names every existing PR on its mechanism in its body: `Linked PR #<n>` on its own line, or the template's own PR field. With no fitting heading, it goes under `## Update (<date>)`. Without edit rights, post a comment that carries the link and the [banner](triage.md#banner).

This holds in both modes, for a PR filed in this run and for one that was already there, and even when the run files nothing else: an issue that hides its PR is a defect. A feature issue also gets a comment with the link to a PR filed in this run.

## Root cause

The issue pipeline uses steps 1 and 2 to make the repro credible. The PR pipeline runs all five before the fix.

1. **Loop.** One command, already run, its output captured and redacted, that goes red on the reported symptom and not a neighbour of it. It gives the same verdict every run, takes seconds and runs unattended. Prefer, in order: a failing test at the seam, the CLI on a fixture diffed against known-good output, an HTTP script, a replayed capture, a throwaway harness, fuzzing, `git bisect run`, an old-versus-new differential. Flaky: raise the reproduction rate first. No loop: file nothing, offer no theory, and report what was tried.
2. **Minimise.** Cut inputs, config and steps one at a time until every remaining element is load-bearing.
3. **Hypotheses.** Rank three to five, each falsifiable: "if X is the cause, changing Y makes it vanish". Include the rivals: user config, version (reproduce on the default branch's HEAD and on the latest release; fixed there means stop), documented behaviour, environment, a known issue, another tool path. Run each one. Every run, failures included, is a row in the ledger.
4. **Instrument.** Change one variable at a time, and prefer a debugger to logs. Tag every probe `[DEBUG-xxxx]` and search until none is left before the commit. For performance, measure a baseline first, then bisect.
5. **Mutations.** When a red comes from an edit to code, a fixture or a stash, `diff` against a pristine copy to prove that the edit landed.

## Fix and test

- **Smallest diff:** one hunk per mechanism, at the existing seam and in the existing idiom. No new abstraction for one caller, no drive-by refactor, no format churn.
- **Regression test** at the seam where the real bug occurs, through the public interface, mocking only system boundaries. Expected values are independent literals, never computed the way the code computes them. When only a too-shallow seam exists, say so in the body instead of adding a test that proves nothing.
- **Red before green:** watch the test fail on base, then pass with the fix. The output shows the test's name and a run count. A skipped test is unverified, and gitignored fixtures skip silently.
- **Falsifiable claims:** each acceptance item and claim names the observation that would show it false, and that observation fails at base.
- **The repo's own checks** run on the changed paths (the build, lint, type and test commands in the workflow files that `contract` names, which it prints cut short, and the package scripts), never with `--no-verify`. Commits match the style of `git log`, with `-s` when `contract` flags a DCO or a CLA. A sign-off answers a DCO; a CLA is signed separately, by a human.
- **Self-review once,** in a fresh context, on two axes. _Standards:_ the upstream's documented rules, then baseline smells as judgement calls (Duplicated Code, Speculative Generality, Shotgun Surgery, Mysterious Name, Message Chains, Middle Man), where the repo's rules win. _Spec:_ the linked issue's lines, with anything beyond them counted as scope creep. Every finding cites a rule, a hunk or a spec line.

### The executed-fix gate

This gate covers every change to one of the account's own open PRs, in both modes.

- **An update is an executed fix.** The build and the repo's full test suite ran green in the clone, with the before and after captured verbatim. A push, a rebase or a reply without that is forbidden and does not count as an update.
- **One review point, one new test.** Each point of a maintainer's review gets a test that is red at the pre-fix head and green after, run and captured before any push. A point answered in prose alone stays open.
- **Rebase only to land a fix.** A rebase onto the latest upstream happens only inside the push that lands an executed fix, and only where the fix needs it to land; a rebase for freshness alone does not exist. Resolving a merge conflict counts as the fix only when the full local test gate runs green before the push. Retest after the rebase, run `rebase-gate check-rebase <clone> <base ref> --allow <file>` with one `--allow` per file the PR changes, then push with `--force-with-lease`, never a bare `--force`.

## Redact

Credentials, usernames, hostnames and home paths become `<REDACTED>` or `<user>` before output enters a body. Keep the credential in the environment, and quote only the lines that carry the signal. `preflight check` blocks on the credentials and home paths it recognises; hostnames and bare usernames are yours to catch.

## Corrections

Edit your own body or title (`gh issue edit` or `gh pr edit`), or delete a bad comment (`gh api -X DELETE "repos/<owner>/<repo>/issues/comments/<id>"`). Never post a correction on top or open a second PR.
