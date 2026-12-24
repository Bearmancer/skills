---
name: shell-gotchas
description: "Windows shell traps: a command that fails, hangs, misquotes, loses an argument or exits with the wrong code in PowerShell, Git Bash or Bun.$. Read it before debugging a shell error, and before writing a command with nested quotes."
---

# Shell gotchas

A command crosses several **layers** before its program starts: the agent host, which may refuse or change it, then the shell's parser, then the passing of arguments, and often a `.cmd` shim. Most failures here happen in a layer, and the program never saw what you typed.

## A gotcha is not permission

An entry explains a failure; it authorises nothing. Before a command that stops another process, deletes or reconfigures a service, uninstalls a global package, or writes machine or User environment state, name the exact target and effect and get the owner's yes in that turn. Probe read-only first. A refused delete is an answer too: elevation is a human step, which the `ps-wizard` skill prepares.

## When a command fails

1. **Capture** the whole error, the exit code and the shell. In PowerShell that includes `$PSVersionTable.PSVersion`, since 5.1 and 7 differ in much of what follows.
2. **Judge it by its result.** When the exit code and the output disagree, check that the file or change exists, with its size and time, before you rerun. Rerunning a step that worked is how duplicates happen.
3. **Measure the input** when a command on a file gives nothing or almost nothing: its size, its line or record count, one full read. An empty input fails every correct command the same way.
4. **Match the symptom** in the table below and read that file.
5. **Find the layer** when nothing matches: run the [argument probe](references/arguments.md#see-what-arrives) in the program's place. If the arguments arrive intact, the error is the program's own: read its `--help`, then use the `rigorous-debugging` skill.

Done when the original command gives the right result, not when a variant of it does.

| Symptom                                                                                                                                                                                                                                                                           | Read                                      |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------- |
| Quotes vanish, an argument splits or goes missing, `&` or `\|` runs as a command, `unexpected token` from a filter                                                                                                                                                                | [arguments.md](references/arguments.md)   |
| `ParserError`, `NativeCommandError`, `UnauthorizedAccess`, an empty variable, a `catch` that never runs, a wrong `$LASTEXITCODE`; a file, command, feature or service that exists but is not found or will not start; `winget` that cannot reach its source or refuses to install | [powershell.md](references/powershell.md) |
| A flag turns into `C:/Program Files/Git/...`, `unexpected EOF`, a missing Unix tool, a `.bat` that misbehaves only from Git Bash                                                                                                                                                  | [git-bash.md](references/git-bash.md)     |
| A hang, a timeout, a port or file still held, a job to stop, a prompt that answers itself                                                                                                                                                                                         | [processes.md](references/processes.md)   |
| JSON that will not parse, a BOM, lost depth, a stray `\r`                                                                                                                                                                                                                         | [json.md](references/json.md)             |
| `Bun.$` splits, drops or refuses something, or runs in the wrong folder                                                                                                                                                                                                           | [bun.md](references/bun.md)               |
| `gh` answers 404 or rejects a flag, `UnicodeEncodeError`, `NU1102`, `JsonSerializerIsReflectionDisabled`, `git ls-files` that lists too little                                                                                                                                    | [tools.md](references/tools.md)           |

## Before you write one

- **Put code in a file.** A program, a filter with quotes in it, a JSON body or a commit message goes into a file that you write with the file tools, then run or pass: `uv run x.py`, `pwsh -File x.ps1`, `jq -f filter.jq`, `gh api --input body.json`, `curl.exe -d "@body.json"`, `git commit -F msg.txt`. Inline, every layer parses it first, and the error names the shell command, not your code.
- **Name the folder in every call.** The working directory can reset between calls: use absolute paths or `git -C <dir>`. Check that a path from an earlier turn still exists.
- **Give it a deadline** when you do not know how long it runs: [processes.md](references/processes.md#deadlines).
- **Check `git status` in every worktree before a bulk revert.** `git checkout -- .` destroys uncommitted work without asking.
- **When the host refuses a command, nothing ran**, the stages before the refused word included. Read which word it refused, put that part another way, and run the other stages in calls of their own.

## Adding an entry

Only from evidence: the error text or the result, with the fix that worked beside it, in the file whose symptom fits. Name the shell version when the behaviour depends on it. **Seen once** marks an entry nobody has reproduced: confirm it before you build on it.
