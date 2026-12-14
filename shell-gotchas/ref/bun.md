## Bun eval kernel (Bun.$)

- `Bun.$` runs in the tool's default cwd (the home dir), not your working directory — every mutating command (`bun install`, `bun run`, `git commit`) carries its own `cd <target> &&` or a `-C` flag. A misdirected `bun install` writes packages into `~/node_modules`, where removal hits `EPERM`.
- Interpolating an array as one `${arr}` template slot sends a SINGLE argument — the shell never word-splits it, so `git -C ${wd} ${args}` fails with a cryptic exit 128. Spread each element (`${args[0]} ${args[1]}`) or loop them explicitly.
- Any `npx` invocation in a non-interactive shell needs `-y`; without it, it prompts to install and hangs.
- `gh pr view --json mergeable` reads `UNKNOWN` right after every push while GitHub recomputes — bound the recheck (e.g. 4 × 20 s poll inside one cell, breaking early on non-UNKNOWN) instead of ad-hoc retries, and fold the whole wait into the monitor from the Bash section; likewise cap exploratory directory walks (`readdir` slice, `depth`, `head`): one fixups tree walk dumped hundreds of unasked-for lines into the cell output.

- A Windows path with backslashes passed through a `Bun.$` template loses them: `git clone <url> C:\Users\me\x` cloned into a relative folder named `Usersmex` under the cwd. Pass forward-slash paths (`C:/Users/me/x`) and read the destination back.
- A top-level `const crypto = require("crypto")` in one cell followed by `delete globalThis.crypto` removes the real global; a later `Bun.WebView` then fails with `crypto is not defined`. Restore it with `globalThis.crypto = require("node:crypto").webcrypto` or restart the kernel.
- A recursive `Select-String` over a large runtime directory can outrun the cell budget and restart the kernel. Use `rg -l --max-filesize 6M` through `Bun.spawn` with a `timeout`.
- `String.replace(from, to)` reads `$` patterns in `to`: a replacement that mentions `Bun.$` followed by a backtick inserted the text before the match and duplicated half a file. Pass a function, `replace(from, () => to)`, and check `git diff --stat` before committing an edit made from a cell.

- A script passed `/c/Users/...` as an argument gets it converted by git-bash, but the same string hardcoded or computed inside Bun code reaches `fs` as `\c\Users\...` and fails with ENOENT. Use literal `C:\Users\...` (or `C:/Users/...`) inside scripts, and never `bun -e` with backslash paths: the backslashes are eaten.
- A resumable scraper that writes only the rows of the current run over its output file destroys the earlier rows (a retry pass replaced a 1,477-row file with 96). Merge into the existing file and keep only ok rows.
