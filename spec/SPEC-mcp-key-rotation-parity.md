# Spec: rr Key Rotation Reaches Every Keyed MCP

Status: accepted
Owner: Lance
Date: 2026-12-12

## Objective

When a keyed MCP runs out of credits in Claude Code or OpenCode, the next call uses a fresh pool key after at most a reconnect. There are no hand edits and no app restart.

Keyed servers: apify, brightdata, exa, firecrawl, scrapegraph, tavily, tinyfish, zenrows.

## Decisions

- Every keyed entry in both clients launches through `uv run C:/Users/Lance/.claude/skills/mcp-key-rotation/rotate.py --service <pool> --client claude|opencode --follow --run <program>`.
  - The launched process reads the active key from the Windows user environment each time it starts.
- `headersHelper`, `{env:}` and `${}` references, and literal keys are banned in every entry.
- TinyFish, a remote server, runs through `rr_mcp_bridge.py`, a stdio-to-HTTP bridge, in both clients.
- Keyless servers (browse, fetch, microsoft-learn) stay direct.
- Fibery stays native OAuth.
- Configs are edited by hand. There is no sync tool and no manifest.
- The read-only gate `mcp_gate.py` catches drift.
- OpenCode `scrapegraph` carries `"protocol": "legacy"`. Without it the handshake fails.
- `~/.mcp-servers` stays a plain folder.

## Commands

```powershell
uv run C:/Users/Lance/.claude/skills/mcp-key-rotation/hooks/mcp_gate.py
uv run C:/Users/Lance/.claude/skills/mcp-key-rotation/hooks/mcp_gate.py --selftest
uv run C:/Users/Lance/.claude/skills/mcp-key-rotation/hooks/mcp_gate.py --inventory
uv run C:/Users/Lance/.mcp-servers/rr_mcp_bridge.py --selftest
```

## Success Criteria

1. `mcp_gate.py` exits 0 on both live configs. `--selftest` passes, and a `headersHelper` fixture makes it fire.
2. For each keyed server in each client, run this sequence:
   1. Rotate the pool with `rotate.py --service <pool> --next`.
   2. Reconnect the server.
   3. Make one call.
   4. Read the provider usage figures.

   The usage figures must show that call on the new key.

## Out of Scope

- A config writer (`mcp_sync.py`), a manifest, and any automated relaunch of the apps.
- Fibery token migration.
- Bringing keyless servers under rr.
- Changing pools, accounts, or the rotation policy.
