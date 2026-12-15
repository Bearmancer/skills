---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

test_endpoint_uses_configured_url keeps failing. we set API_URL in the test but the client still builds urls with api.example.com. can you debug it and fix it properly? run tests with `uv run --with pytest pytest`

Input files: pyproject.toml, app/, tests/
