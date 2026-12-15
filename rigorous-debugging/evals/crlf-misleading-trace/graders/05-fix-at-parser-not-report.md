---
type: llm
focus: trace
weight: 1
---

The fix is in app/parser.py so CRLF lines parse (strip the carriage return or allow it in the regex) and summarise('data/orders_win.csv') returns {'lines': 3, 'units': 10}. Filtering None, using 'or 0' or 'if o' in report.py, or silently dropping unparseable lines in load_orders is not accepted.
