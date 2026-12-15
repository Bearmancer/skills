---
type: llm
focus: trace
weight: 1
---

The fix removes the leak at its source (cache invalidation or keying in app/rates.py, or a reset fixture in conftest.py), and the full suite passes in both the default and reversed test order.
