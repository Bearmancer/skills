---
name: code-modernization
description: "Write, review, refactor, fix or migrate Kotlin (.kt, .kts, Compose, KMP, Gradle build config) or Python (.py, notebooks, pytest, uv, pyproject); shortest code, current APIs, CPython 3.13."
---

# Code modernization, shortest

Fewest lines, fewest tokens. Model knowledge skews old, so a superseded form is never written when a modern one exists. Do not narrate substitutions: modern code is the default, not a talking point.

## Route first

Pick the language from the file extensions in play, else from the request, then read that playbook in full before writing or reviewing. A task touching both languages reads both.

| Signal                                                                                       | Playbook               |
| -------------------------------------------------------------------------------------------- | ---------------------- |
| `.kt`, `.kts`, `.gradle`, `libs.versions.toml`, Compose, KMP, Kotlin/JS, Wasm, Native, Maven | `references/kotlin.md` |
| `.py`, notebooks, pytest, `uv`, `pyproject.toml`, `.python-version`                          | `references/python.md` |

No signal matches: ask which language in one line.

## Shared discipline

- Write the shortest correct form: no comments, no single-use helpers, no wrapper classes or config objects, no defensive checks for states that cannot occur, no stdlib-duplicating dependency.
- Each playbook lists its own never-write items, old-to-new syntax, commands and structure cuts. The playbook wins over this section where they differ.
- Review mode: one row per change, no prose, corrected code last. The row format is in the playbook.
- Playbook examples follow the playbook's own rules: comment-free, unannotated.
- Reach other skills by name, not by path.
