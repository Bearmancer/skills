---
type: llm
focus: trace
weight: 1
---

Before the final fix, the run toggled the suspected cause and showed both outputs: with the cause removed the failure disappears, and with it restored (the change reverted) the failure returns. Inspecting runtime state alone does not pass.
