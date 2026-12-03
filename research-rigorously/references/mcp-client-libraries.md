# MCP client libraries (verified 2026-12-02)

Read when a probe hand-rolls JSON-RPC over HTTP against a remote MCP server (`initialize`, `Mcp-Session-Id`, `notifications/initialized`, SSE-vs-JSON bodies). Every claim carries its primary source; claims marked `verified 2026-12-02` were executed on this host against `https://mcp.firecrawl.dev/v2/mcp` (account CHAILLY, fingerprint `56b5229ef25b`; key read only via `scripts/keys.py`, fingerprints only printed). Probes live in `AppData/Local/Temp/fc-abstraction-probe/` and are throwaway; the commands are quoted so anyone can re-run them.

House rule to keep in mind: `registry/registry.yaml` line 4 — "MCP routes belong only to surfaces an agent answers (fetch and discovery asks); Python never calls MCP." Everything below is for the case where a standalone script must call Firecrawl without an agent; it does not change that rule.

## 1. Official Python SDK: `mcp` v2

- Package `mcp` on PyPI, current 2.3.0 (sdist and wheel uploaded Oct 2, 2026); repo `modelcontextprotocol/python-sdk`; docs `py.sdk.modelcontextprotocol.io`. source: <https://pypi.org/project/mcp/>, <https://github.com/modelcontextprotocol/python-sdk>. Installed here: `uv pip list` → `mcp 2.3.0`, `httpx2 2.17.0`. verified 2026-12-02 (`uv pip list`)
- Python support: `Requires-Python: >=3.10`, classifiers `3.10 … 3.14` — 3.13 is covered; this host ran the probes on the shared uv CPython 3.13.18. verified 2026-12-02 (`uv pip install firecrawl-py` banner: "Using Python 3.13.18 environment"). source: <https://pypi.org/pypi/mcp/2.3.0/json>
- Async-only. `Client` verbs are `async` methods, so a plain sync script pays an `asyncio.run` wrapper. verified 2026-12-02 (every probe below ends in `asyncio.run(main())` run as `uv run <file.py>`)
- The wiring rule that a documentation-only pass got wrong: **pass the unentered context manager to `Client`, never the entered streams.** `Client` enters its server argument itself: `client.py:102` does `await exit_stack.enter_async_context(transport)`, and a yielded `(read, write)` tuple has no `__aenter__`. Both forms were executed on this host:
  - broken (the previous pass's snippet): `async with streamable_http_client(URL, http_client=http) as streams: async with Client(streams)` → `TypeError: 'builtins.tuple' object does not support the asynchronous context manager protocol` raised inside `client.py`. verified 2026-12-02 (`uv run fc-abstraction-probe/c0_forms.py`, prints `BROKEN_FORM: TypeError | 'builtins.tuple' object …`)
  - correct: `transport = streamable_http_client(URL, http_client=http)` then `async with Client(transport) as client:` — ran clean. verified 2026-12-02 (same command, prints `FILE_FORM: tools: 38 is_error: False`)
  - the installed source agrees: `client.py:398-399` — `elif isinstance(srv, str): self._connect = _connect_transport(streamable_http_client(srv))`, so `Client(URL)` alone is also legal when no BYO headers are needed; `client/_transport.py:16` — `class Transport(AbstractAsyncContextManager[TransportStreams], Protocol)` is what `Client` accepts. verified 2026-12-02 (`rg -n "isinstance\\(srv, str\\)|_connect_transport" …/site-packages/mcp/client/client.py`)
- Auth header has exactly one home: `streamable_http_client(url, *, http_client=None, terminate_on_close=True, max_sse_event_size=…)` and `StreamableHTTPTransport.__init__(self, url, *, max_sse_event_size=…)` take **no `headers` argument**; the docstring says "To configure headers, authentication, or other HTTP settings, create a httpx2.AsyncClient and pass it here". verified 2026-12-02 (`rg -n "def streamable_http_client" -A 14 …/client/streamable_http.py` → lines 713-726; `rg -n "class StreamableHTTPTransport" -A 3` → lines 111-114)
- The working snippet (this is §1's recipe; it ran verbatim except the key line):

```python
import asyncio, httpx2, sys
from pathlib import Path

sys.path.insert(0, str(Path.home() / "Dev" / "Skills" / "research-rigorously"))
from scripts import keys  # house key loader; prints never carry the value
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.types import TextContent

URL = "https://mcp.firecrawl.dev/v2/mcp"


async def main():
    async with httpx2.AsyncClient(
        headers={"Authorization": "Bearer " + keys.get_active_value("FIRECRAWL_API_KEY")},
        timeout=httpx2.Timeout(30.0, read=300.0),
    ) as http:
        async with Client(streamable_http_client(URL, http_client=http)) as client:
            r = await client.list_tools()
            print(len(r.tools))
            r = await client.call_tool("firecrawl_search", {"query": "opencode mcp client python", "limit": 1})
            print(r.is_error, r.structured_content["data"]["web"][0]["url"])


asyncio.run(main())
```

verified 2026-12-02 (`uv run fc-abstraction-probe/c1_mcp_sdk.py` → `tool_count: 38`, `is_error: False`, `TOP_URL: https://opencode.ai/docs/mcp-servers/`). 12 real lines; no type annotations, per host rule. You own the `httpx2.AsyncClient`, so **you** enter and exit it; the SDK never closes a client it didn't create. source: <https://py.sdk.modelcontextprotocol.io/client/transports/index.md>

- Tool call and result reading: `call_tool(name, arguments)` returns `.content` (blocks; narrow with `isinstance(block, TextContent)` before `.text`), `.structured_content`, and `.is_error`. Measured shape difference between the two verbs: `firecrawl_search` fills `structured_content` (`data.web[0].url` readable directly) while `firecrawl_scrape` returns **empty `structured_content`** — its JSON (including `markdown`) is only in `content[0].text`. verified 2026-12-02 (`uv run fc-abstraction-probe/c1b_mcp_scrape.py` → `SCRAPE is_error: False keys: []`, text head is the JSON with `"markdown"`)
- How failures surface (measured): a tool **parameter** violation is a JSON-RPC error, not `is_error` — `call_tool("firecrawl_search", {"limit": 999})` raised `mcp.shared.exceptions.MCPError: MCP error -32602: Tool 'firecrawl_search' parameter validation failed: limit: Too big: expected number to be <=100`, and it escapes the `async with` as an anyio `ExceptionGroup` (traceback wrapped, exit code 1). verified 2026-12-02 (same c1 run; the `bad_call` line never printed). A credit failure over this transport was **not** induced — unverified which of `is_error`/`MCPError` an in-band 402 takes.
- Dependencies: already installed on this host (`uv pip list` → mcp, mcp-types, httpx2, anyio, pydantic, jsonschema). On a fresh machine, `uv pip show mcp` (2.3.0) lists 14 direct requires: anyio, httpx2, jsonschema, mcp-types, opentelemetry-api, pydantic, pyjwt, python-multipart, pywin32, sse-starlette, starlette, typing-extensions, typing-inspection, uvicorn — more than the docs' "core client" framing suggests, because the package ships server deps too. verified 2026-12-02 (`uv pip show mcp`)
- Documented-setup conflict: the SDK docs install line is `uv add "mcp[cli]"` / `pip install "mcp[cli]"` — both banned here. Use `uv pip install mcp`. Skip the `[cli]` extra: it only adds typer-based `mcp version|dev|run|install` server-development commands, not a tool-calling client. source: <https://py.sdk.modelcontextprotocol.io/>, <https://github.com/modelcontextprotocol/python-sdk/blob/main/src/mcp/cli/cli.py>
- URL string shorthand: `Client("https://…")` "wraps the URL in `streamable_http_client(...)` for you, on top of an `httpx2.AsyncClient` configured the way MCP needs: a 30-second timeout … and a 300-second read timeout". `async with` entering "connects and negotiates" (full initialize); `client.protocol_version` populated inside the block. source: <https://py.sdk.modelcontextprotocol.io/client/transports/index.md>, <https://py.sdk.modelcontextprotocol.io/client/index.md>; the `isinstance(srv, str)` branch read off installed `client.py:398`. verified 2026-12-02

## 2. What `mcp` does for you, what stays manual

Line numbers below read off the installed tree `AppData/Roaming/uv/python/cpython-3.13-windows-x86_64-none/Lib/site-packages/mcp`, `rg -n` on 2026-12-02; they agree with the GitHub main references in the first pass.

Handled inside `client/streamable_http.py` (v2.3.0):

- Accept header: `_prepare_headers` sets `"accept": "application/json, text/event-stream"` (line 150), the spec's MUST. source: <https://github.com/modelcontextprotocol/python-sdk/blob/main/src/mcp/client/streamable_http.py>, <https://modelcontextprotocol.io/specification/2025-11-25/basic/transports>
- Session id: `MCP_SESSION_ID = "mcp-session-id"` (line 55); extracted from response headers and re-sent on subsequent requests; `terminate_session` sends HTTP DELETE. The spec's session rules are in Transports §Session Management. source: same two URLs.
- SSE-vs-JSON ambiguity: response dispatch on `content_type` — `_handle_json_response` for `application/json`, `_handle_sse_response` for `text/event-stream`, SSE `data:` parsing in `_handle_sse_event`. Big single events: `max_sse_event_size=` on `streamable_http_client` (kwarg confirmed installed, line 718). verified 2026-12-02. source: <https://py.sdk.modelcontextprotocol.io/client/transports/index.md>
- Reconnection/resumption: `DEFAULT_RECONNECTION_DELAY_MS = 1000`, `MAX_RECONNECTION_ATTEMPTS = 2` (lines 59-60 in the installed file); `_handle_reconnection` reconnects honouring the SSE `retry` field; resumption replays with `last-event-id`.
- Handshake: `ClientSession.initialize()` builds the `InitializeRequest` then sends `InitializedNotification()` — the two steps the probe hand-rolled. It also stamps `MCP-Protocol-Version` and probes the server, falling back to the classic handshake on older ones. source: <https://github.com/modelcontextprotocol/python-sdk/blob/main/src/mcp/client/session.py>, <https://py.sdk.modelcontextprotocol.io/client/index.md>

Still yours to write:

- The `asyncio.run` wrapper (async-only API), entering/exiting your own `httpx2.AsyncClient`, and passing the transport **unentered** to `Client` (§1).
- The timeout: keep `httpx2.Timeout(30.0, read=300.0)`; an `httpx2.AsyncClient` built without one gets `httpx2`'s 5-second default and a long tool call dies on read timeout. source: <https://py.sdk.modelcontextprotocol.io/client/transports/index.md>
- The token itself: the SDK authenticates nothing; you pass the `Authorization` header on your httpx2 client — there is no headers kwarg anywhere on the transport (§1).
- Unwrapping `ExceptionGroup` on exit if you want clean failure handling (§1 failure measurement).
- Reconnect beyond the transport: attempts are capped (2); a dead session mid-script means a new `Client` context, not a background retry loop.

## 3. Alternatives, with evidence

- TypeScript SDK `@modelcontextprotocol/sdk`: npm latest 1.32.2; v1 `StreamableHTTPClientTransport` with `StreamableHTTPReconnectionOptions` and `resumptionToken`; v2 line splits packages (`@modelcontextprotocol/client`, `client.connect(transport)`). Irrelevant while the probe is Python. source: <https://registry.npmjs.org/@modelcontextprotocol/sdk/latest>, <https://github.com/modelcontextprotocol/typescript-sdk>
- MCP Inspector CLI mode, no script: `npx -y @modelcontextprotocol/inspector --cli https://mcp.firecrawl.dev/v2/mcp --transport http --header "Authorization: Bearer <key>" --method tools/call --tool-name firecrawl_search --tool-arg query="opencode mcp client python" --tool-arg limit=1`. Ran clean (exit 0; `tools/list` also 38 tools / 21 hosted-only). verified 2026-12-02 (wrapper `uv run fc-abstraction-probe/c4_inspector.py` so the key stayed out of the shell history). **Measured hazard:** npx echoes the full argv (`npm notice run "inspector" … --header Authorization: Bearer …`), so the bearer lands in the captured output — and it is a command line, visible to process listings. Rule: a bearer must never go on an `npx` command line, because npm echoes argv (that same measurement is the leak behind BEA-781, the owner's rotate-after-argv-echo decision); pass keys via the environment or use the §1 recipe instead. Prefer the wrapper, or a different option. Node-side (`node v26.14.0`, npx on PATH), so this host's Python bans don't apply. source: <https://github.com/modelcontextprotocol/inspector/blob/main/clients/cli/README.md>
- The `mcp` package's own client entry (`python -m mcp.client`) only initializes a session and cannot call a tool. Not a CLI client. source: <https://github.com/modelcontextprotocol/python-sdk/blob/main/src/mcp/client/__main__.py>
- Firecrawl first-party Python SDK `firecrawl-py` 4.59.0 (this host: `uv pip install firecrawl-py` → "Installed 17 packages", adds aiohttp, httpx, requests, websockets, nest-asyncio, python-dotenv, certifi, pydantic + transitive). Sync class `Firecrawl`, `fc.search(q, limit=1)`, `fc.scrape(url, formats=["markdown"])`; the result is a pydantic `SearchData` whose results hang off `.web` directly — there is **no `.data`** (attempt: `AttributeError: SearchData has no '.data'. Results are grouped by source: .web`). verified 2026-12-02 (`uv run fc-abstraction-probe/c2b_firecrawl_py.py` → `INCLUDE_DOMAINS_TOP_URL: https://github.com/openai/whisper/blob/main/LICENSE`, `SCRAPE_OK: True MD_LEN: 3450`).
  - `include_domains` works and is honored server-side: `fc.search("openai whisper license", limit=1, include_domains=["github.com"])` returned a github.com URL. verified 2026-12-02 (same run). The MCP tool has the same option (first-pass finding); the CLI does not (§4 of this section).
  - Out-of-credit surfaces as a raised exception: with a zero-credit pool key (DM, `91979894468b`) `search` raised `PaymentRequiredError: Payment Required: Failed to search. Insufficient credits to perform this request: it can use up to 2 credits and your team has 0 left, with plan credits resetting at …`. verified 2026-12-02 (same run; the refused call cost nothing — CHAILLY's counter did not move on it).
  - Search cost measured: **2 credits even at `limit=1`** (key counter moved −2 per search; −1 for the scrape). verified 2026-12-02 (usage deltas in §5).
- The `firecrawl` CLI on this host (bun-installed, v1.30.0, `C:\Users\Lance\.bun\bin\firecrawl.exe`; authenticates off `FIRECRAWL_API_KEY`, `firecrawl --status` showed "Authenticated via FIRECRAWL_API_KEY … 1,022 / 1,000"). Ran: `firecrawl search "opencode mcp client python" --limit 1 --json -o c3.json` → exit 0, JSON keys `creditsUsed, data, id, success`, top URL `https://opencode.ai/docs/mcp-servers/`, `creditsUsed: 2`. verified 2026-12-02. Flag table from `firecrawl search --help`: `--limit --sources --categories --tbs --location --country --timeout --ignore-invalid-urls --highlights/--no-highlights --scrape --scrape-formats --only-main-content --full-page -k/--api-key --api-url -o/--output --json --tool-detail --domain-tools/--no-domain-tools` — **no include/exclude-domain flag** (confirmed against the live `--help`, not just docs); `--categories gov|developer|research` and `--sources … alexandria` do exist, and the JSON response carries `creditsUsed` per call (no REST client gives that for free).
- MCP-only surface: live `tools/list` over the bearer endpoint returned 38 tools, 21 outside the REST-equivalent core: `alexandria_library_search/read`, `firecrawl_developer_search`, `firecrawl_gov_search`, `firecrawl_monitor_*` (check/checks/create/delete…), `firecrawl_research_*`, `people_company_search/enrich`, `jobs_search`, `firecrawl_save_skill`, `firecrawl_interact`. verified 2026-12-02 (`uv run fc-abstraction-probe/c1_mcp_sdk.py`; same counts via inspector, c4). **"MCP-only" is much narrower than the first pass implied: the CLI ships its own command for nearly all of them** — `gov`, `developer`, `research` (paper index), `monitor`, `alexandria`/`list` (library browse), `find-tools`, `find-skills`/`create-skill`/`read-skill` (the `firecrawl_save_skill` counterpart), `agent`, `interact`, `parse` (`/v2/parse`) — all read off `firecrawl --help` on this host. verified 2026-12-02 (`firecrawl --help`). What genuinely stays MCP-transport-only: `people_company_search/enrich`, `jobs_search`, and the `firecrawl_research_*` paper-index _lookup_ tools (CLI `research` covers search-papers only) — per-command flags were not each executed. source: <https://docs.firecrawl.dev/mcp-server/tools.md>
- Billing surface — the property that produced the last bug hunt. On this host today: **MCP calls never moved CHAILLY's key counter, REST calls always did.** Three MCP tool calls + two `tools/list` + one rejected bad-arg call (§1, c4) left `remainingCredits` at 1022; each REST search moved it −2, the scrape −1 (1022→1020→1017→1015→1013). The hosted MCP server bills a separate daily allowance that `keys --usage` cannot see — which is exactly why "MCP calls moved no key's counter" after a rotation looked like a failure. verified 2026-12-02 (`uv run rr.py keys --usage --service firecrawl` before/after each probe).

## 4. Which abstraction for what (measured comparison)

All five rows ran the same task ("search, print top result URL") plus one scrape where the transport supports it; total spend for the whole pass: 9 credits (1022 → 1013).

| Candidate                                                                | Lines to the call            | sync/async                  | New deps installed                                     | Reaches hosted-MCP-only tools                                                                                                                                                            | Credit failure                                                                           | Bills what                                                       |
| ------------------------------------------------------------------------ | ---------------------------- | --------------------------- | ------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------- | ---------------------------------------------------------------- |
| `mcp` 2.3.0 SDK, BYO httpx2 (§1)                                         | 12 (+5 key/path boilerplate) | async — needs `asyncio.run` | 0 (already installed; fresh box: `uv pip install mcp`) | yes: 38 tools, 21 hosted-only (measured)                                                                                                                                                 | not induced; param errors raise `MCPError -32602` wrapped in `ExceptionGroup` (measured) | hosted-MCP daily allowance — key counter unmoved (measured)      |
| `firecrawl-py` 4.59.0 (REST)                                             | 3 (+4 key boilerplate)       | **sync**                    | **17 packages** (measured)                             | no — REST only                                                                                                                                                                           | raises `PaymentRequiredError` with reset time + per-call cost (measured on 0-credit key) | key's team credits directly (measured, −2/search −1/scrape)      |
| `firecrawl` CLI 1.30.0                                                   | 1 command + parse            | sync (subprocess)           | 0 (on PATH)                                            | near-total: `gov developer research monitor alexandria find-skills create-skill agent interact` all exist (`firecrawl --help`); misses people/jobs; **no domain filter flags on search** | exit code + stderr (not induced)                                                         | team credits directly (measured, −2; JSON reports `creditsUsed`) |
| `npx @modelcontextprotocol/inspector --cli`                              | 1 command                    | sync (subprocess)           | 0 persistent (npx cache)                               | yes (same 38/21, measured)                                                                                                                                                               | not induced                                                                              | hosted-MCP daily allowance (key counter unmoved, measured)       |
| In-repo `rr.py vendor firecrawl POST /v2/search` (urllib, zero new code) | 1 command                    | sync                        | 0                                                      | no — REST only                                                                                                                                                                           | error JSON `{"status","code","message"}` on stderr, exit 1 (bad-path variant measured)   | team credits directly (measured, −2; `creditsUsed` in payload)   |

Notes on the in-repo row: `scripts/post/common.py` builds auth from `registry.yaml` (base_url, `Authorization: Bearer`, active key via `keys.get_active_value` — HKCU first), so it needed no code to speak Firecrawl REST; but the registry deliberately gives firecrawl **no `post:` route** (search/fetch/map route `mcp`→`cli` only), and the house pattern for MCP on this host is "the agent's own tool catalog calls it; Python never does" (`registry.yaml` header, `fetch.py` `_agent`). Other skills agree: `music-lookup-artists/references/mcp-playbook.md` and the installed `.agents/skills/firecrawl-*` skills are all agent-tool or CLI recipes; no Python MCP helper exists in any of them, and `complaints-and-escalations` contains no direct-firecrawl code at all (`rg -i firecrawl` → no matches).

## 5. Recommendation

There is no sanctioned Python MCP helper in the repo, and by design there shouldn't be one for the pipeline (`registry.yaml`: Python never calls MCP; MCP is the agent's route; firecrawl's script route is the CLI). For **scripts on this host**, ranked:

1. **`firecrawl` CLI via subprocess** — the default script answer: 1 line, sync (no event-loop wrapper), 0 new deps, already the registry's sanctioned fallback route, and its `--json` payload reports `creditsUsed` per call, so ledger accounting is automatic. Covers search/scrape/map/crawl/parse/monitor/gov/developer/research/alexandria/skills as commands; misses only domain-filtered search and the people/jobs lookups; bills team credits (the _visible_ counter — an advantage for rotation bookkeeping, and exactly what D1 objects to in the law domain).
2. **Already-installed `mcp` SDK with the §1 wiring** — take it when the task needs the people/jobs/research-lookup tools, when the _invisible_ MCP daily allowance is the one you want to spend (or the team credits must not move), or when D1 applies and a script must reach Firecrawl without an API client. 12 real lines (`c1_mcp_sdk.py`), 0 new deps, 38-tool surface measured; costs an `asyncio.run` wrapper, owning the httpx2 client, and unwrapping `ExceptionGroup` on failure.
3. **`rr.py vendor firecrawl POST /v2/<endpoint>`** — for REST bodies the CLI can't express; zero code; but firing it at Firecrawl is a registry policy change (no `post:` route today), so it needs an owner ask, not a probe.
4. **`npx inspector --cli`** — fine for a one-off interactive probe; rejected for scripts: the bearer rides the process argv and npx prints it (measured).
5. **`firecrawl-py`** — sync and 3 lines, the ergonomics winner, but it is a pure-REST dependency (17 new packages) that duplicates the CLI and can never see the MCP-only tools: adopt only if the owner relaxes D1.

**Flag for the owner, not decided here:** LEDGER.md D1 (2026-12-02) rules "law and case lookup goes through the Firecrawl MCP only, no API client, no token, no curl", and the drift fix (LEDGER.md line 178, commit `bc70bb6`) settled "MCP primary, firecrawl CLI allowed while the host holds an unrotated key". Candidates 1/3/5 (CLI, `rr vendor`, firecrawl-py — all raw REST with a token) are API clients and therefore collide with D1 for the **law/case-lookup domain**; inside that domain only the two true MCP transports (candidates 2 and 4) comply, and the drift fix is what keeps candidate 1 legal elsewhere. Whether a _scripted_ MCP client (candidate 2) counts as "goes through the Firecrawl MCP" under D1 — D1's wording bans clients, not Python — is the owner's call; nothing here changes SKILL.md, registry.yaml or the ledger.

Also measured this pass, worth remembering: MCP `firecrawl_scrape` returns its document only in `content[0].text` (empty `structured_content`), searches cost 2 credits at any `limit`, and a refused (402) call is not billed.

## 6. Probe: one search per pool key

The one MCP probe kept in the repo (BEA-786 closes the "keep one probe" ask). The original Temp file `fc_probe_mcp.py` was deleted with the rest of `fc-abstraction-probe/`; this is that loop rebuilt from §1's verified wiring and re-run 2026-12-03. It answers "which pool keys can still reach the hosted MCP right now" — one `firecrawl_search` per named account, fingerprints only, never a bearer.

```python
"""Probe: one hosted-MCP firecrawl_search per named pool key.

Needs: mcp 2.3.0 (`uv pip install mcp`), this repo's scripts/keys.py, Python >=3.10.
Usage: uv run fc_probe_mcp.py CHAILLY MCN
Prints NAME <fingerprint> GREEN|RED per key. Never prints a key value.
"""

import asyncio, sys, httpx2
from pathlib import Path

sys.path.insert(0, str(Path.home() / "Dev" / "Skills" / "research-rigorously"))
from scripts import keys
from mcp import Client
from mcp.client.streamable_http import streamable_http_client


async def probe(value):
    async with httpx2.AsyncClient(headers={"Authorization": "Bearer " + value}, timeout=httpx2.Timeout(30.0, read=300.0)) as http:
        async with Client(streamable_http_client("https://mcp.firecrawl.dev/v2/mcp", http_client=http)) as client:
            r = await client.call_tool("firecrawl_search", {"query": "ping", "limit": 1})
            return not r.is_error


pool = keys.get_pool(keys.get_dotenv_map(Path.home() / ".secrets"), "firecrawl")
for name in sys.argv[1:]:
    if name not in pool:
        print(name, "NOT-IN-POOL")
        continue
    try:
        ok = asyncio.run(probe(pool[name]))
    except Exception:
        ok = False
    print(name, keys.fingerprint(pool[name]), "GREEN" if ok else "RED")
```

- verified 2026-12-03 (`uv run AppData/Local/Temp/opencode/fc_probe_mcp.py CHAILLY MCN` → `CHAILLY 56b5229ef25b GREEN`, `MCN 36f27fb98d89 RED`, exit 0; same verdict pair as the original 2026-12-02 run, LEDGER F27).
- RED covers both failure shapes: `is_error` set on the result, or the call raising — a transport/param `MCPError` escapes the `async with` wrapped in an `ExceptionGroup`, and `except Exception` catches it because `ExceptionGroup` inherits `Exception` (`BaseExceptionGroup` alone would not). source: <https://docs.python.org/3/library/exceptions.html#ExceptionGroup>, fetched 2026-12-03.
- Keys resolve through `scripts/keys.py` (`get_dotenv_map`, `get_pool`, `fingerprint` — names read off that file 2026-12-03), so the bearer never appears in argv, shell history, or output; run it as `uv run <file.py>`, never bare `python` (host guard). Each green probe is one hosted-MCP search and bills the daily allowance, not the key counter (§3, measured).
- This loop is a debugging reference, not a pipeline surface: it stays here rather than under `scripts/`, per the house rule quoted at the top of this file (`registry.yaml` line 4 — Python never calls MCP) and because `scripts/` is selfcheck-scanned.
