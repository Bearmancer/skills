# research-rigorously

**Parent context:** `../CLAUDE.md`

Claim-ledger research skill: fetch, verify, then publish pages to `bearmancer.github.io`. Agents load `SKILL.md` (rules and run commands); decisions are in `references/design.md`.

## Structure

```
rr.py                  entry point: `uv run <skill dir>/rr.py <command>`
scripts/cli.py         `rr` commands: start, resume, remove and the tool subcommands (`rr --help`)
scripts/infer_mode.py  mode routing table (the first phase, registered in `phases/__init__.py`)
scripts/driver.py      phase order, retries, asks (HandRunner), gates
scripts/asks.py        ask state store `run/asks.jsonl` and `rr asks` (ADR 0033, 0037)
scripts/publish.py     in-place commit/push into the site clone, revert on live-check failure
scripts/remove.py      topic removal (ADR 0030)
scripts/phases/        discover, ingest, write, verify, ship, common
scripts/post/          vendor POST scripts, run as `rr vendor <name>`
scripts/ledger*.py     ledger store and publish gate; workspace.py holds Layout, Config, Ledger, Context
registry/              registry.yaml (surfaces)
schema/                claims, lesson, sources JSON schemas
references/roles.md    role prompts; its `Checking roles:` line names the checking roles
references/design.md   skill-local decision record
```

## Subdirectories

| Directory     | Purpose                                                                                              |
| ------------- | ---------------------------------------------------------------------------------------------------- |
| `assets/`     | Shared stylesheet and script for published pages (see `assets/CLAUDE.md`)                            |
| `references/` | Decision record, role prompts, layouts, and the generated routing table (see `references/CLAUDE.md`) |
| `registry/`   | Source of truth for search surfaces (see `registry/CLAUDE.md`)                                       |
| `schema/`     | JSON Schemas for claims, lessons and sources (see `schema/CLAUDE.md`)                                |
| `scripts/`    | Python modules behind the `rr` command (see `scripts/CLAUDE.md`)                                     |

## Where to look

| Task                                             | Location                                                    | Notes                                                                                                                                                                                             |
| ------------------------------------------------ | ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Add or change a search surface                   | `registry/registry.yaml`                                    | then regenerate `references/routing.md`                                                                                                                                                           |
| Change a role prompt                             | `references/roles.md`                                       | the `Checking roles:` line names fresh-subagent roles                                                                                                                                             |
| Change a phase or its order                      | `scripts/driver.py`, `scripts/phases/`                      | phases and handlers are registered in `phases/__init__.py`                                                                                                                                        |
| Page layout                                      | `references/layouts.md`, `assets/`                          | one layout per page                                                                                                                                                                               |
| Publish or removal mechanics                     | `scripts/publish.py`, `scripts/remove.py`, `scripts/cli.py` | ADR 0030, 0034, 0039; page meta record: `scripts/render.py`                                                                                                                                       |
| Change key policy (retry, next surface, give-up) | `scripts/pool_gate.py`, `scripts/rotation_client.py`        | pools and rotation live in `web-mcp-routing/rotation/` (ADR 0051); `rr keys` is gone and exits 2                                                                                                  |
| Run the checks                                   | `scripts/selfcheck.py`                                      | `rr selfcheck` (full suite, never `-k`); CI runs the full suite via `.github/workflows/research-rigorously-selfcheck.yml` on pull requests and pushes to `master` touching `research-rigorously/` |

## Conventions

- `ADR 00NN` inside this folder means `references/design.md`, never `docs/adr/`.
- The registry owns this pipeline's route order, surfaces and POST auth shape only. Key pools, env vars, resets, vendor error signatures and every key action belong to the `web-mcp-routing` skill, reached by name through `scripts/rotation_client.py` (ADR 0051); never import it or build a relative path to it. What an MCP server's tools bill, cap and return is also there; do not copy per-server limits into `SKILL.md` or `references/`.
- A new Python dependency is installed with `uv pip install <pkg>` and named in `SKILL.md`; no PEP 723 header anywhere (ADR 0040). Modules under `scripts/` import as the `scripts` package (`from scripts import registry`).
- Run state lives under the state root (ADR 0038), never here or in the site clone; `scratch/` is ignored in this folder (`workspace.Layout` owns every path).
- A phase that needs AI writes asks to `ASKS.md` and exits; the agent answers and resumes (ADR 0033).
- A diff that removes an assert from a `@check` in `scripts/selfcheck.py` names its replacement. The dependency check compares the `rr.py` docstring (`uv pip install ...`) with the imports under `scripts/`.
- A filter that drops input reports each rejection and its count. Quotes over `ledger.MAX_QUOTE_WORDS` once dropped silently.
- `rr --help` and `rr <command> --help` write nothing. Test: list the state root and site clone before and after; expect no diff.
- Every flag or command named in `SKILL.md`, a docstring or a hint must exist in `rr <command> --help`. On rename, search docs and hints for the old name in the same change.
- Publish rebuilds the home index from the full site clone, not the current run's pages. After a publish, every already listed topic must still be listed.
- A renderer check asserts the visible output, not metadata. Why: a metadata-only test passed while the renderer omitted the unchecked section.
- A phase validates the required fields of an answer before using it. Why: a reply without `evidence` failed a round three times with `KeyError`.
- An ask's hash never includes a temp-directory path; media asks use stable `run/` storage. Why: the path changed every run and the ask regenerated forever.
- The verifier normalizes quote and source text before judging containment. Why: a real quote was marked BAD (`contains=True`) on a normalization mismatch.
- A before/after comparison asserts the imported module's path. Why: a script with a hardcoded worktree path imported the same code on both sides.
- A test of a removed command asserts the exit code, not only the message. Why: removed commands printed `unknown command` and exited 0.
- A check removes the host state it creates (temp folder, scheduled task, env value) in its own teardown, on failure too. After a full selfcheck, list `rr-selfcheck-*` for leftovers.

## Anti-patterns

- Never hand-edit `references/routing.md`: `uv run <this dir>/rr.py gen-routing` writes it from the registry.
- Never build a path from raw text: a topic goes through `workspace.topic_slug`, a role read from an ask head through `driver._safe_role`, so a value can only ever name one component.
- Never hand-edit a generated page: fix the ledger, then regenerate.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
