# references

**Parent context:** `../CLAUDE.md`
**Generated:** 2026-12-11 · **Updated:** 2026-12-11

## Purpose

Decision record, role prompts, layout picker, client-library notes, and the generated routing table for the research-rigorously skill.

## Key Files

| File                      | Description                                                                                                                    |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| `design.md`               | Skill-local decision record: each decision in force, with the code that owns each limit                                        |
| `roles.md`                | Role prompts; its `Checking roles:` line names the fresh-subagent roles                                                        |
| `layouts.md`              | Layout picker: one layout per page, chosen from the claim shape; lists the layout keys that `lesson.py` and `render.py` accept |
| `mcp-client-libraries.md` | Notes for hand-rolled JSON-RPC probes against remote MCP servers, each claim with its source and check date                    |
| `routing.md`              | Generated routing table; written by `rr gen-routing` from the registry                                                         |

## Subdirectories

| Directory  | Purpose                                                                           |
| ---------- | --------------------------------------------------------------------------------- |
| `domains/` | Source order, exclusions, and rules per research domain (see `domains/CLAUDE.md`) |

## For AI Agents

- Do not hand-edit `routing.md`. Change `../registry/registry.yaml`, then regenerate.
- `ADR 00NN` in this folder names an entry in `design.md`, not a file under `docs/adr/`.

## Manual Notes

Notes under this heading are written by humans and preserved on regeneration.
