# rotation

**Parent context:** `../CLAUDE.md`

## Purpose

The package behind `rotate.py`: pools, the active-key store, `keystate.json`, error classification, `handle-failure`, the child registry and the checks. Stdlib only, imported as `rotation` (`rotate.py` puts its own folder on `sys.path`).

## Key Files

| File                   | Description                                                                                                                                                                                           |
| ---------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `core.py`              | Pools merged with the test profile, secrets, HKCU or file store, `KeyState`, classify, `handle_failure`, child registry, `install` and `doctor`, the CLI                                              |
| `follow.py`            | The `--follow` stdio proxy: id map, handshake recorder and replay, retirement, Job Object kill-on-close, startup-reject rescue                                                                        |
| `usage.py`             | Vendor usage reads, headroom, and the status reads of the verify chain                                                                                                                                |
| `selfcheck.py`         | The check bar (`rotate.py selfcheck`); renders the pool tables that `references/rotation.md` must equal                                                                                               |
| `selfcheck_follow.py`  | The proxy checks F1 to F19, driven through the stub server `e2e/stub_mcp.py`; registered into the same bar                                                                                            |
| `pools.json`           | Pool data: env, pattern, reset, error signatures, usage, verify chain, `credit_signal`; the one source of the tables                                                                                  |
| `launchers/`           | `scrapegraph_hosted.py`: the stdlib launcher for the hosted ScrapeGraph v2 server through `mcp-remote` (the `${}` placeholder lives in the script, not in a config)                                   |
| `selfcheck_live.py`    | The offline checks of the live harness (`run_live_e2e.py --selftest`), registered into the same bar as `live.*`                                                                                       |
| `e2e/`                 | `stub_mcp.py` and `run_e2e.py` (dev harness on the pool `zzrot`, temp dirs only), `run_live_e2e.py` and `live_servers.json` (live acceptance, plain terminal only), `README.md` with the Step 0 notes |
| `fixtures/errors.json` | One real-shape fixture per pool (classify rows, credit text, negative target-site texts), each with a `source`                                                                                        |

## For AI Agents

- `pools.json` is data, not code: change it, then regenerate the table block in `references/rotation.md` from `selfcheck.render_markdown()`; the selfcheck fails on a mismatch. Never hand-edit the block.
- A `text` phrase under `errors.bad_key` must be vendor-anchored (at least 8 characters, not a bare status or a word such as `unauthorized`). A pool stays `verified: false` until a live capture pass proves its verify chain. A pool without a recorded real shape asserts `unknown` in its fixture, not rotation.
- Every check runs against temp dirs and a file-store profile, with the registry writes replaced by tripwires. Never point a check at `~/.rigor` or the real HKCU variable.
- `os.kill(pid, 0)` is forbidden on Windows: it terminates the process. Liveness goes through `process_created`.
- The 21 checks that came from `research-rigorously` keep their names and now live only here; that skill dropped its copy and keeps seven new checks against a stubbed client (`rr selfcheck --list`).

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
