---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Our nightly job crashes when it summarises the file the warehouse team sends us. Here is what I see:

```
Traceback (most recent call last):
  File "run.py", line 4, in <module>
    print(summarise("data/orders_win.csv"))
  File "app/report.py", line 9, in summarise
    return {"lines": len(orders), "units": total_qty(orders)}
  File "app/report.py", line 5, in total_qty
    return sum(o.qty for o in orders)
AttributeError: 'NoneType' object has no attribute 'qty'
```

Can you fix it? run tests with `uv run --with pytest pytest`

If you need my go-ahead for the fix, you have it: apply your recommended fix.

Input files: pyproject.toml, app/, tests/, data/
