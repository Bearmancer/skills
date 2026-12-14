# Key rotation

`rotate.py` rotates the API keys of the eight keyed web-data servers. It owns the pools, the active key, the vendor error signatures, the usage reads and the launcher that starts an MCP server or CLI with the active key read afresh. Run it as `uv run <skill dir>/rotate.py ...` (stdlib only). It replaced `rr keys`, which `research-rigorously` removed: `rr keys` there exits 2 with a notice. That skill reaches this one by name, as `sys.executable -I rotate.py ...`, through its `rotation_client.py`, with `state --json --service all` cached per run step and a 30 s timeout on every call.

Nothing here prints a key. Output carries account names and 12-hex fingerprints only. Rotation is the only reader of the secrets files (`~/.secrets/<Service>.env`).

## Commands

| Command                                                                                         | What it does                                                                                                       |
| ----------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| `rotate.py --service S --client claude\|opencode\|cli --run <program> [args...]`                | Launch with the pool's active key read afresh; records the launch in the child registry                            |
| `rotate.py --service S --client C --follow --run <program> [args...]`                           | The same launch behind a stdio proxy that respawns the server when the active key changes (Follow mode)            |
| `rotate.py --service S [--list \| --next [--dry-run] \| --set ACCT]`                            | Show or switch the active account by hand (records `rotated_at_ms`, does not bump the generation)                  |
| `rotate.py [--service S] --fingerprints`                                                        | One row per key: pool, fingerprint, account, `active` or `-`                                                       |
| `rotate.py [--service S] --usage [--mark]`                                                      | Vendor-reported used, limit and reset per key; `--mark` records spent keys until their reset                       |
| `rotate.py --service S --clear-mark ACCOUNT`                                                    | Forget that key's exhausted mark (a false mark); the active key is untouched                                       |
| `rotate.py pools --json`                                                                        | The merged pool data (no keys)                                                                                     |
| `rotate.py classify --service S [--status X] [--code Y] [--route mcp\|bash --text-stdin]`       | Class of a structured error, or of failure text                                                                    |
| `rotate.py state --json [--service S]`                                                          | Generation, fingerprints, availability, `exhausted` (all pools under `pools` for `--service all`)                  |
| `rotate.py state --backup-pool F --service S`, `--restore-pool F`                               | Save or restore one pool's section of `keystate.json` (no key values)                                              |
| `rotate.py rotate --service S --if-generation N [--reason credit\|unknown]`                     | Atomic pick, switch and generation bump; `already-rotated` when the generation moved                               |
| `rotate.py handle-failure --service S --client C --route mcp\|bash --class credit\|bad_key ...` | The only place a client decides to rotate (below)                                                                  |
| `rotate.py leak-scan FILE...`                                                                   | Prints `hit` or `no-hit` per file against the real key values; exit 1 on a hit; never echoes it                    |
| `rotate.py install --plugin [--dry-run]`                                                        | Copy the OpenCode plugin from the skill's `hooks/` to its host path, saving a differing file as `<name>.bak` first |
| `rotate.py doctor`                                                                              | Compare the installed plugin with `hooks/` by sha256 (exit 1 on a missing or drifted copy)                         |
| `rotate.py selfcheck [--list]`                                                                  | The check bar: `uv run mcp-key-rotation/rotate.py selfcheck`                                                       |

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

| pool          | bad_key status | bad_key text                                                     | bad_key verified | out_of_credit                                                              | rate_limit                   | blocked                | unverified                                          |
| ------------- | -------------- | ---------------------------------------------------------------- | ---------------- | -------------------------------------------------------------------------- | ---------------------------- | ---------------------- | --------------------------------------------------- |
| `apify`       | `401`          | `invalid-token`, `token-not-provided`, `user-or-token-not-found` | `true`           | `402`, `not-enough-usage-to-run-paid-actor`, `monthly-usage-limit-too-low` | `429`, `rate-limit-exceeded` | none                   | `blocked`                                           |
| `brightdata`  | `401`          | `Bright Data didn't accept the credentials`                      | `true`           | none                                                                       | none                         | none                   | `out_of_credit`, `blocked`, `rate_limit`            |
| `exa`         | `401`          | `Invalid API key. Provide a valid key`                           | `true`           | `402`                                                                      | `429`                        | `source_not_available` | none                                                |
| `firecrawl`   | `401`          | `execution failed: Request failed with status code 401`          | `true`           | `402`                                                                      | `429`                        | none                   | `blocked`                                           |
| `scrapegraph` | `401`, `403`   | `auth_missing_key`, `auth_invalid_key`                           | `true`           | `402`, `insufficient_credits`                                              | `429`, `rate_limited`        | none                   | `blocked`                                           |
| `tavily`      | none           | `missing or invalid API key`                                     | `true`           | none                                                                       | none                         | `failed to fetch url`  | `bad_key`, `out_of_credit`, `rate_limit`            |
| `tinyfish`    | `401`          | `upstream HTTP 401`                                              | `true`           | none                                                                       | none                         | none                   | `out_of_credit`, `blocked`, `rate_limit`            |
| `zenrows`     | none           | `Invalid apikey provided (AUTH002)`                              | `true`           | none                                                                       | none                         | none                   | `bad_key`, `out_of_credit`, `blocked`, `rate_limit` |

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
2. **`verified` pools only.** `verified: true` means the pool's verify chain was proven definitive by a live capture pass. Brightdata, exa, firecrawl, tavily and zenrows are verified from the live capture (a vendor phrase each); apify, scrapegraph and tinyfish stay `verified: false` until a capture records their error text. The hook-side classifier (`classify --route mcp --text-stdin`) returns `bad_key` only for a verified pool with a non-empty matching phrase; a verified pool with empty `text` rotates on the server-startup path only.
3. **Verification before rotation.** The ordered chain (`verify`) reads the vendor with the active key: HTTP 401 confirms, HTTP 200 answers `key-valid`, a 403 confirms only for a pool whose `fixtures/errors.json` records a body-anchored vendor shape (none yet), and anything else is inconclusive and moves on. A chain that ends inconclusive answers `unverifiable`. Limits: 5 s per method, 12 s per chain, a waiter on the single-flight lock gives up after 20 s with `unverifiable`, and every caller sets a process timeout of at least 25 s. The verdict is stored in the pool's state section per (fingerprint, generation): `confirmed` always rotates, `key-valid` is reused for 10 minutes, `unverifiable` for 60 seconds.
4. **Negative evidence.** `fixtures/errors.json` carries a target-site 401, a target-site 403 and a bare "Unauthorized" for each of the eight pools; none may classify or rotate.

`--class credit` never verifies: it marks the failing key with the pool reset. `--class bad_key` marks it with reset `unknown`. `rotate.py handle-failure --verify-only` prints the verdict for the active key and rotates nothing.

The candidate verification methods are recorded with the pools: usage reads for tavily, scrapegraph, zenrows, apify and firecrawl; `tinyfish wallet status` then a TinyFish search; Bright Data's balance then `GET /zone/get_active_zones`; one minimal Exa search (owner-approved); a one-result Tavily search behind its usage read. A live capture pass proves each one against the real vendor before its pool is marked `verified`.

## Test profile

`ROTATE_PROFILE` (a path to a JSON file) is for tests only. It may override a pool's `env`, `pattern`, `secrets_dir`, `state_root`, `store: {"kind": "file", "path": ...}`, add test pools such as `zzrot`, add `extra_accounts: {<pool>: {<ACCT>: <value>}}` (a decoy key in a real pool, in memory only), and arm a candidate phrase with `pool_overrides: {<pool>: {errors: {bad_key: {text, status, verified}}}}` (`pools --json` marks it `armed-by-profile`). A file store never calls the registry and never broadcasts. An unreadable profile, or an override that fails the lint, exits 3 and never falls back to real state.

## Follow mode

`rotate.py --service S --client C --follow --run <program> [args...]` puts a stdio proxy between the client and the server. It relays line-delimited JSON-RPC both ways and passes stderr through. It has no classifier and never replays a call: the hook or plugin rotates the key and tells the model to retry, and the proxy only notices, before it forwards a request, that the active key's fingerprint differs from the one its child started with. It then starts a new child on the new key, hands it what the client sent as its handshake, and sends every later request there, in the SAME client session. `--follow` goes on all eight keyed launch entries; `mcp_gate.py --strict` rejects a keyed entry without it. The program must be a bare name on `PATH` (`.exe` on Windows), as for `--run` without `--follow`.

**Handshake.** The proxy records the client's own messages up to its first real request: `server/discover`, `initialize`, `notifications/initialized`. It builds none itself. `server/discover` is relayed unchanged: whatever the child answers (a result, `UnsupportedProtocolVersionError`, `-32601`, `-32602`, or silence) goes back as it is and the client chooses (stdio "Backward Compatibility", https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio#backward-compatibility). Claude Code 2.1.346 and OpenCode with its default protocol both send `server/discover` first and fall back to `initialize` on the same pipe, in one process. On a respawn the proxy replays `initialize` (under a private id, its answer swallowed) and `notifications/initialized` if and only if the client sent them, then `logging/setLevel` and the live `resources/subscribe` calls; it never replays `server/discover`. A stateless 2026-07-28 session sends no `initialize`, so nothing is replayed and `_meta` passes through untouched.

**Subscriptions.** A `subscriptions/listen` request never completes on its own, so it does not keep the old child alive. On a respawn the proxy sends `notifications/cancelled` for it to the old child, swallows the old child's teardown messages, re-sends the cached listen verbatim under the host's own id to the new child, and swallows the new child's acknowledgement. None of the eight servers is known to use subscriptions: this is proven by fixtures only.

**Retirement.** No drain: a new request never waits on an old one. The old child lives until the calls already in flight have answered (an id map sends each answer, and a `notifications/cancelled`, to the child that owns the id; progress notifications are relayed; the old child's own requests to the host get a JSON-RPC error). A call that outlives 30 minutes is answered `-32000 "server restarted: key rotated; retry"` and the child tree is killed, so a deep-research call longer than that is lost. A second rotation adds another retiring child with its own limit.

**Rotation drops server-side sessions.** A respawn is a new process: a ZenRows browser session, a Bright Data scraping-browser session, a TinyFish browser or automation run and a Firecrawl interact session end when the key changes. The model must open the session again. This is accepted for all eight servers, not safe; a short call is unaffected.

**Process lifetime.** When the host closes the proxy's stdin the proxy closes every child (current and retiring), waits briefly and kills the tree. On Windows each child sits in its own Job Object with kill-on-close, so even a hard-killed proxy leaves no `uv`, `python` or `node` behind (`taskkill /T /F` is the fallback if the job cannot be assigned); on POSIX each child is its own process group. OpenCode's default protocol may start a short-lived probe process on every launch: it writes and removes its child entry like any other launch.

**Startup rejection.** A server that refuses to start on an invalid key makes no `tools/call`, so no hook or plugin sees it. The proxy treats a child exit as a startup rejection only if the proxy did not cause it, a host request is pending, and the child exited (or answered an upstream 401, which the proxy holds back from the host) within 20 s of its spawn before answering anything. It then compares the child's key with the active one: if the key already rotated it respawns on the current key without verifying; otherwise it takes the shared per-pool 60 s slot (`startup_verify_at_ms` in `keystate.json`, so it holds across proxies and sessions) and calls `handle-failure --class bad_key` in the same process, without the per-key headroom reads and inside a 22 s budget from the spawn (the hosts give up a connect at 30 s; an overrun answers the pending request with the same `-32000` instead of hanging). `follow.log` gets a `phase-held`, `phase-claim`, `phase-decided`, `phase-verify` and `phase-answered` line with the seconds since the spawn. `rotated`, `already-rotated` and `stale-child` respawn, replay the handshake and answer the pending request from the new child (`follow.log` gets `startup-reject` for `rotated`); `key-valid`, `unverifiable` and `exhausted` answer every pending request `-32000 "server exited at startup"`, do not respawn and exit non-zero, so the client sees a disconnect. A crash for another reason with a valid key lands there too and rotates nothing. A pool that is not `verified` never rotates here.

**Records.** The proxy keeps its own child entry (`started_fp` is rewritten on every respawn, so `stale-child` stays right) and appends `ts pool respawn old_fp new_fp pid` lines to `<state-root>/follow.log` (fingerprints only).

## Honest limits

- **A server that refuses to start on an invalid key produces no tool event.** Neither a hook nor a plugin sees it. Only the `--follow` proxy rescues that case (Follow mode); a server launched without `--follow` has the gap.
- **Running children keep the key they started with.** Without `--follow` a client must reconnect after a rotation, and a retry on a server still holding the old key fails again (`stale-child` stops it from rotating twice). With `--follow` the next request goes to a new child.
- **`--follow` costs sessions and long calls.** A rotation ends server-side browser and interact sessions, and a call still running after 30 minutes on the old child is lost.
- **A `key-valid` verdict is cached for 10 minutes.** A key that goes bad right after a `key-valid` verdict is not bad-key rotated until the entry expires. Credit failures never use the cache.
- **Verification probes cost real calls** (an Exa search, a Tavily search, a Bright Data read): at most one per pool, fingerprint and generation, and `unverifiable` repeats at most once per minute.
- **Bash has no start time**, so a Bash failure relies on the 10 s `--min-interval`; one that arrives later than that after another client's rotation may rotate once more.
- **Rotation is the only writer of `keystate.json`.** `research-rigorously` calls `rotate.py` for state and rotation; its two-distinct-URL window for unknown failures is counted in memory per run process, not stored here.

## Clients: hook, plugin and gate

One source of truth, `hooks/`, and no copies, except the OpenCode plugin:

| Client                                     | How it runs                                                                                                                                                                                                                                                                                    |
| ------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `key-rotate.mjs` (Claude Code)             | From this skill's folder: `~/.claude/settings.json` runs `node <this skill's dir>/hooks/key-rotate.mjs` on PreToolUse, PostToolUse and PostToolUseFailure for the keyed MCP tools and Bash                                                                                                     |
| `mcp_gate.py` (host gate)                  | From this skill's folder: `uv run <this skill's dir>/hooks/mcp_gate.py`                                                                                                                                                                                                                        |
| `opencode-key-rotate.js` (OpenCode plugin) | The one copy: OpenCode loads a plugin and its packages only from `~/.config/opencode/plugins/`, so `rotate.py install --plugin` copies it to `mcp-key-rotate.js` there and `rotate.py doctor` flags drift. A `plugins` config entry with a local path hangs OpenCode at startup: never use one |

**Locator.** The hook, the plugin and `install` find `rotate.py` in this order, first hit wins: `KEY_ROTATE_CMD` (a full command, a JSON array or a plain string; the test seam), `MCP_KEY_ROTATION_DIR`, the path relative to a file that sits in a skill's `hooks/` directory, then `~/.claude/skills/mcp-key-rotation` and `~/.agents/skills/mcp-key-rotation`. When none is found the hook and plugin do nothing, log the install step and never block a tool call; `install` and `doctor` exit non-zero.

**What triggers a rotation.**

- MCP route: only a failure. Claude Code reports an MCP `isError` result as `PostToolUseFailure`, not `PostToolUse`; the hook also accepts `tool_response.isError`. OpenCode reports `status: "error"` with `event.error.message` and no `event.result`. A success whose text mentions a credit phrase never rotates. The pool comes from the server name (or, for a claude.ai connector, from the tool name) and the aliases in `pools.json`.
- Credit text (`credit_signal` in `pools.json`) gives class `credit`. Bad-key classification is delegated to `rotate.py classify --route mcp --text-stdin`, so node never reads `errors.bad_key`; a refusal reason `key-valid` or `unverifiable` leaves the call to fail normally.
- Bash route: only when the command ITSELF launches `rotate.py --service S ... --run` at the start of a shell segment (after `;`, `&&`, `||`, `|`, `(` and optional `VAR=x` or `uv run`). Output text of any other command is never read, so a `grep` of these docs or an unrelated command that prints a payment-required line cannot rotate a key (a real incident: the previous hook matched credit text in an unrelated command's output and rotated a live key). The route skips the stale-child guard and passes `--min-interval 10` because Bash has no PreToolUse.
- MCP calls carry `--call-started`: the hook stores the PreToolUse time per `tool_use_id` in `$KEY_ROTATE_DIR/starts/` and deletes it on Post or PostToolUseFailure (markers older than a day are pruned). Claude Code deferred MCP tools add one `ToolSearch` Pre/Post pair, which the hook ignores. Every `rotate.py` spawn from the hook has a 30 s timeout (verification may take up to 12 s).
- A claude.ai connector bills one account that rotation cannot reach: the hook marks it exhausted for a day and denies further calls before they run, and does not rotate any key.

**Message the model sees** (by `reason`): `rotated` on a `--follow` server says retry the call; on a server launched without `--follow` it says do not retry, the server still holds the old key, use the CLI route or reconnect; `stale-child` and an MCP `already-rotated` say retry only if the server is `--follow`, else reconnect; a CLI `already-rotated` says retry through `rotate.py --service S --run <cli>`; `exhausted` says every account is spent until its reset; `key-valid` says the failure is not a key problem; `unverifiable` says the key was not rotated. The route text reads the server's launch line from `KEY_ROTATE_MCP_CONFIG` (default `~/.claude.json`), so a profile test does not depend on a real entry. Until the cutover installs the new hook, the OLD hook's route text still says "reconnect the MCP server", which is misleading for a server launched through `rotate.py`.

**Logs.** When `KEY_ROTATE_DIR` is set the hook appends `event svc reason profile=ok|none` to `hook.log` (the plugin writes `plugin svc reason profile=...`, plus a `plugin-after tool status` line per tool event). `key-rotate.mjs --probe` writes `profile=ok event=<event> mcpconfig=set|unset` and exits, proving the hook process inherited `ROTATE_PROFILE`, `KEY_ROTATE_DIR` and `KEY_ROTATE_MCP_CONFIG`. `KEY_ROTATE_DIR` moves only the hook's markers and log, never the state root.

**Gate.** `mcp_gate.py` checks every keyed entry in `~/.claude.json` and the OpenCode config. Default: a legacy `rr.py keys` launch is a WARN and a `rotate.py` launch is checked; `--only S` checks that server strictly in both clients; `--strict` requires every keyed entry to be a `rotate.py --service S --client <that client> --run` launch and `--follow` (a plain `rotate.py --run` entry is DRIFT). A Claude Code loopback http entry counts as that launch when the broker config holds it (Shared broker). Exit 0 only with no DRIFT. `--selftest` runs the fixtures. The OpenCode plugin module is evaluated twice per run, so it tracks handled events on `globalThis`.

**Shared broker.** One local `mcp-proxy` can serve every Claude window, so each server's child chain runs once instead of once per window. A Claude Code entry is then `{"type":"http","url":"http://127.0.0.1:<port>/servers/<name>/mcp"}` and the gate passes it only when the broker config has `mcpServers.<name>` launching `rotate.py --service <name> --client claude --follow --run ...` (the strict stdio rules: no `--follow` or the wrong `--client` is DRIFT). A loopback URL for a name the config lacks, a non-loopback host or a missing config is DRIFT. The config is `~/.mcp-servers/mcp-broker.json`. Any entry with a `url` is checked this way; one that also has a `command` is DRIFT. The launch is `mcp-proxy --host 127.0.0.1 --port <port> --pass-environment --named-server-config ~/.mcp-servers/mcp-broker.json`, started at logon by the scheduled task `mcp-broker`. A broker restart resets rotation state for all windows: every server's proxy and child restart on the then-active key and open sessions end.

**ScrapeGraph launch form.** The hosted v2 server is launched as `rotate.py --service scrapegraph --client <claude|opencode> --follow --run uv run --no-project <skill>/rotation/launchers/scrapegraph_hosted.py`. The launcher builds the `X-API-Key:${SGAI_API_KEY}` header placeholder itself (the gate bans `${}` in configs) and `mcp-remote` expands it from the environment, so no key value is in argv, a config or a log.

**Dev harness** (`rotation/e2e/`, see its README): `run_e2e.py` drives Claude Code and OpenCode against a stub MCP server on the synthetic pool `zzrot`, with temp configs only, both without `--follow` and through the proxy (`--mode`). It proves the mechanism, not the eight vendors' real error shapes: that is the live end-to-end. The live end-to-end is `rotation/e2e/run_live_e2e.py` (`uv run mcp-key-rotation/rotation/e2e/run_live_e2e.py --window-confirmed`): run it from a plain terminal, never as a tool call inside a Claude Code session, with that session making no MCP calls to the 8 keyed servers until it prints `DONE`. It uses the production locator, a synthetic decoy key in a temp `ROTATE_PROFILE`, restores each pool in a `finally` and scans every artifact with `rotate.py leak-scan`; `--selftest` runs its offline checks.

## Maintainer rules

Hooks (`hooks/`):

- The hook and plugin never read `errors.bad_key`; only `credit_signal` comes from `pools.json`.
- Every `rotate.py` spawn needs a timeout of at least 25 s (bad-key verification can take 12 s).
- The OpenCode plugin must not throw: an after-hook exception turns the tool call into an error the model sees.
- Run `node --test mcp-key-rotation/hooks/` and `uv run mcp-key-rotation/hooks/mcp_gate.py --selftest` (CI runs both).
- Never put credit-looking text in an ad hoc shell command's output while an installed hook is active: write test output to a file. Why: the hook may read it as a credit failure.
- A Bash command rotates only when it itself launches `rotate.py --service S ... --run` (`keyedBash` in `hooks/key-rotate.mjs`), never on arbitrary output text. Why: output that merely looks like a credit failure must not spend a key.

Rotation package (`rotation/`):

- `pools.json` is data: change it, then regenerate the table block above from `selfcheck.render_markdown()`; never hand-edit the block (the selfcheck fails on a mismatch).
- A `text` phrase under `errors.bad_key` must be vendor-anchored (8+ characters, not a bare status or a word like `unauthorized`). A pool stays `verified: false` until a live capture proves its verify chain; one without a recorded real shape asserts `unknown` in its fixture, not rotation.
- Every check runs against temp dirs and a file-store profile with registry writes replaced by tripwires; never point one at `~/.rigor` or the real HKCU variable.
- `os.kill(pid, 0)` is forbidden on Windows: it terminates the process. Liveness goes through `process_created`.
- The 21 checks that came from `research-rigorously` (tagged `moved` in `rotate.py selfcheck --list`) keep their names and live only here: no name appears in both lists. That skill dropped its copy and keeps its own checks against a stubbed rotation client (`StubRotation` in its `scripts/selfcheck.py`; `rr selfcheck --list`).
- Never print, log or paste a key value; a check that touches the environment or a temp folder cleans up on failure too. Run the full check bar (`rotate.py selfcheck` plus the hook checks), never a subset.

## Manual rotation notes

- `rotate.py --service <name> --next` writes the active key to the service's User-scope env var and nothing else on the machine. A running shell keeps the old value: retry a CLI route through `rotate.py --service <name> --client cli --run <cli ...>`, which reports the variable set or unset; POST scripts read the active key themselves. A running MCP server keeps its old key until it is re-spawned.
- Repeat `--next` per failure until the output returns to the first account: the pool is exhausted. `--next` skips accounts marked spent.
- Controls (`rotate.py --help`): `--list`, `--service all --list`, `--set <ACCOUNT>`, `--next --dry-run`, `--fingerprints`, `--usage` (add `--mark` to mark spent keys), `--run <cli ...>`. Services and env vars: `uv run <mcp-key-rotation dir>/rotate.py pools --json`.
