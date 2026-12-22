# Command-line tools

## gh

- **`-f` or `-F` turns `gh api` into a POST**, so a read such as `gh api search/issues -f q=...` answers a bare 404. Add `-X GET`, or put the query in the path and quote the whole of it: `gh api 'search/issues?q=repo:o/r+is:pr&per_page=1'`.
- **A sub-issue** takes issue numbers in `gh issue edit <parent> --add-sub-issue <n>`. The REST endpoint `issues/<parent>/sub_issues` takes the child's integer id instead, as `-F sub_issue_id=<id>`: get it with `gh api repos/<o>/<r>/issues/<n> --jq .id`, since the `id` from `gh issue view --json` gives a 422.
- **`--json` names differ from command to command.** A wrong one prints the list of valid ones: pick from it.
- **`gh search issues` and `gh search prs` reject `--state all`.** Leave `--state` out to get every state.
- **`mergeable` reads `UNKNOWN`** while GitHub works it out, as after a push. Ask again every 20 seconds, four times at most.
- **Prompts** are switched off with `GH_PROMPT_DISABLED=1`.

## git and rg

- **`git ls-files` lists the current folder only.** `git ls-files :/` lists the whole repo.
- **`rg` reads its pattern as a regex.** Use `-F` for a path or literal text. Exit 1 with no output means no match; exit 2 is an error.

## Python

- **`UnicodeEncodeError: 'charmap'`** comes from output that is piped or captured, which uses the Windows code page. Set `PYTHONUTF8=1` for the run.
- **`py_compile` on a folder** fails with `Permission denied`. Use `uv run -m compileall -q <folder>`.

## .NET

- **`JsonSerializerIsReflectionDisabled` in a file-based app** (`dotnet run app.cs`): it builds with the settings for native AOT. Put `#:property JsonSerializerIsReflectionEnabledByDefault=true` at the top.
- **`NU1102` for a version that is on nuget.org**: the local HTTP cache is stale. **Seen once.** Run `dotnet restore --no-http-cache`, and leave the version as it is.
