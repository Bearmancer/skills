---
name: shell-gotchas
description: "Fix failing, hanging or misquoting shell commands on Windows (PowerShell, pwsh, git-bash, Bun.$)."
---

Shell foot-guns verified in this environment. Check here before debugging a shell error from scratch.

Adding entries: only with observed evidence (error text or result) and its fix beside it. `[This shell tool only]` marks the agent shell tool's own parsing layer; keep it so the entry is not read as general PowerShell or bash behavior. Never weaken the first working-patterns entry: a gotcha is not permission to stop processes or change machine state.

## Shell working patterns

- **A gotcha is not permission.** Entries record failure modes, not authorisation. Before a command that stops another process, deletes or reconfigures a service, uninstalls a global package, or writes machine or User environment state, name the exact target and effect and get the owner's yes in that turn; probe read-only first.
- **Measure the input before diagnosing the command.** When a command fails or produces near-nothing on a file, measure the file (byte size, record/packet/frame counts, one full read) before theorizing about flags, codecs, or permissions: a hollow input fails every correct command the same way.
- **Stop your own background job by PID file.** A launcher started from the shell writes its PID plus its start time to a file; the stop path reads only that file, refuses the current shell's own `$PID`, and re-checks PID + start time + full command line immediately before `Stop-Process` (a stale PID may have been reused). Fallback only when no PID file exists: PID + start time + full command line, all three rechecked immediately before signalling. Never stop by name or command-line pattern: it matches the shell running the kill and unrelated processes sharing the substring.
- **Judge a finished command by its artifact.** When a tool's exit code and its output disagree (a screenshot written with a non-zero exit, a file produced with an error line), check the artifact's presence, size, and timestamp before rerunning; rerunning a succeeded step is how duplicates happen.
- **Long commands: run in the background.** The shell tool captures output and reports the exit, so never poll in the foreground (no `sleep N && cat <output>`). Anything long or of unknown duration gets an explicit timeout (`Start-Process -PassThru` + `WaitForExit(ms)`, see PowerShell section) or a stoppable spawn (`Bun.spawn`): an un-timed hang blocks everything queued behind it. Process listing is for proving a stop, not for status.
- **Find the hardlink owners before deleting a uv environment** (a `uv tool` folder or an old `.venv`). Admin-owned files refuse deletion; never force through a denial — elevation is a human step.
- **After an interrupted shell, stop the parent, then its children.** An interrupted run left a Python script and its `ffmpeg` child running. Stop the parent first, then the children, and read the process list before relaunching.
- **Check `git status` in every worktree before a bulk revert.** `git checkout -- .` run across five worktrees without a per-worktree dirty check destroyed uncommitted work. List edit targets with `git ls-files` and never recurse into `.slim\worktrees`.
- **`Test-Path` a repo or worktree before `git -C <path>`.** A path assumed from an earlier turn may be gone (a merge removed the lane; a repo vanished between turns). Re-derive lanes after a restart and report an unexplained deletion as an incident.
- **Partition drive-wide scans and make them resumable.** A full-drive scan outran the 600 s tool timeout and kept running in the background.
- **Estimate a job's runtime from a full run, not a short probe;** a probe underestimates it.
- **Re-read live state before a global task.** Another lane may have resumed work after the brief was written; a global task would overwrite that lane's output.
- **Run heavy I/O jobs in the order the plan sets;** concurrent launches load the drive.

## Section index

Each per-tool section moved verbatim to `ref/`. Read the file whose symptom words match your error before debugging from scratch.

- `ref/powershell.md` (PowerShell): PowerShell and pwsh: Cannot overwrite variable, string interpolation, $LASTEXITCODE, ParserError, native exe arguments dropped, ErrorAction, Start-Process, here-string, NativeCommandError, MSIX/Store pwsh, PATH.
- `ref/git-bash.md` (Bash tool (git-bash on Windows)): git-bash and the Bash tool: cwd reset, rg/grep denied by guard, MSYS path mangling, trailing backslash, unexpected EOF, schtasks flags, pipeline blocked, fd, py_compile.
- `ref/process-blocks.md` (Process and shell blocks): Process and shell blocks: pgrep/pkill missing, guard-blocked commands and safe forms, binary read refused, UnicodeEncodeError.
- `ref/bun.md` (Bun eval kernel (Bun.$)): Bun eval kernel Bun.$: cwd is home, array as one argument, lost backslashes, kernel restart, $ in String.replace.
- `ref/json.md` (JSON tools): JSON tools: BOM/UTF-16, jq/jaq, trailing commas, az --query, ConvertTo-Json depth, quotes in --jq, heredoc backslashes.
- `ref/gh.md` (gh CLI): gh CLI: auth prompt hang, sub-issues, gh api flags, --json fields, event listen hints, --state all rejected.
- `ref/dotnet.md` (.NET CLI): .NET CLI: JsonSerializerIsReflectionDisabled, NU1102 restore failure.

## Reference

- Quoting matrix (`ref/quoting-matrix.md`): scope limit — it measures a payload held in a VARIABLE passed as one argument to a helper; it does not model this shell tool's parsing of the typed command line (PowerShell and JSON-tools entries above). Add matrix rows for new payload×runtime pairs; record inline-parsing failures in the sections above, not here.
