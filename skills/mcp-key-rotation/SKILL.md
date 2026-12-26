---
name: mcp-key-rotation
description: "Rotate the API key of a web-data MCP server (apify, brightdata, exa, firecrawl, tavily) when it is out of credits (402, quota) or its tools vanish, or launch a keyed server, zenrows included. Needs the PC's keys. Not for routing (web-mcp-routing)."
---

# mcp-key-rotation

The live key of a vendor is the first readable line of `~/.secrets/<vendor>.env` with no live mark; to prefer a key, move its line up. Read [`references/rotation.md`](references/rotation.md) before changing how a key switches: it holds the secrets rule, marks, the gate and the launcher. Vendor facts live in [`vendors.json`](vendors.json).

## Commands and client entry line

`<python>` is `python`, found on PATH (a client starts the script by a fixed command line, so it names the interpreter instead of `uv run`). `<key-rotation dir>` is this skill's folder in an install or clone that stays in one place, never the plugin's install folder, whose path changes with each version. Every command runs as this line with `run <vendor> --follow` replaced by the command. The same argv is the client entry line, differing between vendors only in the vendor name:

- Claude Code (`~/.claude.json` `mcpServers.<vendor>`): `type` `stdio`, `command` the interpreter, `args` the rest, with the full path of `rotate.py`, because it expands no `~`.
- OpenCode (`opencode.jsonc` `mcp.servers.<vendor>`): `type` `local`, `command` the whole argv. It expands a leading `~` in `cwd` and never in `command`, so put `<key-rotation dir>` in `cwd` and name `rotate.py` alone.

`state` reports an entry `ok` when it starts the interpreter running `state` and the `rotate.py` it runs (the same files, whatever the link, or the case or slash style on Windows), so run `state` with the same line:

```text
<python> -I <key-rotation dir>/rotate.py run <vendor> --follow
```

The commands are in `rotate.py --help`. `state` prints JSON; `selfcheck` exits 0 only when no case failed.

## Launcher outcome contract

- Script mode exits with the program's code when no key switched. After a switch it exits 75 (retry once) with the last stderr line `{"vendor": ..., "outcome": "rotated", "label": ..., "fingerprint": ...}` naming the new live key. When no key is live it exits 69 with the last stderr line `{"vendor": ..., "outcome": "spent", "resets": "<ISO>"}`; `resets` is `null` when no reset time is known.
- Follow mode answers every request pending at a switch: a `tools/call` gets an `isError` result with the text `key rotated; retry once`. When every key is spent it stays up and answers each `tools/call` with `all <vendor> keys spent; first resets <ISO>`, or `first resets unknown` when no reset time is known.
- `next <vendor>` with every key already spent prints `from`, `to` and `resets` as `null` and exits 0. For a vendor that does not rotate it prints one line on stderr, writes nothing and exits 1.
- A rotation ends that server's browser and interact sessions: open the session again.

## When a server's tools vanish, or every call says its keys are spent

- tools vanished, or every call says keys spent: run `state <vendor>`. It rereads usage, clears the marks of keys that are not spent, and shows each key's label, fingerprint and mark.
- Exa calls keep failing with a credit error: a spent Exa key switches on its 402 tool reply (follow mode) or when its usage check answers 402; otherwise run `next exa` (Exa has no balance read).
- An Exa key is marked spent wrongly: `state` does not clear an Exa `credit` mark, so delete `~/.rigor/marks/exa/<fingerprint>` (`state exa` shows the fingerprint).

## Done check, per vendor per app

ZenRows: one real call in that app (a scrape of a plain page), no `next`. Every other vendor:

1. `state <vendor>`: note the key with `live: true` (K1). Then `next <vendor>`: `from` is K1 and `to` is not null.
2. One real call in that app (cheapest: `tavily` search, `exa` `web_search_exa`, `brightdata` `search_engine`, `apify` `apify--web-search`, `firecrawl` scrape of a plain page).
3. `~/.rigor/follow.log` gains a `rotated` line naming the `to` key's label and fingerprint.
4. `state <vendor>`: K1 is `live: true` with `changed: "cleared"`.
