---
name: code-modernization
description: "Write, review, refactor, fix or migrate Kotlin and Python: .kt, .kts, Compose, KMP, Gradle, .py, notebooks, pytest, uv, requirements.txt. Shortest code, current APIs, CPython 3.13."
---

# Code modernization, shortest

Write the **shortest current form**: the fewest lines and tokens that are correct, in the newest syntax the project's version has. What you remember of both languages skews old, so let the playbook, the compiler and the scan decide what is current. Modern code is the default, so write it without narrating the substitutions.

## 1. Pick the playbook

Go by the file extensions in play, else by the request. Read the playbook in full before you write or review, and both for a task that touches both. When nothing matches, ask which language in one line.

| Signal                                                                         | Playbook                                                                                                       |
| ------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------- |
| `.kt`, `.kts`, Compose                                                         | [kotlin.md](references/kotlin.md)                                                                              |
| Gradle, `libs.versions.toml`, Maven, multiplatform, Kotlin/JS, Wasm, or Native | [kotlin.md](references/kotlin.md), then [kotlin-build.md](references/kotlin-build.md)                          |
| `.py`, notebooks, pytest, `uv`, `requirements.txt`, `.python-version`          | [python.md](references/python.md)                                                                              |

## 2. Write

These rules hold for both languages. A playbook wins where it differs.

- Leave out comments, wrapper classes, config objects, abstractions nobody calls, checks for states that cannot occur, and any dependency that repeats the standard library.
- Inline a function that is called once.
- Delete a parameter that every caller passes the same value for.
- Delete an `else` after `return`, `throw`, `raise` or `continue`.
- Return the expression, not a temporary that holds it.
- Turn copied blocks into a loop over data, and repeated branches into a table (`when`, a map, a dict).

## 3. Check

Run the playbook's check on what you wrote. Done when it is clean, or when each finding left has its reason in the report.

## 4. Report

In a review, give one row for each change, then the corrected code last, and no prose:

```
path:line  `old`  ->  `new`
```

Order the rows by weight: does not compile, then deprecated, then superseded. When the reason is not plain from the two forms, put it in the `new` cell.
