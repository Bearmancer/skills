# Shell, PowerShell, git and guard lessons

Archived verbatim from Fibery Findings (Dev/Issue Kind Finding) on 2026-12-11, then removed from Fibery. One section per lesson, ordered by Fibery issue number; "Issue N" is the former Fibery public id.

## Cache, temp and lockfile rules for uv and scratch files

Issue 423 · Shared · Skills · verified 2026-12-03

uv cache: use uv cache commands, not Remove-Item. Temp\\opencode: remove known scratch only. uv.lock and bun.lock stay tracked. No .venv create or remove without confirmation. Scratch .py: minimal, run with uv run <script.py>, remove after; no uv run python and no -c.

## Restore skills write protection via native OpenCode permissions

Issue 453 · Shared · OpenCode · verified 2026-12-03

Deny edit on _.agents/skills/_; covers edit, write and patch but not shell; needs one live test.

## Guard bypasses to add as failing tests: FOO=1 python a.py, x=$(python -V), bash -c ssh, uv --quiet run --with

Issue 454 · Shared · OpenCode · verified 2026-12-03

Each probe case becomes a failing test, then fix in place.

## secret-ban has no test in the tests folder

Issue 455 · Shared · OpenCode · verified 2026-12-03

Coverage gap.

## Cline, Command Code and Kilo guard copies all differ from the OpenCode files

Issue 456 · Shared · OpenCode · verified 2026-12-03

Against the AGENTS.md byte-identical rule.

## shell-gotchas lacked process and blocked-shell guidance (done in the entries issue)

Issue 475 · Specific · RCO 125 · verified 2026-12-03

git-bash has no pgrep/pkill: use tasklist //FI "IMAGENAME eq <exe>.exe"; inline powershell is guard-blocked; cmd //c is blocked. PARTLY FIXED 2026-11-30: schtasks slash-mangling + gh event-listen hint-noise entries added (skills repo 3bf6542); installed-copy refresh is an owner step.

## ps1-lint attaches pwsh usage text as script problems (valid script)

Issue 488 · Specific · OpenCode · verified 2026-12-03

Root cause: checker install reads before writing inside one try; empty catch. Rule: checker file beside the plugin. fixed 2026-12-01: tests/powershell-rules.test.mjs, clean script untouched.

## tvly shim injects PowerShell assignment into bash: command not found

Issue 489 · Specific · OpenCode · verified 2026-12-03

Root cause: $env: syntax in a bash shell. Rule: bash-valid prefix or no shim. fixed 2026-12-01: bash export prefix.

## env-prefixed binaries, $( ) substitutions and sh -c bodies escape the terminal/python/ssh guards

Issue 490 · Specific · OpenCode · verified 2026-12-03

Root cause: head-word parsing ignores prefixes and nested shells. Rule: statement-level parsing through one shared reader. fixed 2026-12-01: env prefixes, $( ) and bash -c covered by banned-commands and python-rules tests.

## false blocks: pwsh -File trailing -c read as -Command; -last inside quotes; uv constructor matched via inherited key

Issue 491 · Specific · OpenCode · verified 2026-12-03

Root cause: raw-text flag scan; plain-object ban lookup. Rule: flags parsed before the script path; prototype-free ban lookup. fixed 2026-12-01: all three allowed.

## three refusal envelopes; the path guard's refusal omits the plugin id

Issue 492 · Specific · OpenCode · verified 2026-12-03

Root cause: no shared format. Proposed single \[Policy Violation: <guard-id>\] envelope. recorded 2026-12-01: owner ruling, refusals are raw text with no envelope.

## GAP want=block got=allow powershell.exe -Command 'uv run pytest' persists after a regex reorder

Issue 493 · Specific · OpenCode · verified 2026-12-03

Cause: alternation (?:pw|)owershell cannot match powershell. Rule: one test case per spelling; confirm root cause before accepting a limitation. fixed 2026-12-01: blocked.

## Invoke-Expression "uv run python x.py", iex '...', cmd /k all allowed by the python-guard fix PR

Issue 494 · Specific · OpenCode · verified 2026-12-03

Cause: quoted body never inspected; cmd flag pattern knows /c only. Rule: add iex and invoke-expression to SHELLS with the body argument; flag pattern /\[ck\]/; matrix covers quoting wrappers. open (audit diff3.mjs).

## FAIL want=allow got=block uv tool install ruff (6x); FAIL want=block got=allow uvx ruff

Issue 495 · Specific · OpenCode · verified 2026-12-03

Cause: guard banned every uv tool verb; uvx compared against sub instead of the executable. Rule: test alias and executable forms in the behavior matrix; both fixed (AI-Config #13).

## edit + dependent shell command batched in parallel: empty git diff --stat, stale hash, matrix 15/22 after good edits

Issue 522 · Shared · OpenCode · verified 2026-12-03

the shell read the file before the edit landed. Rule: never batch an edit with a command that depends on it. fixed.

## uncommitted fetch.py work (vendor_failure, blob 50bec01) gone after bulk revert; file back at 5014ff6

Issue 525 · Shared · OpenCode · verified 2026-12-03

git checkout -- . run in five worktrees without a per-worktree dirty check. Rule: git status per worktree before any bulk revert; list edit targets with git ls-files, never recurse into .slim\\worktrees. open.

## PowerShell wrong-type call or conversion: method on Object[] or DateTime, Int32 or Object[] to String

Issue 526 · Shared · OpenCode · verified 2026-12-03

Pipeline returned an array (Object\[\]). Rule: wrap @(...), take \[0\] or -join before string methods. Recurring.<br>ConvertFrom-Json turned an ISO date string into DateTime (14x). Rule: call .ToString('yyyy-MM-dd') on parsed dates. Fixed.<br>-f format args not parenthesized. Rule: parenthesize format args. Fixed.<br>Array passed to -Filter. Rule: use fd or separate calls. Fixed.<br>Absorbed refs: X10, F06, X53.

## native exit code reads 0 / lost

Issue 527 · Shared · OpenCode · verified 2026-12-03

pipe swallowed $LASTEXITCODE; wrong output filter. Rule: capture native exit without a pipe; assert expected result text, not exit alone. recurring.

## fatal: a branch named 'main' already exists; must be run in a work tree

Issue 528 · Shared · OpenCode · verified 2026-12-03

nested git test inherited GIT\_\* env, hit real repo, core.bare=true. Rule: unset GIT\_\* in hooks (fixed 8c92353); check core.bare after any failed hook. fixed.

## Missing file specification after redirection operator.

Issue 529 · Shared · OpenCode · verified 2026-12-03

<<< is not PowerShell. Rule: write message to temp file, git commit -F. fixed.

## rg: regex parse error: unclosed group

Issue 530 · Shared · OpenCode · verified 2026-12-03

regex applied to a literal path. Rule: escape literals (rg -F where shell rg runs; shell rg is banned in Claude Code since 2026-12-13, use the Grep tool). recurring.

## The specified wildcard character pattern is not valid: Leonard Bernstein Edition ... [FLAC 16-44] (80x)

Issue 531 · Shared · OpenCode · verified 2026-12-03

brackets in folder names read as wildcards in a recursive scan; scan abandoned. Rule: -LiteralPath for any path with brackets (same class as T02). recurring.

## kill command exited 4294967295 and stopped its own shell

Issue 532 · Shared · OpenCode · verified 2026-12-03

filter matched the command's own literal stt_grid.py. Rule: exclude self and ancestors; separate cleanup from matching. fixed.

## [Errno 13] Permission denied: '...\tools' from py_compile

Issue 533 · Shared · OpenCode · verified 2026-12-03

directory passed instead of expanded files. Rule: compile per file. fixed.

## Command not recognized: 'scoop' (assumed package manager) and 'json' (stray '$t = json = $null' typo)

Issue 534 · Shared · OpenCode · verified 2026-12-03

Assumed package manager. Rule: check Get-Command first. Recorded.<br>Stray assignment token ('$t = json = $null'). Rule: lint before run; separate OCR success from post-processing errors. Fixed.<br>Absorbed ref: X51.

## Assumed paths fail: discover the real Chrome profile and uv cache paths first

Issue 535 · Shared · OpenCode · verified 2026-12-03

Rule: discover the real path (Chrome profile, uv cache) before any Get-ChildItem or Remove-Item on it. uv cache contents change under concurrent runs: re-measure inline and keep counts out of docs. Absorbed ref: X103.

## ParserError: An empty pipe element is not allowed

Issue 536 · Shared · OpenCode · verified 2026-12-03

malformed pipeline. Rule: lint with Invoke-ScriptAnalyzer before running. fixed.

## Exit code 1 on repeated no-match searches for the Alibaba provider (5x)

Issue 537 · Shared · OpenCode · verified 2026-12-03

guessed config/package paths. Rule: discover the real path first; a no-match is evidence, not a reason to guess a location. recorded.

## git ls-files returned an empty tracked-guard list

Issue 538 · Shared · OpenCode · verified 2026-12-03

run from Dev\\stt: ls-files scopes to the cwd. Rule: run from the repo root or pass explicit --git-dir/--work-tree. fixed.

## pwsh usage banner printed twice mid-probe

Issue 541 · Shared · OpenCode · verified 2026-12-03

fd listing chained with an untested -x pwsh -File pointing at a nonexistent .ps1; fd -x runs per result. Rule: never chain an untested -x probe onto a listing command. not shipped.

## NativeCommandExitException from git merge-base --is-ancestor

Issue 542 · Shared · OpenCode · verified 2026-12-03

a squash-merged branch is never an ancestor; exit 1 is normal; $PSNativeCommandUseErrorActionPreference='Stop' turns the exit code into a terminating error even with 2>$null. Rule: preference off around exit-code probes. in flight.

## POST returned 204 but the setting stayed True

Issue 543 · Shared · OpenCode · verified 2026-12-03

PowerShell flattens a single nested pair array, so fields were sent as single characters. Rule: use the unary comma @( ,@('k','v') ) and re-GET. fixed.

## git cherry shows + on squash-merged branch commits; merge-base --is-ancestor exits 1 - both read as 'not merged'

Issue 544 · Shared · OpenCode · verified 2026-12-03

squash rewrites content into one commit; originals stay outside main ancestry. Rule: prove merge by PR state + PR head OID == branch tip (sibling of X119). recorded.

## Python SyntaxError: closing bracket does not match opener (vtt2json.py, text_clean.py)

Issue 561 · Shared · OpenCode · verified 2026-12-03

Malformed script (vtt2json.py, line 14). Rule: compile-check before running. Fixed.<br>Nested regex quoting in an f-string (text_clean.py). Rule: compute the list outside the f-string; compile-check. Fixed.<br>Absorbed ref: S24.

## Cannot index into a null array. / Cannot find an overload for "Tokenize"

Issue 568 · Shared · OpenCode · verified 2026-12-03

PowerShell probes on missing data. Rule: check for null before indexing. recorded.

## Trash query returned [] / total rows=0

Issue 572 · Shared · OpenCode · verified 2026-12-03

query/CTE failed, not an empty Trash. Rule: test the query against a known record. recorded.

## uv run <script> created a 3.15 .venv beside the script

Issue 577 · Shared · OpenCode · verified 2026-12-03

uv discovers the project from the script's directory, not the cwd. Rule: check for a pyproject next to the script before uv run <path>; gitignored artifacts hide from git status. fixed.

## ruff check --preview: 13 new W391 blank-line-at-end-of-file errors on main

Issue 578 · Shared · OpenCode · verified 2026-12-03

strip script split on newlines, rejoined, appended one more newline. Rule: strip must preserve exact trailing bytes; run ruff --preview before push. open.

## pre-commit selfcheck in a linked worktree: git checkout -b main fails, 95/100, repo left with core.bare=true

Issue 581 · Shared · OpenCode · verified 2026-12-03

branch predated hook fix 8c92353; relative core.hooksPath ran its old hook, which inherited GIT_DIR, so selfcheck's git init <clone> reinitialised the real repo. Rule: merge main into a branch before committing in its worktree; recover with git config core.bare false. fixed.

## Could not find oldString in concerts_plan.py. It must match exactly, including whitespace and indentation.

Issue 593 · Shared · OpenCode · verified 2026-12-03

edit target not exact. Rule: re-read target before a literal replace. recurring.

## gh pr view | ConvertFrom-Json: Unexpected character encountered while parsing value: h (4 of 8 PRs)

Issue 595 · Shared · OpenCode · verified 2026-12-03

gh prints a 'hint: if you need to wait...' block on stderr; 2>&1 merged it into the JSON. Rule: never merge stderr into stdout before ConvertFrom-Json; use --jq or 2>$null. recorded.

## Python write_text writes CRLF under the repo's LF rule

Issue 647 · Shared · Skills · verified 2026-12-13

`.gitattributes` sets `* text=auto eol=lf`, and the skill guards measure byte budgets against LF bytes. Python `write_text` on Windows writes CRLF. Rule: write bytes (`write_bytes`) or pass `newline="\n"` when a script writes a repo file.
