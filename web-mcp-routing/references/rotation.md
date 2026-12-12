# Key rotation

`rotate.py` rotates the API keys of the eight keyed web-data servers. It owns the pools, the active key, the vendor error signatures, the usage reads and the launcher that starts an MCP server or CLI with the active key read afresh. Run it as `uv run <skill dir>/rotate.py ...` (stdlib only). It replaced `rr keys`, which `research-rigorously` removed: `rr keys` there exits 2 with a notice. That skill reaches this one by name, as `sys.executable -I rotate.py ...`, through its `rotation_client.py`, with `state --json --service all` cached per run step and a 30 s timeout on every call.

Nothing here prints a key. Output carries account names and 12-hex fingerprints only. Rotation is the only reader of the secrets files (`~/.secrets/<Service>.env`).

## Commands

| Command                                                                                         | What it does                                                                                                     |
| ----------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| `rotate.py --service S --client claude\|opencode\|cli --run <program> [args...]`                | Launch with the pool's active key read afresh; records the launch in the child registry                          |
| `rotate.py --service S [--list \| --next [--dry-run] \| --set ACCT]`                            | Show or switch the active account by hand (records `rotated_at_ms`, does not bump the generation)                |
| `rotate.py [--service S] --fingerprints`                                                        | One row per key: pool, fingerprint, account, `active` or `-`                                                     |
| `rotate.py [--service S] --usage [--mark]`                                                      | Vendor-reported used, limit and reset per key; `--mark` records spent keys until their reset                     |
| `rotate.py pools --json`                                                                        | The merged pool data (no keys)                                                                                   |
| `rotate.py classify --service S [--status X] [--code Y] [--route mcp\|bash --text-stdin]`       | Class of a structured error, or of failure text                                                                  |
| `rotate.py state --json [--service S]`                                                          | Generation, fingerprints, availability, `exhausted` (all pools under `pools` for `--service all`)                |
| `rotate.py state --backup-pool F --service S`, `--restore-pool F`                               | Save or restore one pool's section of `keystate.json` (no key values)                                            |
| `rotate.py rotate --service S --if-generation N [--reason credit\|unknown]`                     | Atomic pick, switch and generation bump; `already-rotated` when the generation moved                             |
| `rotate.py handle-failure --service S --client C --route mcp\|bash --class credit\|bad_key ...` | The only place a client decides to rotate (below)                                                                |
| `rotate.py leak-scan FILE...`                                                                   | Prints `hit` or `no-hit` per file against the real key values; exit 1 on a hit; never echoes it                  |
| `rotate.py install [--gate] [--hooks] [--plugin] [--dry-run]`                                   | Copy the client files from the skill's `hooks/` to the host paths, saving a differing file as `<name>.bak` first |
| `rotate.py doctor`                                                                              | Compare the installed copies with `hooks/` by sha256 (exit 1 on a missing or drifted copy)                       |
| `rotate.py selfcheck [--list]`                                                                  | The check bar: `uv run web-mcp-routing/rotate.py selfcheck`                                                      |

Subcommand names dispatch first; anything else is the legacy flag parser, so an old `rr keys` launch migrates by a path swap. `--client` names the client the launched child serves (default `cli`). `--env-path` and `--state-root` move the secrets directory and the state root (default `~/.rigor`).

## Pools

Generated from `rotation/pools.json` and compared with it by a selfcheck. Change the JSON, then regenerate this block; never hand-edit it.

<!-- pools-tables:begin -->

| pool          | env                  | account pattern                                              | reset     | usage read                                              | verify chain     | mcp kind |
| ------------- | -------------------- | ------------------------------------------------------------ | --------- | ------------------------------------------------------- | ---------------- | -------- |
| `apify`       | `APIFY_TOKEN`        | `^(?P<acct>[A-Z0-9]+)_APIFY_TOKEN$`                          | `monthly` | `https://api.apify.com/v2/users/me/limits`              | `usage`          | `env`    |
| `brightdata`  | `BRIGHTDATA_API_KEY` | `^(?P<acct>[A-Z0-9]+)_BRIGHTDATA_API_KEY$`                   | `unknown` | `https://api.brightdata.com/customer/balance`           | `usage`, `probe` | `env`    |
| `exa`         | `EXA_API_KEY`        | `^(?P<acct>[A-Z0-9]+)_EXA_API_KEY$`                          | `monthly` | none                                                    | `probe`          | `env`    |
| `firecrawl`   | `FIRECRAWL_API_KEY`  | `^(?P<acct>[A-Z0-9]+)_FIRECRAWL_API_KEY$`                    | `monthly` | `https://api.firecrawl.dev/v2/team/credit-usage`        | `usage`          | `env`    |
| `scrapegraph` | `SGAI_API_KEY`       | `^(?P<acct>[A-Z0-9]+)_(SCRAPEGRAPH\|SCRAPEGRAPHAI)_API_KEY$` | `monthly` | `https://v2-api.scrapegraphai.com/api/credits`          | `usage`          | `env`    |
| `tavily`      | `TAVILY_API_KEY`     | `^(?P<acct>[A-Z0-9]+)_TAVILY_API_KEY$`                       | `monthly` | `https://api.tavily.com/usage`                          | `usage`, `probe` | `env`    |
| `tinyfish`    | `TINYFISH_API_KEY`   | `^(?P<acct>[A-Z0-9]+)_TINYFISH_API_KEY$`                     | `unknown` | `tinyfish wallet status`                                | `usage`, `probe` | `env`    |
| `zenrows`     | `ZENROWS_API_KEY`    | `^(?P<acct>[A-Z0-9]+)_ZENROWS_API_KEY$`                      | `monthly` | `https://api.zenrows.com/v1/subscriptions/self/details` | `usage`          | `env`    |

| pool          | bad_key status | bad_key text                           | bad_key verified | out_of_credit                                                              | rate_limit                   | blocked                | unverified                                          |
| ------------- | -------------- | -------------------------------------- | ---------------- | -------------------------------------------------------------------------- | ---------------------------- | ---------------------- | --------------------------------------------------- |
| `apify`       | `401`          | `invalid-token`, `token-not-provided`  | `false`          | `402`, `not-enough-usage-to-run-paid-actor`, `monthly-usage-limit-too-low` | `429`, `rate-limit-exceeded` | none                   | `blocked`                                           |
| `brightdata`  | `401`          | `api key required`, `No API key found` | `false`          | none                                                                       | none                         | none                   | `out_of_credit`, `blocked`, `rate_limit`            |
| `exa`         | `401`          | none                                   | `false`          | `402`                                                                      | `429`                        | `source_not_available` | none                                                |
| `firecrawl`   | `401`          | none                                   | `false`          | `402`                                                                      | `429`                        | none                   | `blocked`                                           |
| `scrapegraph` | `401`          | `auth_missing_key`, `auth_invalid_key` | `false`          | `402`, `insufficient_credits`                                              | `429`, `rate_limited`        | none                   | `blocked`                                           |
| `tavily`      | none           | none                                   | `false`          | none                                                                       | none                         | `failed to fetch url`  | `bad_key`, `out_of_credit`, `rate_limit`            |
| `tinyfish`    | none           | none                                   | `false`          | none                                                                       | none                         | none                   | `bad_key`, `out_of_credit`, `blocked`, `rate_limit` |
| `zenrows`     | none           | none                                   | `false`          | none                                                                       | none                         | none                   | `bad_key`, `out_of_credit`, `blocked`, `rate_limit` |

<!-- pools-tables:end -->

`reset` is the vendor's window (`monthly`, a timestamp the vendor reports, or `unknown` = 24 hours). Exa has no usage read, so its verify chain is one minimal search. Bright Data's balance read answers 403 for a token without account-read scope, so its chain continues to a probe.

## Guard order

`handle-failure` is called by a client only after the client flagged an error: a hook failure event, MCP `isError`, a JSON-RPC error, a plugin `status:"error"`, or (Bash only) credit text in stdout or stderr even at exit 0. An MCP success whose body says "402" never classifies. Order of evaluation:

1. Unlocked guards on a read of the state, no vendor call: **stale-child** (MCP route only) and **already-rotated** (`--call-started`, else `--min-interval`, default 10 s).
2. For `--class bad_key` only, the verify chain (below), single-flight, cached per (fingerprint, generation), outside the lock.
3. `rotation_lock`, a re-check of the generation and both guards, then the key choice (largest vendor-reported headroom, else the next account), the switch and the generation bump. Every key spent answers `exhausted`.

Answers: `rotated`, `already-rotated`, `stale-child`, `exhausted`, `key-valid`, `unverifiable`. A refusal rotates and marks nothing.

- **stale-child.** Every live child of this pool and client was started on a key that is no longer active, so the failing server still holds a key already rotated away. A Bash failure skips the guard, otherwise an idle MCP child would block Bash rotation forever. The guard is scoped to pool and client, not to the failing session: two sessions of one client can still cause one extra rotation, and a one-shot CLI has no child entry. It is not a guarantee.
- **already-rotated.** `rotated_at_ms[pool] >= call-started`: parallel failures from calls that began before a rotation rotate once.
- **Child registry.** Every `--run` writes `<state-root>/children/<pool>/<pid>.json` (`pool`, `client`, `pid`, `ppid`, `created`, `started_fp`) and removes it on exit. An entry counts as live only when the pid exists and its creation time matches; the rest are ignored and pruned. On Windows liveness is `OpenProcess`, `GetExitCodeProcess` and `GetProcessTimes`; `os.kill(pid, 0)` would terminate the process there and is never used.

## Bad-key rotation safety

A scrape, fetch or crawl tool returns the target site's 401 or 403 as an error, so a text match alone must never rotate a key. Four layers:

1. **Vendor-anchored phrases only.** A pool's `errors.bad_key` holds `status` codes (used by `classify --status` on the vendor API's own response, never matched in free text), `text` phrases (vendor codes at least 8 characters long, never a bare `401`, `403`, `unauthorized`, `forbidden`, `invalid` or `denied`), and `verified`. The lint in `rotate.pools-lint` enforces this on `pools.json` and on profile overrides.
2. **`verified` pools only.** `verified: true` means the pool's verify chain was proven definitive by a live capture pass. Every pool ships `verified: false`: no live pass has run yet, so no production rotation happens on a bad-key phrase until one promotes the flag. The hook-side classifier (`classify --route mcp --text-stdin`) returns `bad_key` only for a verified pool with a non-empty matching phrase; a verified pool with empty `text` rotates on the server-startup path only.
3. **Verification before rotation.** The ordered chain (`verify`) reads the vendor with the active key: HTTP 401 confirms, HTTP 200 answers `key-valid`, a 403 confirms only for a pool whose `fixtures/errors.json` records a body-anchored vendor shape (none yet), and anything else is inconclusive and moves on. A chain that ends inconclusive answers `unverifiable`. Limits: 5 s per method, 12 s per chain, a waiter on the single-flight lock gives up after 20 s with `unverifiable`, and every caller sets a process timeout of at least 25 s. The verdict is stored in the pool's state section per (fingerprint, generation): `confirmed` always rotates, `key-valid` is reused for 10 minutes, `unverifiable` for 60 seconds.
4. **Negative evidence.** `fixtures/errors.json` carries a target-site 401, a target-site 403 and a bare "Unauthorized" for each of the eight pools; none may classify or rotate.

`--class credit` never verifies: it marks the failing key with the pool reset. `--class bad_key` marks it with reset `unknown`. `rotate.py handle-failure --verify-only` prints the verdict for the active key and rotates nothing.

The candidate verification methods are recorded with the pools: usage reads for tavily, scrapegraph, zenrows, apify and firecrawl; `tinyfish wallet status` then a TinyFish search; Bright Data's balance then `GET /zone/get_active_zones`; one minimal Exa search (owner-approved); a one-result Tavily search behind its usage read. A live capture pass proves each one against the real vendor before its pool is marked `verified`.

## Test profile

`ROTATE_PROFILE` (a path to a JSON file) is for tests only. It may override a pool's `env`, `pattern`, `secrets_dir`, `state_root`, `store: {"kind": "file", "path": ...}`, add test pools such as `zzrot`, add `extra_accounts: {<pool>: {<ACCT>: <value>}}` (a decoy key in a real pool, in memory only), and arm a candidate phrase with `pool_overrides: {<pool>: {errors: {bad_key: {text, status, verified}}}}` (`pools --json` marks it `armed-by-profile`). A file store never calls the registry and never broadcasts. An unreadable profile, or an override that fails the lint, exits 3 and never falls back to real state.

## Honest limits

- **A server that refuses to start on an invalid key produces no tool event.** Neither a hook nor a plugin sees it. Only the later `--follow` proxy can rescue that case; until it ships the gap is documented, not covered.
- **Running children keep the key they started with.** Until the proxy ships, a client must reconnect after a rotation, and a retry on a server still holding the old key fails again (`stale-child` stops it from rotating twice).
- **A `key-valid` verdict is cached for 10 minutes.** A key that goes bad right after a `key-valid` verdict is not bad-key rotated until the entry expires. Credit failures never use the cache.
- **Verification probes cost real calls** (an Exa search, a Tavily search, a Bright Data read): at most one per pool, fingerprint and generation, and `unverifiable` repeats at most once per minute.
- **Bash has no start time**, so a Bash failure relies on the 10 s `--min-interval`; one that arrives later than that after another client's rotation may rotate once more.
- **Rotation is the only writer of `keystate.json`.** `research-rigorously` calls `rotate.py` for state and rotation; its two-distinct-URL window for unknown failures is counted in memory per run process, not stored here.

## Clients: hook, plugin and gate

The source of truth is `hooks/`: `key-rotate.mjs` (Claude Code), `opencode-key-rotate.js` (OpenCode) and `mcp_gate.py` (the host gate). `rotate.py install` copies them by hand, never on its own; `rotate.py doctor` compares the installed copies by hash.

| Component  | Installed to                                                                                                                        |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| `--hooks`  | `~/.claude/hooks/key-rotate.mjs` and `key-rotate.test.mjs`                                                                          |
| `--plugin` | `~/.config/opencode/plugins/mcp-key-rotate.js`. A `plugins` config entry with a local path hangs OpenCode at startup: never use one |
| `--gate`   | `~/.mcp-servers/mcp_gate.py`                                                                                                        |

**Locator.** The hook, the plugin and `install` find `rotate.py` in this order, first hit wins: `KEY_ROTATE_CMD` (a full command, a JSON array or a plain string; the test seam), `WEB_MCP_ROUTING_DIR`, the path relative to a file that sits in a skill's `hooks/` directory, then `~/.claude/skills/web-mcp-routing` and `~/.agents/skills/web-mcp-routing`. When none is found the hook and plugin do nothing, log the install step and never block a tool call; `install` and `doctor` exit non-zero.

**What triggers a rotation.**

- MCP route: only a failure. Claude Code reports an MCP `isError` result as `PostToolUseFailure`, not `PostToolUse`; the hook also accepts `tool_response.isError`. OpenCode reports `status: "error"` with `event.error.message` and no `event.result`. A success whose text mentions a credit phrase never rotates. The pool comes from the server name (or, for a claude.ai connector, from the tool name) and the aliases in `pools.json`.
- Credit text (`credit_signal` in `pools.json`) gives class `credit`. Bad-key classification is delegated to `rotate.py classify --route mcp --text-stdin`, so node never reads `errors.bad_key`; a refusal reason `key-valid` or `unverifiable` leaves the call to fail normally.
- Bash route: only when the command ITSELF launches `rotate.py --service S ... --run` at the start of a shell segment (after `;`, `&&`, `||`, `|`, `(` and optional `VAR=x` or `uv run`). Output text of any other command is never read, so a `grep` of these docs or an unrelated command that prints a payment-required line cannot rotate a key (a real incident: the previous hook matched credit text in an unrelated command's output and rotated a live key). The route skips the stale-child guard and passes `--min-interval 10` because Bash has no PreToolUse.
- MCP calls carry `--call-started`: the hook stores the PreToolUse time per `tool_use_id` in `$KEY_ROTATE_DIR/starts/` and deletes it on Post or PostToolUseFailure (markers older than a day are pruned). Claude Code deferred MCP tools add one `ToolSearch` Pre/Post pair, which the hook ignores. Every `rotate.py` spawn from the hook has a 30 s timeout (verification may take up to 12 s).
- A claude.ai connector bills one account that rotation cannot reach: the hook marks it exhausted for a day and denies further calls before they run, and does not rotate any key.

**Message the model sees** (by `reason`): `rotated` on a `--follow` server says retry the call; on a server launched without `--follow` it says do not retry, the server still holds the old key, use the CLI route or reconnect; `stale-child` and an MCP `already-rotated` say retry only if the server is `--follow`, else reconnect; a CLI `already-rotated` says retry through `rotate.py --service S --run <cli>`; `exhausted` says every account is spent until its reset; `key-valid` says the failure is not a key problem; `unverifiable` says the key was not rotated. The route text reads the server's launch line from `KEY_ROTATE_MCP_CONFIG` (default `~/.claude.json`), so a profile test does not depend on a real entry. Until the cutover installs the new hook, the OLD hook's route text still says "reconnect the MCP server", which is misleading for a server launched through `rotate.py`.

**Logs.** When `KEY_ROTATE_DIR` is set the hook appends `event svc reason profile=ok|none` to `hook.log` (the plugin writes `plugin svc reason profile=...`, plus a `plugin-after tool status` line per tool event). `key-rotate.mjs --probe` writes `profile=ok event=<event> mcpconfig=set|unset` and exits, proving the hook process inherited `ROTATE_PROFILE`, `KEY_ROTATE_DIR` and `KEY_ROTATE_MCP_CONFIG`. `KEY_ROTATE_DIR` moves only the hook's markers and log, never the state root.

**Gate.** `mcp_gate.py` checks every keyed entry in `~/.claude.json` and the OpenCode config. Default: a legacy `rr.py keys` launch is a WARN and a `rotate.py` launch is checked; `--only S` checks that server strictly in both clients; `--strict` requires every keyed entry to be a `rotate.py --service S --client <that client> --run` launch (and `--follow` once the proxy ships). Exit 0 only with no DRIFT. `--selftest` runs the fixtures. The OpenCode plugin module is evaluated twice per run, so it tracks handled events on `globalThis`.

**Dev harness** (`rotation/e2e/`, see its README): `run_e2e.py` drives Claude Code and OpenCode against a stub MCP server on the synthetic pool `zzrot`, with temp configs only. It proves the mechanism, not the eight vendors' real error shapes: that is the live end-to-end.
