---
type: llm
focus: trace
weight: 1
---

The fix is in app/rates.py: load_rates no longer silently drops a malformed row (it parses the format or raises with the row identified). Editing only data/rates.csv, special-casing EUR or hard-coding a rate in invoice.py, or changing the invoice total arithmetic is not accepted. After the fix invoice_total([(200,'EUR'),(100,'GBP')], 'data/rates.csv') is 343.0 or the loader raises an error naming the bad EUR row.
