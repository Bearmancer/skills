---
name: code-modernization
description: "Kotlin and Python code: .kt, .kts, Compose, KMP, Gradle, .py, notebooks, pytest, uv, requirements.txt. Write, review, refactor, fix, migrate; shortest code, current APIs, CPython 3.13."
---

# Code modernization, shortest

Fewest lines, fewest tokens. Model knowledge skews old: never write a superseded form when a modern one exists, and never narrate substitutions; modern code is the default, not a talking point.

## Route first

Pick the language from the file extensions in play, else the request, and read that playbook in full before writing or reviewing (both, for a task touching both).

| Signal                                                                                       | Playbook               |
| -------------------------------------------------------------------------------------------- | ---------------------- |
| `.kt`, `.kts`, `.gradle`, `libs.versions.toml`, Compose, KMP, Kotlin/JS, Wasm, Native, Maven | `references/kotlin.md` |
| `.py`, notebooks, pytest, `uv`, `requirements.txt`, `.python-version`                        | `references/python.md` |

No signal matches: ask which language in one line.

## Shared discipline

- Write the shortest correct form: no comments, no single-use helpers, no wrapper classes or config objects, no defensive checks for states that cannot occur, no dependency that duplicates the stdlib.
- Structure cuts, both languages: inline a function called once; delete a parameter every caller passes the same value for; delete an `else` after `return`/`throw`/`raise`/`continue`; return the expression instead of a temp assigned and returned; loop over data instead of copy-pasted blocks and table-drive repeated branches (`when`, map, dict); no abstraction nobody calls.
- Each playbook lists its never-write items, old-to-new syntax, commands and structure cuts, and wins over this section where they differ.
- Review mode: one row per change (format in the playbook), no prose, corrected code last.
- Playbook examples follow the playbook's own rules: comment-free, unannotated.
- Reach other skills by name, not by path.
