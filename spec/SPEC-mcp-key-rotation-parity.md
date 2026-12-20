# Spec: Key Rotation Reaches Every Keyed MCP

Status: accepted
Owner: Lance
Date: 2026-12-20

## Objective

When a rotating keyed MCP server runs out of credits or its key is refused, in Claude Code or OpenCode, the next call uses the next key of that vendor with no hand edit and no app restart. The failed call answers `key rotated; retry once`, and the retry succeeds.

Keyed servers: apify, brightdata, exa, firecrawl, tavily, zenrows. All rotate except zenrows.

## Decisions

- Every keyed server in both apps starts through one client entry line, identical in both apps except the vendor name. The interpreter path, the script path and the line itself have one home: `mcp-key-rotation/SKILL.md`.
- The live key of a vendor is the first readable line of `~/.secrets/<vendor>.env` whose fingerprint has no live mark. No stored pointer exists: no User variable, no env copy, no pointer file.
- ZenRows is a single-key vendor, stated as vendor data (`rotate: false` in `vendors.json`), never as a name test in code. The client entry line is unchanged, so no app config changes. The program only hands the server the first readable key of `~/.secrets/zenrows.env`, with `ZENROWS_AUTO_SIGNUP=false`. It has no rotation: no usage call on errors, no mark, no block, no `spent` reply; flagged replies and script-mode failures reach the caller unchanged; marks already on disk are ignored. A secrets file with no readable key behaves as for any vendor with no live key. `next zenrows` refuses with a one-line message and a non-zero exit and writes nothing. `state zenrows` still shows the balance and writes no mark; its app-entry check is unchanged. The other rules on switching and marks below apply to the rotating vendors only.
- A key switches only when its vendor's usage reply decides it, or, for Exa in follow mode, when a reply matches `spent_reply`. A flagged error triggers one usage call on the live key, throttled to once per key per 120 s across all processes. A 401 from every usage source marks the key `bad_key`. Every source at or below the vendor's `spent_below` marks it `credit`. Every mark ends 7 days after it is written, or at the vendor's reset when that is sooner, so a parked key is retried at least once a week; `next` follows the same rule. No other vendor error text is matched. The exception: Exa has no balance to read, so in follow mode a flagged `tools/call` reply from `exa` whose first text block begins `<tool name> error (402):` marks the live key `credit` at once, with no usage call, unless that block contains `X402_PAYMENT_REQUIRED` (the request carried no key, not that credits ran out; matching it could park every key in turn). `state` does not clear that mark; it ends after its 7 days or when deleted by hand. The pattern is vendor data (`spent_reply` in `vendors.json`, `exa` only). Script mode is unchanged. The rules are in `mcp-key-rotation/references/rotation.md`; the vendor facts are in `mcp-key-rotation/vendors.json`.
- `rotate.py` has exactly four commands: `run`, `next`, `state`, `selfcheck`.
- `headersHelper`, `{env:}` and `${}` references, `env`, `environment`, `headers` and literal keys are banned in every keyed entry. `state` lists any such entry under `unexpected`.
- Keyless servers (browse, fetch, microsoft-learn) stay direct. Fibery stays native OAuth.
- App configs are edited by hand, once, at the switch-over. There is no sync tool and no manifest.
- Stdio only. No broker, bridge or hosted path. No client hook or plugin detects errors: the proxy does.
- `research-rigorously` holds no rotation knowledge. It drives keyed vendors through MCP tools only, plus one Exa script launched by `rotate.py run exa --`.

## Commands

`<py> <rotate>` is the interpreter and script of the client entry line in `mcp-key-rotation/SKILL.md`.

```powershell
<py> <rotate> run <vendor> --follow
<py> <rotate> run <vendor> -- <program> [args]
<py> <rotate> next <vendor>
<py> <rotate> state [<vendor>]
<py> <rotate> selfcheck [--list] [-k SUBSTR]
```

`run --follow` is the client entry line; `run -- <program>` runs a program once with the live key; `next` marks the live key spent (refused for a vendor that does not rotate); `state` reads usage per key, writes and clears marks, and checks both apps' entries; `selfcheck` runs offline cases under a temp HOME.

## Success Criteria

The done check for ZenRows, per app (2 runs): one real call, no `next`.

The done check for each rotating vendor, per app (10 runs):

1. `state <vendor>`: note the key with `live: true` (K1). Then `next <vendor>`: `from` is K1 and `to` is not null.
2. One real call in that app.
3. `~/.rigor/follow.log` gains a `rotated` line naming the `to` key's label and fingerprint.
4. `state <vendor>`: K1 is `live: true` with `changed: "cleared"`.

Also:

- `state` shows 12 `ok` entries and an empty `unexpected` after the switch-over.
- `selfcheck` passes on Python 3.15 on ubuntu and windows.
- After the 8 old User variables are deleted and both apps restarted, one real call per vendor per app succeeds.

## Out of Scope

- A config writer, a manifest, and any automated relaunch of the apps.
- Fibery token migration.
- Bringing keyless servers under rotation.
- Changing secrets files, accounts or which accounts exist.
- Replacing the capabilities of the two servers removed from both apps.
