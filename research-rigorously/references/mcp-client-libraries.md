# Calling a remote MCP server from a script (measured 2026-12-02)

Read this when a standalone script has to call a hosted MCP server itself, or when a probe is about to hand-roll JSON-RPC over HTTP (`initialize`, `Mcp-Session-Id`, `notifications/initialized`, SSE versus JSON bodies). It does not change the pipeline's rule, from the header of `registry/registry.yaml`: "MCP routes belong only to surfaces an agent answers (fetch and discovery asks); Python never calls MCP." Everything below is for a script outside the pipeline.

## How this was measured

- Target: Firecrawl's hosted MCP endpoint, `https://mcp.firecrawl.dev/v2/mcp`, with a bearer key. The key reached each probe only through the launcher of the `mcp-key-rotation` skill, and only key fingerprints were printed.
- Each claim carries its primary source. A claim marked "measured" was executed on 2026-12-02 (2026-12-03 where stated); versions, counts and credit costs are as of that date, so re-measure before relying on a number.
- The probe scripts were throwaway and are gone. The commands are quoted so they can be rebuilt; §6 keeps the one probe worth keeping.

## 1. The official Python SDK: `mcp`

- Package `mcp` on PyPI, 2.3.0 at the time (uploaded 2026-10-02); repository `modelcontextprotocol/python-sdk`; docs at `py.sdk.modelcontextprotocol.io`. It installs `httpx2` with it. Sources: <https://pypi.org/project/mcp/>, <https://github.com/modelcontextprotocol/python-sdk>.
- Python support: `Requires-Python: >=3.10`, classifiers 3.10 to 3.14. The probes ran on CPython 3.13. Source: <https://pypi.org/pypi/mcp/2.3.0/json>.
- The API is async only: every `Client` verb is an `async` method, so a plain sync script needs an `asyncio.run` wrapper. Measured.
- **Pass `Client` the unentered transport, never the entered streams.** `Client` enters its server argument itself (`client.py`: `await exit_stack.enter_async_context(transport)`), and the `(read, write)` tuple a transport yields has no `__aenter__`. Both forms were run:
  - Broken: `async with streamable_http_client(URL, http_client=http) as streams: async with Client(streams)` raises `TypeError: 'builtins.tuple' object does not support the asynchronous context manager protocol` inside `client.py`. Measured.
  - Working: `transport = streamable_http_client(URL, http_client=http)`, then `async with Client(transport) as client:`. Measured.
  - The source agrees: a `str` server argument is wrapped as `streamable_http_client(srv)`, so `Client(URL)` alone is legal when no custom headers are needed; `client/_transport.py` defines `Transport` as the async context manager `Client` accepts.
- Authentication has exactly one home. `streamable_http_client(url, *, http_client=None, terminate_on_close=True, max_sse_event_size=...)` and `StreamableHTTPTransport` take no `headers` argument; the docstring says "To configure headers, authentication, or other HTTP settings, create a httpx2.AsyncClient and pass it here". Read off the installed source.

The working recipe, run verbatim except for the key line (measured: 38 tools listed, `is_error: False`, a top URL printed):

```python
import asyncio, httpx2, os
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.types import TextContent

URL = "https://mcp.firecrawl.dev/v2/mcp"


async def main():
	async with httpx2.AsyncClient(
		headers={"Authorization": "Bearer " + os.environ["FIRECRAWL_API_KEY"]},
		timeout=httpx2.Timeout(30.0, read=300.0),
	) as http:
		async with Client(streamable_http_client(URL, http_client=http)) as client:
			r = await client.list_tools()
			print(len(r.tools))
			r = await client.call_tool("firecrawl_search", {"query": "mcp client python", "limit": 1})
			print(r.is_error, r.structured_content["data"]["web"][0]["url"])


asyncio.run(main())
```

You own the `httpx2.AsyncClient`, so you enter and exit it; the SDK never closes a client it did not create. Source: <https://py.sdk.modelcontextprotocol.io/client/transports/index.md>.

- Reading a result: `call_tool(name, arguments)` returns `.content` (blocks; check `isinstance(block, TextContent)` before reading `.text`), `.structured_content` and `.is_error`. `firecrawl_search` fills `structured_content` (`data.web[0].url` reads directly); `firecrawl_scrape` returns an empty `structured_content`, and its JSON, `markdown` included, is only in `content[0].text`. Measured.
- Failures: a tool parameter violation is a JSON-RPC error, not `is_error`. `call_tool("firecrawl_search", {"limit": 999})` raised `mcp.shared.exceptions.MCPError: MCP error -32602: ... limit: Too big: expected number to be <=100`, which escaped the `async with` as an anyio `ExceptionGroup` (exit code 1). Measured. An out-of-credit failure over this transport was not induced, so whether an in-band 402 arrives as `is_error` or as `MCPError` is unverified.
- Dependencies: `uv pip show mcp` lists 14 direct requirements (anyio, httpx2, jsonschema, mcp-types, opentelemetry-api, pydantic, pyjwt, python-multipart, pywin32, sse-starlette, starlette, typing-extensions, typing-inspection, uvicorn), more than a "core client" suggests, because the package ships server dependencies too. Measured.
- Install with `uv pip install mcp`. The docs' install lines (`uv add "mcp[cli]"`, `pip install "mcp[cli]"`) are not used here; the `[cli]` extra only adds typer-based server-development commands (`mcp version|dev|run|install`), not a tool-calling client. Sources: <https://py.sdk.modelcontextprotocol.io/>, <https://github.com/modelcontextprotocol/python-sdk/blob/main/src/mcp/cli/cli.py>.
- The URL shorthand: `Client("https://...")` wraps the URL in `streamable_http_client(...)` over an `httpx2.AsyncClient` with a 30-second timeout and a 300-second read timeout. Entering `async with` connects and negotiates the full initialize; `client.protocol_version` is set inside the block. Sources: <https://py.sdk.modelcontextprotocol.io/client/transports/index.md>, <https://py.sdk.modelcontextprotocol.io/client/index.md>.

## 2. What the SDK does for you, and what stays yours

Handled inside `mcp/client/streamable_http.py` (2.3.0; read off the installed source):

- The `accept: application/json, text/event-stream` header, the spec's MUST (`_prepare_headers`). Sources: <https://github.com/modelcontextprotocol/python-sdk/blob/main/src/mcp/client/streamable_http.py>, <https://modelcontextprotocol.io/specification/2025-11-25/basic/transports>.
- The session id (`mcp-session-id`): taken from response headers and sent on later requests; `terminate_session` sends HTTP DELETE. The spec's rules are in Transports, "Session Management".
- SSE versus JSON: responses dispatch on content type (`_handle_json_response`, `_handle_sse_response`, SSE `data:` parsing in `_handle_sse_event`). For big single events, pass `max_sse_event_size=` to `streamable_http_client`.
- Reconnection and resumption: `DEFAULT_RECONNECTION_DELAY_MS = 1000` and `MAX_RECONNECTION_ATTEMPTS = 2`; `_handle_reconnection` honours the SSE `retry` field, and resumption replays with `last-event-id`.
- The handshake: `ClientSession.initialize()` sends the `InitializeRequest`, then `InitializedNotification()`, the two steps a hand-rolled probe writes. It also stamps `MCP-Protocol-Version` and falls back to the classic handshake on older servers. Sources: <https://github.com/modelcontextprotocol/python-sdk/blob/main/src/mcp/client/session.py>, <https://py.sdk.modelcontextprotocol.io/client/index.md>.

Still yours to write:

- The `asyncio.run` wrapper, entering and exiting your own `httpx2.AsyncClient`, and passing the transport unentered to `Client` (§1).
- The timeout: keep `httpx2.Timeout(30.0, read=300.0)`. A client built without one gets `httpx2`'s 5-second default, and a long tool call dies on the read timeout.
- The token: the SDK authenticates nothing. Put the `Authorization` header on your `httpx2` client; no transport takes a headers argument (§1).
- Unwrapping the `ExceptionGroup` on exit, if you want clean failure handling (§1).
- Reconnecting beyond the transport's two attempts: a dead session mid-script means a new `Client` context, not a background retry loop.

## 3. Alternatives

- **TypeScript SDK** `@modelcontextprotocol/sdk` (npm latest 1.32.2 at the time): v1 has `StreamableHTTPClientTransport` with `StreamableHTTPReconnectionOptions` and `resumptionToken`; the v2 line splits packages (`@modelcontextprotocol/client`, `client.connect(transport)`). Not relevant to a Python script. Sources: <https://registry.npmjs.org/@modelcontextprotocol/sdk/latest>, <https://github.com/modelcontextprotocol/typescript-sdk>.
- **MCP Inspector CLI**, no script: `bunx @modelcontextprotocol/inspector --cli https://mcp.firecrawl.dev/v2/mcp --transport http --header "Authorization: Bearer <key>" --method tools/call --tool-name firecrawl_search --tool-arg query="mcp client python" --tool-arg limit=1`. It ran clean under `npx -y` (exit 0; `tools/list` gave the same 38 tools, 21 hosted-only); it was not re-run under `bunx`. Measured hazard: `npx` echoed the whole argv, bearer included, into the output, and a command line is visible to process listings. A bearer never goes on a package-runner command line: pass keys through the environment, or use the §1 recipe. Source: <https://github.com/modelcontextprotocol/inspector/blob/main/clients/cli/README.md>.
- **`python -m mcp.client`** only initializes a session and cannot call a tool, so it is not a CLI client. Source: <https://github.com/modelcontextprotocol/python-sdk/blob/main/src/mcp/client/__main__.py>.
- **`firecrawl-py`**, Firecrawl's own Python SDK (4.59.0; installing it added 17 packages: aiohttp, httpx, requests, websockets, nest-asyncio, python-dotenv, certifi, pydantic and their dependencies). Sync class `Firecrawl`: `fc.search(q, limit=1)`, `fc.scrape(url, formats=["markdown"])`. Results hang off `.web` on the `SearchData` object; there is no `.data` (`AttributeError: SearchData has no '.data'. Results are grouped by source: .web`). Measured.
  - `include_domains` is honoured server-side: `fc.search("openai whisper license", limit=1, include_domains=["github.com"])` returned a github.com URL. Measured. The MCP tool has the same option; the CLI does not.
  - Out of credit raises: with a zero-credit key, `search` raised `PaymentRequiredError: Payment Required: Failed to search. Insufficient credits ...`, with the per-call cost and the reset time. The refused call cost nothing. Measured.
  - A search costs 2 credits even at `limit=1`; a scrape costs 1. Measured from the key's usage counter.
- **The `firecrawl` CLI** (1.30.0, installed with bun, authenticates from `FIRECRAWL_API_KEY`). `firecrawl search "mcp client python" --limit 1 --json -o c3.json` exited 0 with JSON keys `creditsUsed, data, id, success` and `creditsUsed: 2`. Measured.
  - `firecrawl search --help` lists `--limit --sources --categories --tbs --location --country --timeout --ignore-invalid-urls --highlights/--no-highlights --scrape --scrape-formats --only-main-content --full-page -k/--api-key --api-url -o/--output --json --tool-detail --domain-tools/--no-domain-tools`. There is no include or exclude domain flag (checked against the live `--help`). `--categories gov|developer|research` and `--sources ... alexandria` exist, and every JSON response reports `creditsUsed`.
- **What is MCP-only.** A live `tools/list` returned 38 tools, 21 outside the REST-equivalent core: `alexandria_library_search/read`, `firecrawl_developer_search`, `firecrawl_gov_search`, `firecrawl_monitor_*`, `firecrawl_research_*`, `people_company_search/enrich`, `jobs_search`, `firecrawl_save_skill`, `firecrawl_interact`. Measured. The CLI has its own command for nearly all of them (`gov`, `developer`, `research`, `monitor`, `alexandria`/`list`, `find-tools`, `find-skills`/`create-skill`/`read-skill`, `agent`, `interact`, `parse`), read off `firecrawl --help`. What stays MCP-only: `people_company_search/enrich`, `jobs_search`, and the `firecrawl_research_*` paper-index lookup tools (the CLI's `research` covers paper search only). Per-command flags were not each run. Source: <https://docs.firecrawl.dev/mcp-server/tools.md>.
- **Billing differs by transport.** MCP calls never moved the key's usage counter; REST calls always did. Three MCP tool calls, two `tools/list` and one rejected call left the counter unchanged; each REST search took 2 credits and the scrape 1. The hosted MCP server bills a separate daily allowance that the key's usage read (`state` in `mcp-key-rotation`) cannot see, which is why "MCP calls moved no key's counter" after a rotation looked like a failure. Measured.

## 4. Which client for which job

All four ran the same task ("search, print the top result URL"), plus one scrape where the transport supports it. The whole pass spent 9 credits.

| Candidate                                    | Lines to the call                | Sync or async              | New dependencies                 | Reaches hosted-MCP-only tools                                                                                                                                                  | Credit failure                                                                              | Bills                                                                    |
| -------------------------------------------- | -------------------------------- | -------------------------- | -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| `mcp` 2.3.0 SDK, own `httpx2` client (§1)    | 12 (+5 key and path boilerplate) | async: needs `asyncio.run` | none beyond `uv pip install mcp` | yes: 38 tools, 21 hosted-only (measured)                                                                                                                                       | not induced; parameter errors raise `MCPError -32602` inside an `ExceptionGroup` (measured) | the hosted-MCP daily allowance; key counter unmoved (measured)           |
| `firecrawl-py` 4.59.0 (REST)                 | 3 (+4 key boilerplate)           | sync                       | 17 packages (measured)           | no: REST only                                                                                                                                                                  | raises `PaymentRequiredError` with the reset time and per-call cost (measured)              | the key's team credits: 2 a search, 1 a scrape (measured)                |
| `firecrawl` CLI 1.30.0                       | 1 command, then parse            | sync (subprocess)          | none once on PATH                | nearly all: `gov developer research monitor alexandria find-skills create-skill agent interact` exist (`firecrawl --help`); misses people and jobs; no domain filter on search | exit code and stderr (not induced)                                                          | team credits directly: 2 a search; JSON reports `creditsUsed` (measured) |
| `bunx @modelcontextprotocol/inspector --cli` | 1 command                        | sync (subprocess)          | none persistent (package cache)  | yes: the same 38 and 21 (measured)                                                                                                                                             | not induced                                                                                 | the hosted-MCP daily allowance; key counter unmoved (measured)           |

No skill in this repository carries a Python MCP helper. The pattern is that the agent's own tool catalog calls MCP and Python never does (`registry.yaml` header; `_agent` in `scripts/fetch.py`), and the registry gives Firecrawl no script route. The `music-lookup-artists` skill's MCP playbook is likewise agent-tool and CLI recipes only.

## 5. Recommendation

The pipeline has no Python MCP helper, by design: MCP is the agent's route, and Firecrawl has no script route. For a standalone script, in order:

1. **The `firecrawl` CLI through a subprocess.** One line, sync, no new dependencies, and its `--json` output reports `creditsUsed` per call, so credit accounting comes free. It covers search, scrape, map, crawl, parse, monitor, gov, developer, research, alexandria and skills; it misses only domain-filtered search and the people and jobs lookups. It bills team credits, the counter a rotation can see.
2. **The `mcp` SDK with the §1 wiring.** Take it when the job needs the people, jobs or paper-lookup tools, when the MCP daily allowance is the one to spend (or team credits must not move), or when a script must reach Firecrawl without an API client. 12 lines, no new dependencies beyond `mcp`; it costs an `asyncio.run` wrapper, owning the `httpx2` client, and unwrapping `ExceptionGroup` on failure.
3. **`bunx @modelcontextprotocol/inspector --cli`**: fine for a one-off interactive probe, not for scripts, because the bearer rides the process argv and `npx` printed it (measured).
4. **`firecrawl-py`**: sync and 3 lines, the easiest to write, but a pure REST dependency (17 packages) that duplicates the CLI and cannot see the MCP-only tools.

Owner decision, open: a 2026-12-02 ruling sends law and case lookup through the Firecrawl MCP only, with no API client, token or curl; a later fix allowed the Firecrawl CLI while the host holds an unrotated key. Candidates 1 and 4 put a token on a client, so they collide with that ruling for law and case lookup; inside that domain only the true MCP transports, candidates 2 and 3, comply. Whether a scripted MCP client (candidate 2) counts as "through the Firecrawl MCP", when the ruling bans clients rather than Python, is the owner's call. Nothing in this file changes `SKILL.md`, `registry.yaml` or the ledger.

Also measured, worth remembering: MCP `firecrawl_scrape` returns its document only in `content[0].text`; a search costs 2 credits at any `limit`; a refused (402) call is not billed.

## 6. Probe: one hosted-MCP search with the live key

The one MCP probe kept, rebuilt from the §1 wiring and re-run on 2026-12-03. It answers "can the live Firecrawl key still reach the hosted MCP right now" with one `firecrawl_search`, printing a fingerprint, never the key. It stays here, not under `scripts/`, because the pipeline never calls MCP from Python and `scripts/` is scanned by `rr selfcheck`.

```python
"""Probe: one hosted-MCP firecrawl_search with the active firecrawl key.

Needs: mcp 2.3.0 (`uv pip install mcp`), the mcp-key-rotation skill, Python >=3.10.
Usage: run through the mcp-key-rotation launcher, its command line with `run <vendor> --follow`
replaced by `run firecrawl -- uv run fc_probe_mcp.py`.
Prints <fingerprint> GREEN|RED. Never prints a key value. Repeat per key: the live key is the first
secrets line with no mark, so move the key to test up (the launcher's `state firecrawl` shows which is live).
"""

import asyncio, hashlib, os, httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client


async def probe(value):
	async with httpx2.AsyncClient(headers={"Authorization": "Bearer " + value}, timeout=httpx2.Timeout(30.0, read=300.0)) as http:
		async with Client(streamable_http_client("https://mcp.firecrawl.dev/v2/mcp", http_client=http)) as client:
			r = await client.call_tool("firecrawl_search", {"query": "ping", "limit": 1})
			return not r.is_error


value = os.environ["FIRECRAWL_API_KEY"]
try:
	ok = asyncio.run(probe(value))
except Exception:
	ok = False
print(hashlib.sha256(value.encode()).hexdigest()[:12], "GREEN" if ok else "RED")
```

- Verified on 2026-12-03 with an earlier per-account form of this probe: one key GREEN, one RED, exit 0, the same pair as on 2026-12-02. The launcher form above was rewritten on 2026-12-12 and has not been re-run.
- RED covers both failure shapes: `is_error` set on the result, or the call raising. A transport or parameter `MCPError` escapes the `async with` inside an `ExceptionGroup`, and `except Exception` catches it because `ExceptionGroup` inherits from `Exception` (a bare `BaseExceptionGroup` would not). Source: <https://docs.python.org/3/library/exceptions.html#ExceptionGroup>.
- The key reaches the probe only through the launcher's `run firecrawl --`, which puts the live key into the child's environment, so the bearer never appears in argv, shell history or output. Run it with `uv run`. Each GREEN probe is one hosted-MCP search and bills the daily allowance, not the key counter (§3).
