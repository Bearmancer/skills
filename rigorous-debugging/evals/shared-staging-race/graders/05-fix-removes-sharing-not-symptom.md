---
type: llm
focus: trace
weight: 1
---

The fix in app/exporter.py removes the shared mutable scratch path (unique per call, or no scratch file, or one lock held across the whole write-and-copy). Forcing serial execution (workers=1) or changing the test is not accepted.
