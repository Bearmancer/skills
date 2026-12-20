---
name: mcp-key-rotation
description: "402, quota, out of credits, rotate a key, rotate.py, keyed MCP server launch: switch the API key of a keyed web-data MCP server (apify, brightdata, exa, firecrawl, tavily), or launch zenrows on its single key. Not for routing."
---

# mcp-key-rotation

One value, one design, one interface, one implementation, one way of driving: no variants, aliases, shims or legacy flags. Each fact has one home. No key value appears in any file, log or output, only a label and a 12-hex fingerprint.

The live key of a vendor is the first readable line of `~/.secrets/<vendor>.env` whose fingerprint has no live mark. Preferring a key means moving its line up. A key switches only when its usage reply decides it, or, for Exa in follow mode, when a reply matches `spent_reply`. A flagged error triggers one usage call on that key, and the reply writes a mark or nothing. No other vendor error text is matched. ZenRows does not rotate (`rotate: false`): its server gets the first readable key, errors reach the caller unchanged, no mark applies and `next zenrows` refuses. Vendor facts (variable, server command, usage endpoints, `spent_below`, `spent_reply`, `rotate`) live in `vendors.json`; rules, marks and the gate in `references/rotation.md`.

## Commands and client entry line

Interpreter and script (their one home; `selfcheck` keeps the code constants equal to this string). Every command runs as this line with `run <vendor> --follow` replaced by the command. The same argv is the client entry line in Claude Code (`~/.claude.json` `mcpServers.<vendor>`, `type` `stdio`, `command` the interpreter, `args` the rest) and in OpenCode (`opencode.jsonc` `mcp.servers.<vendor>`, `type` `local`, `command` the whole argv), differing only in the vendor name:

```text
C:\Users\Lance\AppData\Local\Python\pythoncore-3.15-64\python.exe -I C:\Users\Lance\.agents\skills\mcp-key-rotation\rotate.py run <vendor> --follow
```

| Command                            | Does                                                                                                |
| ---------------------------------- | --------------------------------------------------------------------------------------------------- |
| `run <vendor> --follow`            | MCP proxy for one keyed server; the client entry line above                                         |
| `run <vendor> -- <program> [args]` | Run a program once with the live key; stdout belongs to the program                                 |
| `next <vendor>`                    | Mark the live key spent for 7 days; prints `from`, `to` and `resets` as JSON                        |
| `state [<vendor>]`                 | One usage call per key; writes and clears marks by the usage reply; checks both apps' entries; JSON |
| `selfcheck [--list] [-k SUBSTR]`   | Offline cases under a temp HOME; exit 0 only when none failed                                       |

## Launcher outcome contract

- Script form exits with the program's code when no key switched. After a switch it exits 75 (retry once) with the last stderr line `{"vendor": ..., "outcome": "rotated", "label": ..., "fingerprint": ...}` naming the new live key. When no key is live it exits 69 with the last stderr line `{"vendor": ..., "outcome": "spent", "resets": "<ISO>"}`; `resets` is `null` when no reset time is known.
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

Check bar: the entry line with `selfcheck` in place of `run <vendor> --follow`.
