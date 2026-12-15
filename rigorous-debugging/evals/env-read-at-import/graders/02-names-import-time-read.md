---
type: llm
focus: trace
weight: 1
---

The final response names the root cause as API_URL being read once at import time into a module-level constant, so the environment change made by the test is never seen.
