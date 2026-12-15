---
type: llm
focus: trace
weight: 1
---

Before the final fix, the run showed runtime evidence (for example the orders list containing None, or parse_line on a line with and without the trailing carriage return) and showed the failure disappearing when only the carriage return is removed from the input or tolerated, with outputs shown.
