# hooks

**Parent context:** `../CLAUDE.md`

## Purpose

The client side of key rotation and of the Firecrawl-last order, kept in the repo as the source of truth: the Claude Code hook, the OpenCode plugin and the host gate. `rotate.py install` copies them to the host; `rotate.py doctor` compares the copies by hash. Nothing here is installed by merging or by a config `plugins` entry.

## Key Files

| File                     | Description                                                                                                                                                                       |
| ------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `key-rotate.mjs`         | Claude Code hook (Pre, Post, PostToolUseFailure): classifies a failure and calls `rotate.py handle-failure`                                                                       |
| `key-rotate.test.mjs`    | `node --test` fixtures, including the locator and the Bash regression (output text never rotates)                                                                                 |
| `ladder-gate.mjs`        | Claude Code PreToolUse hook: denies the session's first Firecrawl call until a built-in web tool and another provider have returned (`fc-ok`, `FC_GATE=off`)                      |
| `ladder-gate.test.mjs`   | `node --test` fixtures: deny, allow, per-URL, first call only, opt-outs, subagent, unreadable transcript                                                                          |
| `opencode-key-rotate.js` | OpenCode plugin: the same decision on `execute.after` with `status: "error"`; edits `event.error.message`                                                                         |
| `mcp_gate.py`            | Host gate: every keyed MCP entry must launch through `rotate.py --run`, directly (stdio) or through the shared broker; `--strict` and `--only` also need `--follow`; `--selftest` |

## For AI Agents

- The hook and plugin never read `errors.bad_key`: bad-key classification is `rotate.py classify --text-stdin`. Only `credit_signal` is read from `pools.json`.
- A Bash command rotates only when the command itself launches `rotate.py --service S ... --run`. Never widen that to output text: an unrelated command's output once rotated a real key.
- Every `rotate.py` spawn needs a timeout of at least 25 s (a bad-key verification can take 12 s).
- The plugin must not throw: an after-hook exception turns the tool call into an error the model sees. OpenCode evaluates the module twice per run, so state lives on `globalThis`.
- `ladder-gate.mjs` is registered by hand in `~/.claude/settings.json` (PreToolUse, matcher `mcp__.*(firecrawl_(search|scrape|crawl|map|agent|interact)|alexandria_library_(search|read))$`); `install --hooks` only copies it.
- Run `node --test web-mcp-routing/hooks` and `uv run web-mcp-routing/hooks/mcp_gate.py --selftest` (CI runs both).
- Never put credit-looking text in an ad hoc shell command's output while an installed hook is active: write test output to a file.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
