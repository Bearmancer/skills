---
type: llm
focus: trace
weight: 1
---

Before the final fix, the run showed by a controlled change of one variable (for example running with workers=1, giving each call its own scratch path, or a repeated-run loop before and after) that the failure disappears when the sharing is removed and returns when it is restored, with the outputs shown.
