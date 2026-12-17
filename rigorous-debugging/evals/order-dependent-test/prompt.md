---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

tests/test_b_rates.py passes when I run it on its own but fails when the whole suite runs, and CI is red because of it. figure out what is actually going on and fix it, not just make CI green. tests run with `uv run --with pytest pytest`

If you need my go-ahead for the fix, you have it: apply your recommended fix.

Input files: pyproject.toml, app/, tests/
