---
name: mcp-key-rotation
description: "402, quota, out of credits, rotate a key, rotate.py, keyed MCP server launch: rotate the API keys of the eight web-data MCP servers (pools, active key, hooks, install, doctor). Not for routing."
---

# mcp-key-rotation

Each keyed server draws from a pool of accounts, and `rotate.py` owns the pools, the active key and the launcher: `uv run <this skill's dir>/rotate.py --service <pool> --client claude|opencode|cli --run <program> [args...]` starts a program with the active key read afresh. Every keyed MCP server launches through `rotate.py`, directly (stdio) or through the shared broker; `hooks/mcp_gate.py` enforces it. Rotate only on explicit credit or key evidence (402, "insufficient credits", a vendor-anchored bad-key code), never on a page's 401 or 403.

- Out of credits: `rotate.py --service <pool> --usage` shows each key's headroom, `--next` or `--set <ACCT>` switches by hand. A server launched without `--follow` keeps the key it started with: reconnect it, or use the CLI through `--run`. A server launched with `--follow` (the proxy) respawns on the new key at the next request, so retry the call; the respawn ends that server's browser and interact sessions, so open the session again.
- Every keyed server launches through `rotate.py`, either directly (stdio) or through the shared broker (`references/rotation.md`, Shared broker): one local `mcp-proxy` runs each server's `rotate.py --follow` launch once for all Claude windows.
- `rotate.py handle-failure` is the one place a client decides to rotate, with guards against a stale server and double rotation; the hook, plugin and gate (`hooks/`) call it.
- `research-rigorously` no longer has a key command: `rr keys` exits 2 with a notice naming `rotate.py`, and the pipeline asks this skill by name through its `rotation_client.py` (ADR 0051 in its `references/design.md`).
- Tables, guard order, bad-key safety layers and limits: `references/rotation.md`. Check bar: `uv run <this skill's dir>/rotate.py selfcheck`.
