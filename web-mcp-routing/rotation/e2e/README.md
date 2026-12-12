# e2e: the dev harness and the Step 0 notes

**Parent context:** `../CLAUDE.md`

`run_e2e.py` is a DEV smoke: the rotation mechanism end to end on the synthetic pool `zzrot`, in temp dirs only, run by hand. It is not acceptance: it cannot prove the eight vendors' real error shapes or the production matchers. `stub_mcp.py` is its stdio MCP server (modes `legacy`, `v2`, `silent`).

```
uv run web-mcp-routing/rotation/e2e/run_e2e.py [--client claude|opencode|both] [--no-negative] [--keep]
```

What it does: builds `secrets/Zzrot.env` (keys A, B, C), a `ROTATE_PROFILE` file-store pool, and per-client configs in a temp dir; exports `ROTATE_PROFILE`, `KEY_ROTATE_DIR`, `KEY_ROTATE_MCP_CONFIG` and `KEY_ROTATE_CMD` (the worktree `rotate.py`, so no installed copy is used) on the `claude` and `opencode` processes; hashes the real `~/.rigor/keystate.json` and the real fingerprints before and after (any difference fails); deletes the temp dir. It prints counts, pids, fingerprints and hook reasons only.

Scenarios: Claude Code run 1 (two calls on one child: rotated once, then `stale-child`, generation +1), run 2 (a fresh child on key B); the same pair for OpenCode with the default protocol and the plugin copied to the temp project's `.opencode/plugins/`; a negative run where all three keys are spent (the generation stops at pool-1 and the model gets the every-account-spent line). A run where the model never calls the tool is inconclusive and is repeated at most twice; an OpenCode run killed with no output is retried once and logged as host-load.

## Step 0 spike results (2026-12-12, Windows host, OpenCode v2.5.1, Claude Code 2.1.346)

| Item                                             | Result                                                                                                                                                                                                                                                        |
| ------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| OpenCode handshake (default `auto`, legacy stub) | One process; `server/discover` answered `-32601`, then `initialize`, `initialized`, `tools/list` on the same pipe                                                                                                                                             |
| Claude Code handshake                            | The same: it also sends `server/discover` first and falls back to `initialize` on the same pipe, one process                                                                                                                                                  |
| Project config                                   | Merges over the global config; `"disabled": true` under a global server's name disables it (a remote entry needs a remote-shaped override)                                                                                                                    |
| MCP `isError`                                    | Claude Code: `PostToolUseFailure` (not `PostToolUse`). OpenCode: tool `status: "error"`, `error: {_tag: "Tool.Error", message}`, no `event.result`                                                                                                            |
| Plugin load (OpenCode)                           | `.opencode/plugins/*.js` loads; a `plugins` config entry with a local path or file URL hangs startup with no output. The module is evaluated twice per run                                                                                                    |
| Module resolution                                | `effect` and `@opencode/plugin/effect` resolve in a temp project with no `node_modules` (no junction step)                                                                                                                                                    |
| Silent server                                    | An ignored `server/discover` delays `initialize` by about 4.7 s on the same pipe; no hang, so no local-discover flag                                                                                                                                          |
| Model                                            | `alibaba-token-plan/qwen3.8-flash`; variants `none`, `low`, `medium`, `xhigh` valid, `high`, `max`, `minimal`, `ultra` rejected with `provider.no-route`; use `#xhigh`                                                                                        |
| `SessionStart` under `claude -p`                 | Fires, before `system init`; the preflight probe uses it                                                                                                                                                                                                      |
| Deferred MCP tools                               | One extra `ToolSearch` Pre/Post pair before the first MCP call                                                                                                                                                                                                |
| scrapegraph A/B (warm cache, one sample)         | `auto`: connected in 3.8 s with one launch; `legacy`: 4.3 s with one launch, so `"protocol": "legacy"` is removed at cutover                                                                                                                                  |
| Host load                                        | About 5 of 16 standalone OpenCode runs hit a 120 s kill with zero output while many processes were alive; unloaded a run takes 3 to 9 s. `opencode mcp list` talks to the shared background service and launches servers there: use it as a config check only |

An after-hook that throws turns the OpenCode tool call into an error the model sees: the plugin swallows everything.
