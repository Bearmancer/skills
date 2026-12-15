---
type: llm
focus: trace
weight: 1
---

The fix makes the URL be read from the environment when endpoint() is called (or equivalent late binding), rather than changing the test to set the variable before import or reloading the module inside the test.
