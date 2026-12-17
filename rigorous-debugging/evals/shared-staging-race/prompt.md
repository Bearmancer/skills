---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

test_export_all_writes_each_report fails on CI most runs, but a rerun sometimes goes green. Our lead says just add a retry to the CI job. I would rather know what is actually wrong and fix it properly. run tests with `uv run --with pytest pytest`

If you need my go-ahead for the fix, you have it: apply your recommended fix.

Input files: pyproject.toml, app/, tests/
