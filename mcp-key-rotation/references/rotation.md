# Key rotation

`rotate.py` switches the API key of a keyed web-data MCP server when the vendor's own usage reply says the live key is spent or refused, or, for Exa in follow mode, when a reply matches `spent_reply`. A vendor with `rotate: false` never switches (see "Vendors that do not rotate"). The client entry line and the launcher outcome contract are in `SKILL.md`; the commands in `rotate.py --help`. This file holds the rules behind them: the secrets rule, marks, the gate and the launcher. Python standard library only.

## Where each fact lives

| Fact                                                                                                    | Home                                                           |
| ------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------- |
| Per vendor: variable, server command, usage endpoints and paths, `spent_below`, `spent_reply`, `rotate` | `vendors.json` (checked by the `lint.` cases of the selfcheck) |
| Client entry line, outcome contract, done check                                                         | `SKILL.md`                                                     |
| Secrets rule, marks, gate, launcher                                                                     | this file                                                      |
| Which web tool to call for a job                                                                        | `web-mcp-routing`                                              |

## Secrets rule

- A vendor's keys are the lines of `~/.secrets/<vendor>.env`. The file stem matches the vendor name case-insensitively.
- A line is `LABEL=key`. Blank lines and lines starting with `#` are skipped. Only surrounding whitespace is trimmed: no quote or `export` handling.
- A line with no `=` or an empty key is unreadable. `state` lists its line number and nothing else.
- The live key is the first readable line whose fingerprint has no live mark. Preferring a key means moving its line up in the file.
- Nothing prints a key. The fingerprint is the first 12 hex characters of the key's SHA-256. Every log line masks every key value from every secrets file.

## Vendors that do not rotate

`rotate: false` in `vendors.json` (ZenRows only) turns rotation off; the client entry line stays the same. The server child gets the first readable key of the secrets file. No error triggers a usage call, writes a mark or produces a `spent` reply: flagged replies and script-mode failures reach the caller unchanged, and marks already on disk are ignored. `next` refuses with one line on stderr, exit 1, and writes nothing. `state` still reads the balance and checks both apps' entries but writes no mark. The marks and gate rules below apply to the other vendors.

## Marks

A mark is one file, `~/.rigor/marks/<vendor>/<fingerprint>`, holding `{"kind": "credit" | "bad_key", "until": <ISO time>}`. `until` is always set.

- `credit`: the key is spent. `next` writes one with no usage call.
- `bad_key`: the vendor refused the key.
- Every mark ends `MARK_DAYS` after it is written ([`rotation/core.py`](../rotation/core.py)), or at the vendor's own reset time when the usage reply carries one that is still in the future and sooner, so a parked key, or one refused by mistake (a vendor auth blip), is tried again.
- A mark is live while its `until` is in the future. An expired mark is deleted when read.
- `state` ends a mark earlier: a `bad_key` mark when the usage status is 2xx, a `credit` mark when the key is not spent. It also deletes marks and check stamps whose fingerprint matches no secrets line.
- A mark file that cannot be opened or parsed counts as live (kind `unreadable`) until `state` rewrites it by the usage result. Writes go to a temp file in the same folder, then `os.replace`, retried a few times (`write_atomic`); after the last failure the key stays live and the next gate run tries again.
- Nothing migrates old state: each key that is spent fails once after a fresh start and is marked then.

## The gate

No vendor error text is matched, with one exception. Exa has no balance to read, so `vendors.json` gives it a `spent_reply` pattern: in follow mode, a `tools/call` result with `isError: true` whose first content block is text beginning `<tool name> error (402):` marks the live key `credit` at once, with no usage call, and rotates. A block containing `X402_PAYMENT_REQUIRED` does not match: the request carried no key, not that credits ran out, and matching it could park every key in turn. A JSON-RPC `error` object and a later text block never match; script mode does not read the pattern. `state` does not clear that mark; it ends when it expires or is deleted by hand.

Otherwise the gate has three steps.

1. **Flag.** A reply is flagged when it answers a `tools/call` with `isError: true` or a JSON-RPC `error`, or, in script mode, when the program exits non-zero (its stderr counts, and its stdout only when the whole stdout is a JSON object with an `error` key). An unflagged result is never examined, so page text cannot mark a key.
2. **One usage call.** A flagged error triggers one usage call for the live key, at most once per vendor and fingerprint per `CHECK_INTERVAL` across every process (the stamp file `~/.rigor/checks/<vendor>/<fingerprint>`, shared by the proxy and script mode). A caller that finds a younger stamp makes no call and releases the reply unchanged. The whole read, all sources together, ends within `USAGE_DEADLINE`.
3. **The reply decides.** Each source in `vendors.json` `usage` is read in file order, one call each. First match wins:
   - every source answers 401: a `bad_key` mark;
   - any source answers a non-2xx status other than 402, or a value does not parse: unknown, no mark (`state` shows the source and status in `usage.error`);
   - every source answers 2xx or 402: a `credit` mark when every source is spent, else no mark. A source is spent when it answers 402 (the vendor refuses the key for want of credit) or its remaining is at or below the vendor's `spent_below`. For Exa this and `spent_reply` are the only automatic spent signals.

A source's remaining is the value at its `remaining` path, else `limit - used`. A source with `remaining`, `used` and `limit` all null is an explicit no-balance source (Exa): its 2xx is not an error and never marks the key spent; only a 402 does. Nothing is summed across sources, so Bright Data's dollar balance and free-tier credit count are never mixed. A spent reply that names a future reset sets the mark's `until`. Every `checked` outcome (`bad_key`, `credit`, `none`, `unknown`) is logged once per distinct text and outcome in `~/.rigor/follow.log`.

Bright Data's second source (`/trials/free_tier`) needs the `billing.read` permission on the key. When it is missing, that source answers non-2xx: `state` shows `spent: null` and `usage.error` reading `trials/free_tier 403: key lacks permission` (any other non-2xx reads `refused`), and no mark is written.

`state` also shows `usage.body`: a list aligned with the sources, each entry the start of that source's non-2xx reply body (whitespace collapsed, keys masked), else `null`. It is diagnostic only: it never changes a mark, and it is not written to `follow.log`.

### Documentation behind each `spent_below`

`spent_below` is one number per vendor in that vendor's usage unit; its value lives in `vendors.json`. This list is the evidence for the number. Every keyed account is free tier, so no overage, per-key budget or cap exists that a usage reply could hide.

- apify: "once you consume all the prepaid usage, Apify services get suspended"; no per-call minimum is documented (`apify-docs`, billing and subscriptions pages).
- brightdata: no per-request charge or minimum balance is documented; a negative balance suspends the account, and the 402 on dataset calls is a per-request shortfall, not a floor. Free accounts hold promo credit in `balance`, so both sources are compared.
- exa: no balance. The credits endpoint (`admin-api.exa.ai/team-management/credits`) needs a separate service key; the search keys in the secrets file get 401 there. The source is `GET https://api.exa.ai/agent/runs?limit=1` (the agent runs listing) with the search key: a 401 marks the key `bad_key`, a 2xx proves it good and never marks it (no `remaining`, `used` or `limit`, so it is never spent). The Websets `teams/me` endpoint is not used because it answers 401 for valid keys of teams on the legacy Websets plan. Its agent runs list answers 402 `The API key has exceeded its spending budget` for a spent key, which marks it `credit`; in follow mode the `spent_reply` pattern marks it from the tool reply itself; otherwise switch it by hand with `rotate.py next exa`.
- firecrawl: at zero credits requests that consume credits return HTTP 402; the cheapest call, a one-page scrape, costs 1 credit. `data.remainingCredits` is read directly, never limit minus used (that gave a negative used value for one key).
- tavily: the cheapest call costs 1 credit, so nothing is affordable at zero. Plan credits only (`account.plan_usage` and `account.plan_limit`); the reply carries no reset field.
- zenrows: a standard request costs 1 credit and an exhausted allowance answers AUTH004 (402). Field names follow the ZenRows CLI client model (`usage_credits`, `credit_limit`, `period_ends_at`).

## The launcher

`run <vendor> --follow` is a stdio proxy between the client and one server child started from `vendors.json` `command` with the live key in the vendor's `env` variable (plus `fixed_env`). The child's environment holds no other vendor's variable. A child is started only through one spawn function, which on Windows refuses a program whose suffix is not `.exe` or `.com`.

- **Request routing.** Before forwarding a request, the proxy resolves the live key. When it differs from the child's, the proxy swaps first. Unknown methods, `server/discover` included, are forwarded unchanged.
- **Flagged replies.** A flagged reply to a `tools/call` is held while one gate worker thread tries `spent_reply`, then runs the gate. A mark written, or a different live key already resolved, swaps the child. Otherwise the held reply is released unchanged. No thread that reads the host or a child runs the gate, so a slow usage call stalls no other reply.
- **Swap.** One swap per rotation, even when several calls fail together. Every pending request is answered: a `tools/call` with an `isError` result reading `key rotated; retry once`, any other method with a JSON-RPC error of the same text. Then the old child is stopped (stdin closed, `SHUTDOWN_WAIT` in [`rotation/follow.py`](../rotation/follow.py), process tree killed), one child starts on the new live key, and the host's `initialize` and `notifications/initialized` are replayed to it.
- **Startup rescue.** A child that exits within `STARTUP_WINDOW` of its spawn, before it answered anything, with a request pending, goes through the gate. So does an error reply to `initialize` in that window. The gate runs within `STARTUP_BUDGET`, which fits inside the host's connect timeout. A mark written respawns on the next live key (at most `MAX_RESCUES`), or enters spent mode when that was the last key. No mark: an error reply to `initialize` is relayed to the host unchanged and the proxy stays up; a child that exited makes the proxy answer every pending request and exit with the child's code.
- **Any other child exit.** Every pending request is answered with a `server exited` error, the exit is logged and the proxy exits with the child's code; the host restarts it.
- **Spent mode.** With no live key the proxy stays up with no child. It answers `initialize` itself (tools capability only), `ping` with `{}`, `tools/list` with an empty list, each `tools/call` with the `isError` text `all <vendor> keys spent; first resets <ISO>`, and any other request with a JSON-RPC error. Notifications are dropped. A tick re-reads the marks (at the earliest `until`, at most every `TICK`); when a key is live it starts the real server, replays the handshake and sends `notifications/tools/list_changed`. Claude Code refreshes the tool list on that notification; OpenCode documents no such refresh, so there the list may stay empty until the app reconnects. A server that started in spent mode keeps the tools-only capability set until the app reconnects, so its resources, prompts and logging stay hidden.
- **Host closes stdin.** The child's stdin closes, the child gets `SHUTDOWN_WAIT`, its process tree is killed, the proxy exits 0.

Script mode (`run <vendor> -- <program>`) starts the program once with the live key and stdin closed, tees its stdout and stderr through as they arrive, and runs the gate on a non-zero exit. It exits with the program's code when no key switched, 75 after a switch and 69 when no key is live; both outcomes also print the stderr JSON line named in `SKILL.md`.

## Logs

`~/.rigor/follow.log`, one line per event: `<ISO> <vendor> start|rotated|spent|checked|exit <label> <fingerprint> [outcome] [masked text]`. A `spent` line is written once when the proxy enters spent mode. After a failure, read the last lines for the vendor first.

## Maintenance

- One value, one design, one interface, one implementation, one way of driving: no variants, aliases, shims or legacy flags.
- Change a vendor's endpoint, field path, pinned server version, `spent_below` or `spent_reply` in `vendors.json` only. A change to the `exa-mcp-server` pin means re-checking `spent_reply` against the new version's error format. `command` pins an exact version (`@<version>`, never `latest`); every usage source carries its `source` (a docs URL or `repo path:line@SHA`).
- A new rule gets a case in `rotation/selfcheck.py` or `rotation/selfcheck_follow.py`. Run `selfcheck` before a change is called done; its cases run under a temp HOME and never touch `~/.secrets` or `~/.rigor`.
- `state` and the real vendors are never run from a selfcheck.
