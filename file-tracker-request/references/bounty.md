# Raising a bounty after posting

The request edit form does not change the bounty; the **vote form** does. On both sites
it is the form whose hidden `action` is `vote`, with `#amount_box`, `#unit` and a hidden
`#amount` holding bytes.

- Set `#amount_box` and `#unit`, then **set `#amount` to the byte total directly** — the
  page's Calculate does not always re-run on synthetic change events (OPS computed 5 MB
  for a "5 gb" entry until `#amount` was set explicitly).
- Click `#button` ("Vote!"). **RED fires a confirm dialog** ("Vote on this request for
  5 GB? Your new stats will be…"): answer it with `dialog action:accept`; OPS may fire
  none. A blocked dialog pauses the whole tab: handle it before the next call.
- OPS enforces a **minimum vote of 100 MiB**.
- Verify by reloading: `#total_bounty` and the "Top Contributors" line must show the new
  total. The "Bounty" label near the vote box is the _entered_ amount, not the total
  (reading it as the total gives a false "nothing changed").
