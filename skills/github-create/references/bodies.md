# Body layouts

The repo's template or issue form decides the headings and fields, verbatim. The layouts here apply only when it has none, or when a PR template has no fitting heading. `preflight check` looks for the bold names of the environment and the PR's three sections, so use them as headings.

- **Cite code** as a permalink pinned to the indexed SHA, with the quoted lines beside it: `https://github.com/<owner>/<repo>/blob/<full 40-character sha>/<path>#L<a>-L<b>`. A short SHA or a `commit/` link does not count. Describe behaviour by type, function and contract, so that the text survives a rename.
- **Brief:** a maintainer has to be able to check the claim, and nothing more. Lead with the failure, say each thing once, and cut every sentence that neither proves the claim nor helps to reproduce it. `preflight check` warns when the prose runs long. Never cut the repro, the diverging value or the version to get there.
- **Logs:** the lines that show the failure, verbatim. A longer log that a maintainer may want goes in a `<details>` block.
- **Every body** carries an [Environment](#environment) block.

## Counterfactual ledger

Each issue and PR has one, in a file of its own that is never posted: every hypothesis that was tested, with the run that would have shown it.

| hypothesis | prediction | control run | outcome |
| ---------- | ---------- | ----------- | ------- |

`preflight check --ledger <file>` refuses a body without a filled row. When a maintainer would first suspect something that you ruled out, such as user config or an old version, say so in the body in one line with its result.

## Issue

- **Observed failure:** what was run, what happened, what was expected, on separate lines.
- **Mechanism:** the responsible code quoted at its permalink, what it does, why that is wrong for this input, and the value that diverges.
- **Repro:** numbered, minimal, replayable.
- **Evidence:** verbatim command output with the values side by side, never a summary of a log.
- **Fix direction:** the function, and what a correct fix needs.
- **Linked PR:** [the PR on this mechanism](method.md#link-the-issue-to-its-pr), when there is one.

## Feature issue

- **Problem:** who is blocked, and which job fails.
- **Current behavior:** a permalink and a verbatim demo.
- **Desired behavior:** edge cases and errors included.
- **Proposal**
- **Out of scope**
- **Acceptance criteria:** `- [ ]` items, each checkable on its own and failing at base.
- **Prior art:** two or more primary links, one line each.
- **Workaround:** the one tried, and why it fails.
- **PR status:** `planned in this pass` until the PR exists, then `#<n>`. `blocked by <reason>` only for: no push or fork rights, private code, a maintainer who wants proposals only, or a diff that cannot be cut to a reviewable size.

## PR

Three sections, with no preamble and little prose:

- **Summary:** the smallest view that makes the key point clear: pseudocode for logic, a call tree for runtime flow, a component or file tree for structure, a Mermaid diagram for interaction, or a `diff` block when the change itself is the point.
- **Evidence:** a before and an after. A screenshot is best for a visual change; otherwise the verbatim output, or the exact test that fails and then passes.
- **Merge Danger:** the door (one-way when the change is destructive or hard to reverse, else two-way), and the blast radius in one word with the ramifications that matter, such as layout shift or consumer breakage.

Every PR body, on the repo's template too, also carries:

- `Fixes #<n>` on its own line when every acceptance item is met, because it closes the issue on merge just as `Closes` does; otherwise `Related #<n>`;
- scope: each file, why it is in, and what is left out;
- test evidence: the command, its verbatim output, the red and green pair, and the [live test](create-path.md#8-confirm-the-cause-and-fix-it);
- the short base SHA.

## Update

Append to a body; never rewrite the reporter's words.

- Put the missing material (minimal repro, mechanism with its permalink, verbatim evidence, environment) under the template's own heading for it. With no such heading, add `## Update (<date>)` below the original.
- For a PR, add commits, bring Evidence and the test evidence to the new head, and keep `Fixes #<n>`.
- Before `gh issue edit` or `gh pr edit`, run `preflight check` (with `--base origin/HEAD` for a PR) and the [URL audit](#url-audit) on the edited body.

## Environment

Software facts only: never hardware, hostname, username or token.

- **OS:** name, version, build and architecture, read from the machine. Windows: `Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, BuildNumber, OSArchitecture` (build 19045 is Windows 10 22H2, 22000 and up is Windows 11). Linux: `uname -srm` and `/etc/os-release`.
- **Versions:** the app, its plugins, the runtimes the repro touches, every binary the repro names, `gh` and `git`.
- **Config:** the relevant keys, verbatim.
- **Logs:** at least one verbatim line from the repro that shows the diverging value, with the log's path.

## URL audit

Audit every URL in a drafted body or comment with the `research-rigorously` skill's URL audit (its section of that name). It is a stop: nothing is filed or edited until every URL passes. Two additions:

- **A GitHub URL that comes back `BLOCKED`** is checked again while signed in, with `gh api "repos/<owner>/<repo>/..."` or `gh issue view` or `gh pr view`, before it counts as broken, because GitHub limits plain fetches. The body still cites the `github.com` link.
- **A missing permalink** is a warning from `preflight check` on a markdown template and a failure on the layouts here. An issue form gets no such check, so look yourself.
